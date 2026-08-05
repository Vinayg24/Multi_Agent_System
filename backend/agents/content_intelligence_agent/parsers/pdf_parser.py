from typing import Optional

import fitz  # PyMuPDF
from pydantic import BaseModel


class ParseResult(BaseModel):
    """Result of PDF parsing operation."""
    extracted_text: str
    page_count: int
    metadata: dict
    is_scanned: bool
    word_count: int
    error_message: str


class PDFParser:
    """Parser for PDF files using PyMuPDF (fitz)."""
    
    def parse(self, file_path: str) -> ParseResult:
        """
        Parse a PDF file and extract text and metadata.
        
        Args:
            file_path: Path to the PDF file
            
        Returns:
            ParseResult with extracted information
        """
        doc = None
        try:
            # Open the PDF document
            doc = fitz.open(file_path)
            
            # Extract text from all pages
            extracted_text = ""
            for page in doc:
                extracted_text += page.get_text()
            
            # Get page count
            page_count = doc.page_count
            
            # Determine if scanned (no text layer)
            # If total text length < 100 chars for multi-page PDF, likely scanned
            is_scanned = page_count > 1 and len(extracted_text) < 100
            
            # Extract metadata
            metadata = {
                "title": doc.metadata.get("title", ""),
                "author": doc.metadata.get("author", ""),
                "creation_date": doc.metadata.get("creationDate", ""),
                "keywords": doc.metadata.get("keywords", ""),
            }
            
            # Count words
            word_count = len(extracted_text.split()) if extracted_text else 0
            
            return ParseResult(
                extracted_text=extracted_text,
                page_count=page_count,
                metadata=metadata,
                is_scanned=is_scanned,
                word_count=word_count,
                error_message="",
            )
            
        except Exception as e:
            # Return error result on any failure
            return ParseResult(
                extracted_text="",
                page_count=0,
                metadata={},
                is_scanned=False,
                word_count=0,
                error_message=str(e),
            )
        finally:
            # Always close the document
            if doc is not None:
                doc.close()
