"""
Video parser for extracting content from video files.

Extracts audio for transcription and key frames for OCR.
"""
import os
import tempfile
from typing import Optional

import cv2
from moviepy.editor import VideoFileClip
from openai import OpenAI

from agents.content_intelligence_agent.parsers.ocr_parser import OCRParser
from config.settings import get_settings
from observability.logging import get_logger, log_cost

logger = get_logger(__name__)
settings = get_settings()


class VideoParser:
    """Parser for video files using audio transcription and frame OCR."""
    
    def __init__(self):
        """Initialize the video parser."""
        self.ocr_parser = OCRParser()
        self.openai_client = OpenAI(api_key=settings.openai_api_key)
    
    def parse(self, file_path: str) -> dict:
        """
        Parse a video file to extract transcript and OCR text from frames.
        
        Args:
            file_path: Path to the video file
            
        Returns:
            dict with transcript, ocr_text, duration_seconds, frame_count, file_name
        """
        file_name = os.path.basename(file_path)
        
        try:
            # Load video file
            logger.info(f"Loading video file: {file_path}")
            video_clip = VideoFileClip(file_path)
            
            # Get video duration
            duration_seconds = video_clip.duration
            logger.info(f"Video duration: {duration_seconds:.2f} seconds")
            
            # Extract transcript from audio
            transcript = self._extract_audio_transcript(video_clip, file_name)
            
            # Extract OCR text from key frames
            ocr_text, frame_count = self._extract_frame_ocr(
                file_path, duration_seconds, file_name
            )
            
            # Close video clip
            video_clip.close()
            
            logger.info(
                f"Video parsing complete: {frame_count} frames processed, "
                f"transcript length: {len(transcript)}, OCR text length: {len(ocr_text)}"
            )
            
            return {
                "transcript": transcript,
                "ocr_text": ocr_text,
                "duration_seconds": duration_seconds,
                "frame_count": frame_count,
                "file_name": file_name,
            }
            
        except Exception as e:
            logger.error(f"Failed to parse video file {file_path}: {str(e)}")
            return {
                "transcript": "",
                "ocr_text": "",
                "duration_seconds": 0.0,
                "frame_count": 0,
                "file_name": file_name,
            }
    
    def _extract_audio_transcript(self, video_clip: VideoFileClip, file_name: str) -> str:
        """
        Extract audio from video and transcribe using OpenAI Whisper.
        
        Args:
            video_clip: MoviePy VideoFileClip object
            file_name: Name of the video file for logging
            
        Returns:
            Transcribed text, or empty string if extraction fails
        """
        temp_audio_path = None
        
        try:
            # Extract audio to temporary file
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                temp_audio_path = temp_file.name
            
            logger.info(f"Extracting audio to temporary file: {temp_audio_path}")
            audio_clip = video_clip.audio
            audio_clip.write_audiofile(temp_audio_path, verbose=False, logger=None)
            audio_clip.close()
            
            # Transcribe audio using OpenAI Whisper
            logger.info(f"Transcribing audio using Whisper API for {file_name}")
            
            with open(temp_audio_path, "rb") as audio_file:
                transcript_response = self.openai_client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                )
            
            transcript = transcript_response.text
            
            # Track token usage for cost tracking
            # Whisper pricing: $0.006/minute (approximately)
            duration_minutes = video_clip.duration / 60
            cost_usd = duration_minutes * 0.006
            
            logger.info(
                f"Whisper transcription complete: {len(transcript)} characters, "
                f"duration: {duration_minutes:.2f} minutes, cost: ${cost_usd:.4f}",
                extra={
                    "duration_minutes": duration_minutes,
                    "cost_usd": cost_usd,
                    "model": "whisper-1",
                },
            )
            
            # Log cost tracking (use a dummy tenant_id since we don't have context here)
            log_cost(
                tenant_id="unknown",
                agent="video_parser",
                model="whisper-1",
                tokens=0,  # Whisper doesn't return token count
                cost_usd=cost_usd,
                cached=False,
            )
            
            return transcript
            
        except Exception as e:
            logger.error(f"Failed to extract/transcribe audio for {file_name}: {str(e)}")
            return ""
            
        finally:
            # Clean up temporary audio file
            if temp_audio_path and os.path.exists(temp_audio_path):
                try:
                    os.unlink(temp_audio_path)
                except Exception as e:
                    logger.warning(f"Failed to delete temporary audio file: {str(e)}")
    
    def _extract_frame_ocr(
        self, file_path: str, duration_seconds: float, file_name: str
    ) -> tuple[str, int]:
        """
        Extract key frames every 30 seconds and run OCR on each.
        
        Args:
            file_path: Path to the video file
            duration_seconds: Duration of the video in seconds
            file_name: Name of the video file for logging
            
        Returns:
            Tuple of (combined OCR text, number of frames processed)
        """
        ocr_texts = []
        frame_count = 0
        temp_frame_path = None
        
        try:
            # Open video file with OpenCV
            cap = cv2.VideoCapture(file_path)
            
            if not cap.isOpened():
                logger.error(f"Failed to open video file with OpenCV: {file_path}")
                return "", 0
            
            # Get video properties
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            logger.info(
                f"Video properties: FPS={fps}, total_frames={total_frames}, "
                f"duration={duration_seconds:.2f}s"
            )
            
            # Extract frames every 30 seconds
            frame_interval = 30  # seconds
            frame_indices = []
            
            for timestamp in range(0, int(duration_seconds), frame_interval):
                frame_index = int(timestamp * fps)
                if frame_index < total_frames:
                    frame_indices.append(frame_index)
            
            logger.info(f"Extracting {len(frame_indices)} key frames for OCR")
            
            # Process each frame
            for frame_index in frame_indices:
                try:
                    # Set frame position
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                    
                    # Read frame
                    ret, frame = cap.read()
                    
                    if not ret:
                        logger.warning(f"Failed to read frame at index {frame_index}")
                        continue
                    
                    # Save frame as temporary image
                    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp_file:
                        temp_frame_path = temp_file.name
                    
                    cv2.imwrite(temp_frame_path, frame)
                    
                    # Run OCR on the frame
                    ocr_result = self.ocr_parser.parse(temp_frame_path, "jpg")
                    
                    if ocr_result.extracted_text:
                        ocr_texts.append(ocr_result.extracted_text)
                        frame_count += 1
                        logger.debug(
                            f"Frame {frame_index} OCR: {len(ocr_result.extracted_text)} characters"
                        )
                    else:
                        logger.warning(f"Frame {frame_index} OCR returned no text")
                    
                    # Clean up temporary frame file
                    if temp_frame_path and os.path.exists(temp_frame_path):
                        os.unlink(temp_frame_path)
                        temp_frame_path = None
                        
                except Exception as e:
                    logger.error(f"Failed to process frame {frame_index}: {str(e)}")
                    # Continue to next frame
                    if temp_frame_path and os.path.exists(temp_frame_path):
                        try:
                            os.unlink(temp_frame_path)
                        except Exception:
                            pass
                    temp_frame_path = None
            
            cap.release()
            
            # Combine all OCR texts
            combined_ocr = "\n\n".join(ocr_texts)
            
            logger.info(
                f"Frame OCR complete: {frame_count}/{len(frame_indices)} frames processed, "
                f"total OCR text length: {len(combined_ocr)}"
            )
            
            return combined_ocr, frame_count
            
        except Exception as e:
            logger.error(f"Failed to extract frame OCR for {file_name}: {str(e)}")
            return "", 0
            
        finally:
            # Clean up
            if temp_frame_path and os.path.exists(temp_frame_path):
                try:
                    os.unlink(temp_frame_path)
                except Exception as e:
                    logger.warning(f"Failed to delete temporary frame file: {str(e)}")
