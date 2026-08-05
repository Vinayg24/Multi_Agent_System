from typing import Optional

from docx import Document
from pydantic import BaseModel


class ParseResult(BaseModel):
    """Result of DOCX parsing operation."""
    extracted_text: str
    page_count: int
    metadata: dict
    is_scanned: bool
    word_count: int
    error_message: str


class DOCXParser:
    """Parser for DOCX files using python-docx."""
    
    def parse(self, file_path: str) -> ParseResult:
        """
        Parse a DOCX file and extract text, headings, and tables.
        
        Args:
            file_path: Path to the DOCX file
            
        Returns:
            ParseResult with extracted information
        """
        try:
            doc = Document(file_path)
            
            extracted_text = []
            headings = []
            paragraph_count = 0
            
            # Extract paragraphs and headings
            for para in doc.paragraphs:
                if para.text.strip():
                    # Check if it's a heading
                    if para.style.name.startswith("Heading"):
                        headings.append(para.text)
                    extracted_text.append(para.text)
                    paragraph_count += 1
            
            # Extract tables
            table_text = []
            for table in doc.tables:
                for row in table.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    table_text.append(" | ".join(row_data))
            
            # Combine all text
            full_text = "\n".join(extracted_text)
            if table_text:
                full_text += "\n\nTables:\n" + "\n".join(table_text)
            
            # Count words
            word_count = len(full_text.split()) if full_text else 0
            
            # Metadata
            metadata = {
                "paragraph_count": paragraph_count,
                "heading_count": len(headings),
                "table_count": len(doc.tables),
                "headings": headings[:10],  # First 10 headings
            }
            
            return ParseResult(
                extracted_text=full_text,
                page_count=paragraph_count,  # Approximate pages
                metadata=metadata,
                is_scanned=False,
                word_count=word_count,
                error_message="",
            )
            
        except Exception as e:
            return ParseResult(
                extracted_text="",
                page_count=0,
                metadata={},
                is_scanned=False,
                word_count=0,
                error_message=str(e),
            )
