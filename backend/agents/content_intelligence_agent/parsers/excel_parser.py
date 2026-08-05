from typing import Optional

import openpyxl
import pandas as pd
from pydantic import BaseModel


class ParseResult(BaseModel):
    """Result of Excel parsing operation."""
    extracted_text: str
    page_count: int
    metadata: dict
    is_scanned: bool
    word_count: int
    error_message: str


class ExcelParser:
    """Parser for Excel and CSV files using openpyxl and pandas."""
    
    def parse(self, file_path: str) -> ParseResult:
        """
        Parse an Excel or CSV file and extract data summary.
        
        Args:
            file_path: Path to the Excel (.xlsx) or CSV file
            
        Returns:
            ParseResult with extracted information
        """
        try:
            # Determine file type
            if file_path.endswith(".csv"):
                return self._parse_csv(file_path)
            else:
                return self._parse_excel(file_path)
                
        except Exception as e:
            return ParseResult(
                extracted_text="",
                page_count=0,
                metadata={},
                is_scanned=False,
                word_count=0,
                error_message=str(e),
            )
    
    def _parse_excel(self, file_path: str) -> ParseResult:
        """Parse Excel file using openpyxl."""
        workbook = openpyxl.load_workbook(file_path, data_only=True)
        
        extracted_text = []
        sheet_summaries = []
        
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            sheet_data = []
            
            # Extract data from sheet
            for row in sheet.iter_rows(values_only=True):
                row_data = [str(cell) if cell is not None else "" for cell in row]
                if any(row_data):  # Skip empty rows
                    sheet_data.append(" | ".join(row_data))
            
            # Analyze data type
            data_type = self._detect_data_type(sheet_data)
            
            # Generate summary
            summary = self._generate_summary(sheet_data, data_type, sheet_name)
            sheet_summaries.append(summary)
            extracted_text.extend(sheet_data)
        
        full_text = "\n".join(sheet_summaries)
        word_count = len(full_text.split()) if full_text else 0
        
        metadata = {
            "sheet_count": len(workbook.sheetnames),
            "sheet_names": workbook.sheetnames,
            "data_types": [self._detect_data_type([]) for _ in workbook.sheetnames],
        }
        
        workbook.close()
        
        return ParseResult(
            extracted_text=full_text,
            page_count=len(workbook.sheetnames),
            metadata=metadata,
            is_scanned=False,
            word_count=word_count,
            error_message="",
        )
    
    def _parse_csv(self, file_path: str) -> ParseResult:
        """Parse CSV file using pandas."""
        df = pd.read_csv(file_path)
        
        # Convert to text summary
        summary_parts = []
        summary_parts.append(f"CSV File Analysis")
        summary_parts.append(f"Total rows: {len(df)}")
        summary_parts.append(f"Total columns: {len(df.columns)}")
        summary_parts.append(f"Columns: {', '.join(df.columns)}")
        
        # Analyze each column
        for col in df.columns:
            col_data = df[col].dropna()
            if col_data.dtype in ['int64', 'float64']:
                summary_parts.append(
                    f"Column {col}: numeric, range from {col_data.min()} to {col_data.max()}, "
                    f"average {col_data.mean():.2f}"
                )
            else:
                summary_parts.append(
                    f"Column {col}: text, {col_data.nunique()} unique values"
                )
        
        # Detect data type
        data_type = self._detect_data_type_from_columns(df.columns)
        summary_parts.append(f"Detected data type: {data_type}")
        
        full_text = "\n".join(summary_parts)
        word_count = len(full_text.split()) if full_text else 0
        
        metadata = {
            "row_count": len(df),
            "column_count": len(df.columns),
            "columns": list(df.columns),
            "data_type": data_type,
        }
        
        return ParseResult(
            extracted_text=full_text,
            page_count=1,
            metadata=metadata,
            is_scanned=False,
            word_count=word_count,
            error_message="",
        )
    
    def _detect_data_type(self, sheet_data: list) -> str:
        """Detect the type of data in the sheet."""
        if not sheet_data:
            return "unknown"
        
        text = " ".join(sheet_data).lower()
        
        if any(keyword in text for keyword in ["revenue", "expense", "budget", "cost", "profit", "financial"]):
            return "financial"
        elif any(keyword in text for keyword in ["patient", "count", "admission", "discharge", "visit"]):
            return "patient_counts"
        elif any(keyword in text for keyword in ["schedule", "appointment", "time", "date", "shift"]):
            return "schedule"
        elif any(keyword in text for keyword in ["inventory", "stock", "quantity", "item", "product"]):
            return "inventory"
        else:
            return "general"
    
    def _detect_data_type_from_columns(self, columns: list) -> str:
        """Detect data type from column names."""
        col_text = " ".join(columns).lower()
        
        if any(keyword in col_text for keyword in ["revenue", "expense", "budget", "cost", "profit"]):
            return "financial"
        elif any(keyword in col_text for keyword in ["patient", "count", "admission", "discharge"]):
            return "patient_counts"
        elif any(keyword in col_text for keyword in ["schedule", "appointment", "time", "date"]):
            return "schedule"
        elif any(keyword in col_text for keyword in ["inventory", "stock", "quantity", "item"]):
            return "inventory"
        else:
            return "general"
    
    def _generate_summary(self, sheet_data: list, data_type: str, sheet_name: str) -> str:
        """Generate a summary of the sheet data."""
        summary = f"Sheet: {sheet_name}\n"
        summary += f"Data Type: {data_type}\n"
        summary += f"Total rows: {len(sheet_data)}\n"
        
        if sheet_data:
            summary += f"Sample data (first 3 rows):\n"
            for row in sheet_data[:3]:
                summary += f"  {row}\n"
        
        return summary
