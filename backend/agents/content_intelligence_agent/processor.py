import httpx
import fitz
import docx
import pandas as pd
import base64
import hashlib
import logging
from pathlib import Path
from typing import Optional
from pydantic import BaseModel
from config.settings import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class ProcessedContent(BaseModel):
    extracted_text: str
    summary: str
    topic_tags: list[str]
    content_type: str
    word_count: int
    file_type: str
    is_scanned: bool = False
    error: Optional[str] = None


class ContentProcessor:
    
    async def extract_raw_text(
        self,
        file_path: str,
        file_type: str,
        file_name: str
    ) -> str:
        """Parse the file content and return raw extracted text."""
        logger.info(f"Extracting raw text from file: {file_name} type: {file_type}")
        
        file_type_clean = file_type.lower().strip(".")
        
        if file_type_clean == "pdf":
            text = await self._parse_pdf(file_path)
        elif file_type_clean == "docx":
            text = await self._parse_docx(file_path)
        elif file_type_clean in ["xlsx", "csv"]:
            text = await self._parse_excel(file_path, file_type_clean)
        elif file_type_clean in ["mp3", "wav", "mp4", "mov"]:
            text = await self._transcribe_audio_video(file_path)
        elif file_type_clean in ["jpg", "jpeg", "png", "gif"]:
            text = await self._describe_image(file_path)
        elif file_type_clean == "txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        else:
            raise ValueError(f"Unsupported file type: {file_type}")
            
        if not text or len(text.strip()) < 50:
            raise ValueError("Could not extract meaningful text from file")
            
        return text

    async def enrich_content(self, text: str) -> tuple[str, list[str], str]:
        """Generate summary, extract topics, and classify content type using LLMs."""
        summary = await self._generate_summary(text)
        topic_tags = await self._extract_topics(text)
        content_type = await self._classify_content(text, topic_tags)
        return summary, topic_tags, content_type

    async def process_file(
        self,
        file_path: str,
        file_type: str,
        file_name: str
    ) -> ProcessedContent:
        logger.info(f"Processing file: {file_name} type: {file_type}")
        try:
            text = await self.extract_raw_text(file_path, file_type, file_name)
            summary, topic_tags, content_type = await self.enrich_content(text)
            
            return ProcessedContent(
                extracted_text=text[:10000],
                summary=summary,
                topic_tags=topic_tags,
                content_type=content_type,
                word_count=len(text.split()),
                file_type=file_type
            )
        except Exception as e:
            logger.error(f"Error processing file {file_name}: {str(e)}")
            return ProcessedContent(
                extracted_text="",
                summary="",
                topic_tags=[],
                content_type="unknown",
                word_count=0,
                file_type=file_type,
                error=str(e)
            )
    
    async def _parse_pdf(self, file_path: str) -> str:
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        
        if len(text.strip()) < 100 and len(doc) > 1:
            text = await self._ocr_with_gemini(file_path, "application/pdf")
        
        return text
    
    async def _parse_docx(self, file_path: str) -> str:
        document = docx.Document(file_path)
        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
        
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                if row_text:
                    paragraphs.append(row_text)
        
        return "\n\n".join(paragraphs)
    
    async def _parse_excel(self, file_path: str, file_type: str) -> str:
        if file_type == "csv":
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)
        
        summary_parts = []
        summary_parts.append(f"Data contains {len(df)} rows and {len(df.columns)} columns.")
        summary_parts.append(f"Columns: {', '.join(df.columns.tolist())}")
        
        for col in df.select_dtypes(include=["number"]).columns[:5]:
            summary_parts.append(
                f"{col}: min={df[col].min():.1f}, max={df[col].max():.1f}, avg={df[col].mean():.1f}"
            )
        
        return "\n".join(summary_parts)
    
    async def _transcribe_audio_video(self, file_path: str) -> str:
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        
        file_b64 = base64.b64encode(file_bytes).decode("utf-8")
        
        import google.generativeai as genai
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        model = genai.GenerativeModel("gemini-2.0-flash")
        
        response = model.generate_content([
            {
                "inline_data": {
                    "mime_type": "audio/mp3",
                    "data": file_b64
                }
            },
            "Transcribe all spoken content from this audio/video. Return only the transcript text."
        ])
        
        return response.text
    
    async def _describe_image(self, file_path: str) -> str:
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        
        file_b64 = base64.b64encode(file_bytes).decode("utf-8")
        
        import google.generativeai as genai
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        model = genai.GenerativeModel("gemini-2.0-flash")
        
        response = model.generate_content([
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": file_b64
                }
            },
            "Describe all text, data, charts, and content visible in this image in full detail. This is for healthcare marketing content creation."
        ])
        
        return response.text
    
    async def _ocr_with_gemini(self, file_path: str, mime_type: str) -> str:
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        
        file_b64 = base64.b64encode(file_bytes).decode("utf-8")
        
        import google.generativeai as genai
        genai.configure(api_key=settings.GOOGLE_API_KEY)
        model = genai.GenerativeModel("gemini-2.0-flash")
        
        response = model.generate_content([
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": file_b64
                }
            },
            "Extract all text from this document. Return only the extracted text preserving paragraph structure."
        ])
        
        return response.text
    
    async def _generate_summary(self, text: str) -> str:
        from groq import Groq
        client = Groq(api_key=settings.GROQ_API_KEY)
        
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You are a healthcare content analyst. Summarize content concisely."
                },
                {
                    "role": "user",
                    "content": f"Summarize this healthcare content in 150 words maximum. Focus on the key medical or health insights:\n\n{text[:3000]}"
                }
            ],
            max_tokens=300,
            temperature=0.3
        )
        
        return response.choices[0].message.content.strip()
    
    async def _extract_topics(self, text: str) -> list[str]:
        from groq import Groq
        client = Groq(api_key=settings.GROQ_API_KEY)
        
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {
                    "role": "user",
                    "content": f"""Extract 5-8 topic tags from this healthcare content.
Return ONLY a JSON array of lowercase strings.
Example: ["cardiology", "heart-health", "prevention"]
No other text.

Content: {text[:2000]}"""
                }
            ],
            max_tokens=100,
            temperature=0.1
        )
        
        import json
        try:
            tags_text = response.choices[0].message.content.strip()
            tags_text = tags_text.replace("```json", "").replace("```", "").strip()
            tags = json.loads(tags_text)
            return [str(t).lower() for t in tags[:8]]
        except:
            return ["healthcare", "hospital", "medical"]
    
    async def _classify_content(
        self, text: str, tags: list[str]
    ) -> str:
        content_lower = text.lower()
        
        if any(word in content_lower for word in
               ["research", "study", "trial", "breakthrough", "discovery"]):
            return "research_update"
        elif any(word in content_lower for word in
                 ["doctor", "dr.", "surgeon", "specialist", "expert"]):
            return "doctor_branding"
        elif any(word in content_lower for word in
                 ["tips", "how to", "guide", "education", "awareness"]):
            return "patient_education"
        elif any(word in content_lower for word in
                 ["services", "facilities", "department", "centre", "center"]):
            return "hospital_marketing"
        elif any(word in content_lower for word in
                 ["camp", "event", "community", "outreach", "free"]):
            return "community_outreach"
        else:
            return "medical_awareness"


content_processor = ContentProcessor()
