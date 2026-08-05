import base64
import time
from typing import Optional

import google.generativeai as genai
from pydantic import BaseModel

from config.settings import get_settings
from observability.logging import get_logger, log_cost

settings = get_settings()
logger = get_logger(__name__)


class ParseResult(BaseModel):
    """Result of audio parsing operation."""
    extracted_text: str
    page_count: int
    metadata: dict
    is_scanned: bool
    word_count: int
    error_message: str


class AudioParser:
    """Parser for audio files using Gemini Flash transcription."""
    
    def __init__(self):
        """Initialize the audio parser with Google API key."""
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        self.model = genai.GenerativeModel("gemini-2.0-flash")
    
    def parse(self, file_path: str) -> ParseResult:
        """
        Parse an audio file using Gemini Flash transcription.
        
        Args:
            file_path: Path to the audio file (mp3, wav)
            
        Returns:
            ParseResult with transcribed text
        """
        max_retries = 2
        retry_delay = 5  # seconds
        
        for attempt in range(max_retries + 1):
            try:
                # Read file as bytes
                with open(file_path, "rb") as f:
                    file_bytes = f.read()
                
                # Convert to base64
                base64_data = base64.b64encode(file_bytes).decode("utf-8")
                
                # Prepare the prompt
                prompt = (
                    "Transcribe this audio accurately. "
                    "Include speaker changes if detectable."
                )
                
                # Prepare the audio part for Gemini
                mime_type = self._get_mime_type(file_path)
                audio_part = {
                    "mime_type": mime_type,
                    "data": base64_data,
                }
                
                # Call Gemini Flash API
                generation_config = genai.types.GenerationConfig(
                    max_output_tokens=8000,
                    temperature=0.0,
                )
                
                response = self.model.generate_content(
                    [prompt, audio_part],
                    generation_config=generation_config,
                )
                
                # Extract transcript from response
                transcript = response.text
                
                # Track token usage for cost tracking
                if hasattr(response, "usage_metadata") and response.usage_metadata:
                    prompt_tokens = response.usage_metadata.prompt_token_count or 0
                    completion_tokens = response.usage_metadata.candidates_token_count or 0
                    total_tokens = response.usage_metadata.total_token_count or 0
                    
                    # Estimate cost (Gemini Flash pricing)
                    cost_usd = (prompt_tokens * 0.075 / 1_000_000) + (completion_tokens * 0.15 / 1_000_000)
                    
                    logger.info(
                        f"Audio transcription token usage: {total_tokens} tokens, cost: ${cost_usd:.6f}",
                        extra={
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": total_tokens,
                            "cost_usd": cost_usd,
                            "model": "gemini-2.0-flash",
                        },
                    )
                    
                    log_cost(
                        tenant_id="unknown",
                        agent="audio_parser",
                        model="gemini-2.0-flash",
                        tokens=total_tokens,
                        cost_usd=cost_usd,
                        cached=False,
                    )
                
                # Count words
                word_count = len(transcript.split()) if transcript else 0
                
                # Estimate duration (rough estimate based on file size)
                duration_seconds = len(file_bytes) / 16000  # Rough estimate for 16kbps audio
                
                # Return result
                return ParseResult(
                    extracted_text=transcript,
                    page_count=1,
                    metadata={
                        "source": "gemini-2.0-flash-transcription",
                        "duration_seconds": duration_seconds,
                    },
                    is_scanned=False,
                    word_count=word_count,
                    error_message="",
                )
                
            except Exception as e:
                if attempt < max_retries:
                    logger.warning(
                        f"Audio transcription attempt {attempt + 1} failed, retrying in {retry_delay}s: {str(e)}"
                    )
                    time.sleep(retry_delay)
                else:
                    logger.error(f"Audio transcription failed after {max_retries + 1} attempts: {str(e)}")
                    return ParseResult(
                        extracted_text="",
                        page_count=0,
                        metadata={},
                        is_scanned=False,
                        word_count=0,
                        error_message=str(e),
                    )
        
        return ParseResult(
            extracted_text="",
            page_count=0,
            metadata={},
            is_scanned=False,
            word_count=0,
            error_message="Unknown error",
        )
    
    def _get_mime_type(self, file_path: str) -> str:
        """Get MIME type for audio file."""
        if file_path.endswith(".mp3"):
            return "audio/mpeg"
        elif file_path.endswith(".wav"):
            return "audio/wav"
        else:
            return "audio/mpeg"
