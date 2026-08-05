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
    """Result of OCR parsing operation."""
    extracted_text: str
    page_count: int
    metadata: dict
    is_scanned: bool
    word_count: int
    error_message: str


class OCRParser:
    """Parser for OCR using Google Gemini Flash on scanned PDFs and images."""
    
    def __init__(self):
        """Initialize the OCR parser with Google API key."""
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        self.model = genai.GenerativeModel("gemini-2.0-flash")
    
    def parse(self, file_path: str, file_type: str) -> ParseResult:
        """
        Parse a file using OCR with Gemini Flash.
        
        Args:
            file_path: Path to the file (scanned PDF or image)
            file_type: File type (pdf, jpg, jpeg, png, gif)
            
        Returns:
            ParseResult with extracted text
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
                    "Extract all text content from this document. "
                    "Return only the extracted text, no commentary. "
                    "Preserve paragraph structure with newlines."
                )
                
                # Prepare the image part for Gemini
                mime_type = self._get_mime_type(file_type)
                image_part = {
                    "mime_type": mime_type,
                    "data": base64_data,
                }
                
                # Call Gemini Flash API
                generation_config = genai.types.GenerationConfig(
                    max_output_tokens=8000,
                    temperature=0.0,
                )
                
                response = self.model.generate_content(
                    [prompt, image_part],
                    generation_config=generation_config,
                )
                
                # Extract text from response
                extracted_text = response.text
                
                # Track token usage for cost tracking
                if hasattr(response, "usage_metadata") and response.usage_metadata:
                    prompt_tokens = response.usage_metadata.prompt_token_count or 0
                    completion_tokens = response.usage_metadata.candidates_token_count or 0
                    total_tokens = response.usage_metadata.total_token_count or 0
                    
                    # Estimate cost (Gemini Flash pricing)
                    # Flash: $0.075/1M input tokens, $0.15/1M output tokens
                    cost_usd = (prompt_tokens * 0.075 / 1_000_000) + (completion_tokens * 0.15 / 1_000_000)
                    
                    logger.info(
                        f"OCR token usage: {total_tokens} tokens, cost: ${cost_usd:.6f}",
                        extra={
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": total_tokens,
                            "cost_usd": cost_usd,
                            "model": "gemini-2.0-flash",
                        },
                    )
                    
                    # Log cost tracking (use a dummy tenant_id since we don't have context here)
                    log_cost(
                        tenant_id="unknown",
                        agent="ocr_parser",
                        model="gemini-2.0-flash",
                        tokens=total_tokens,
                        cost_usd=cost_usd,
                        cached=False,
                    )
                
                # Count words
                word_count = len(extracted_text.split()) if extracted_text else 0
                
                # Return result
                return ParseResult(
                    extracted_text=extracted_text,
                    page_count=1,  # OCR treats as single document
                    metadata={
                        "source": "gemini-2.0-flash-ocr",
                        "file_type": file_type,
                    },
                    is_scanned=True,  # Always True for OCR
                    word_count=word_count,
                    error_message="",
                )
                
            except Exception as e:
                if attempt < max_retries:
                    logger.warning(
                        f"OCR attempt {attempt + 1} failed, retrying in {retry_delay}s: {str(e)}"
                    )
                    time.sleep(retry_delay)
                else:
                    # All retries exhausted
                    logger.error(f"OCR failed after {max_retries + 1} attempts: {str(e)}")
                    return ParseResult(
                        extracted_text="",
                        page_count=0,
                        metadata={},
                        is_scanned=True,
                        word_count=0,
                        error_message=str(e),
                    )
        
        # Should not reach here
        return ParseResult(
            extracted_text="",
            page_count=0,
            metadata={},
            is_scanned=True,
            word_count=0,
            error_message="Unknown error",
        )
    
    def _get_mime_type(self, file_type: str) -> str:
        """Get MIME type for file type."""
        mime_map = {
            "pdf": "application/pdf",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "gif": "image/gif",
        }
        return mime_map.get(file_type.lower(), "application/octet-stream")
