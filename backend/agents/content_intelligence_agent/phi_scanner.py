import tempfile
import time
from pathlib import Path
from typing import List

from presidio_analyzer import AnalyzerEngine
from pydantic import BaseModel

from observability.logging import get_logger, log_phi_detection

logger = get_logger(__name__)

# Spacy model download command:
# python -m spacy download en_core_web_sm


class PHIScanResult(BaseModel):
    """Result of PHI scanning operation."""
    phi_detected: bool
    entities_found: List[dict]
    highest_confidence: float
    scan_duration_ms: int


class PHIDetectedError(Exception):
    """Raised when PHI is detected in content."""

    def __init__(self, phi_result: PHIScanResult):
        self.phi_result = phi_result
        super().__init__(f"PHI detected with {len(phi_result.entities_found)} entities")


class PHIScanner:
    """Scanner for detecting Protected Health Information using Microsoft Presidio."""

    RECOGNIZERS = [
        "PERSON",
        "PHONE_NUMBER",
        "EMAIL_ADDRESS",
        "MEDICAL_RECORD",
        "US_SSN",
        "US_PASSPORT",
        "US_BANK_NUMBER",
        "LOCATION",
        "NRP",
        "IP_ADDRESS",
    ]

    PHI_CONFIDENCE_THRESHOLD = 0.7

    def __init__(self):
        """Initialize the PHI scanner with Presidio AnalyzerEngine."""
        try:
            from presidio_analyzer.nlp_engine import NlpEngineProvider
            nlp_config = {
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
            }
            provider = NlpEngineProvider(nlp_configuration=nlp_config)
            nlp_engine = provider.create_engine()
            self.analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
        except Exception as e:
            logger.warning(f"Failed to initialize custom NLP engine, falling back to default: {e}")
            self.analyzer = AnalyzerEngine()

    def scan(self, text: str, tenant_id: str) -> PHIScanResult:
        """
        Scan text for PHI entities.

        Args:
            text: Text to scan for PHI
            tenant_id: Tenant ID for logging purposes

        Returns:
            PHIScanResult with detection details

        Raises:
            PHIDetectedError: If PHI is detected with confidence >= 0.7
        """
        start_time = time.perf_counter()

        results = self.analyzer.analyze(
            text=text,
            entities=self.RECOGNIZERS,
            language="en",
        )

        end_time = time.perf_counter()
        scan_duration_ms = int((end_time - start_time) * 1000)

        entities_found = []
        highest_confidence = 0.0

        for result in results:
            snippet_end = min(result.start + 20, len(text))
            entity_info = {
                "entity_type": result.entity_type,
                "score": result.score,
                "text_snippet": text[result.start:snippet_end],
            }
            entities_found.append(entity_info)

            if result.score > highest_confidence:
                highest_confidence = result.score

        phi_detected = any(
            entity["score"] >= self.PHI_CONFIDENCE_THRESHOLD
            for entity in entities_found
        )

        scan_result = PHIScanResult(
            phi_detected=phi_detected,
            entities_found=entities_found,
            highest_confidence=highest_confidence,
            scan_duration_ms=scan_duration_ms,
        )

        if phi_detected:
            entity_types = [e["entity_type"] for e in entities_found]
            log_phi_detection(
                tenant_id=tenant_id,
                entity_types=entity_types,
                file_id="inline-scan",
            )
            raise PHIDetectedError(scan_result)

        logger.info(
            "No PHI detected",
            extra={"tenant_id": tenant_id, "duration_ms": scan_duration_ms},
        )

        return scan_result

    async def scan_file_content(
        self,
        file_content: bytes,
        file_type: str,
        tenant_id: str = "unknown",
    ) -> PHIScanResult:
        """
        Scan file content for PHI.

        Args:
            file_content: Raw file content as bytes
            file_type: File type (extension without dot)
            tenant_id: Tenant ID for logging

        Returns:
            PHIScanResult with detection details
        """
        normalized_type = file_type.lower().lstrip(".")

        if normalized_type in ["mp3", "wav", "mp4", "mov"]:
            return PHIScanResult(
                phi_detected=False,
                entities_found=[],
                highest_confidence=0.0,
                scan_duration_ms=0,
            )

        if normalized_type in ["txt", "csv"]:
            try:
                text = file_content.decode("utf-8")
                return self.scan(text, tenant_id=tenant_id)
            except UnicodeDecodeError:
                return await self._scan_binary_file(file_content, normalized_type, tenant_id)

        return await self._scan_binary_file(file_content, normalized_type, tenant_id)

    async def _scan_binary_file(
        self,
        file_content: bytes,
        file_type: str,
        tenant_id: str,
    ) -> PHIScanResult:
        """
        Scan binary file content for PHI by extracting text first.

        Args:
            file_content: Raw file content as bytes
            file_type: File type (extension without dot)
            tenant_id: Tenant ID for logging

        Returns:
            PHIScanResult with detection details
        """
        start_time = time.perf_counter()

        suffix = f".{file_type}"
        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
                temp_file.write(file_content)
                temp_path = temp_file.name

            extracted_text = self._extract_text_from_file(temp_path, file_type)

            if not extracted_text.strip():
                end_time = time.perf_counter()
                return PHIScanResult(
                    phi_detected=False,
                    entities_found=[],
                    highest_confidence=0.0,
                    scan_duration_ms=int((end_time - start_time) * 1000),
                )

            return self.scan(extracted_text, tenant_id=tenant_id)

        except PHIDetectedError:
            raise
        except Exception as exc:
            logger.error(
                "Binary PHI scan failed",
                extra={"tenant_id": tenant_id, "file_type": file_type, "error": str(exc)},
            )
            end_time = time.perf_counter()
            return PHIScanResult(
                phi_detected=False,
                entities_found=[],
                highest_confidence=0.0,
                scan_duration_ms=int((end_time - start_time) * 1000),
            )
        finally:
            if temp_path:
                Path(temp_path).unlink(missing_ok=True)

    def _extract_text_from_file(self, file_path: str, file_type: str) -> str:
        """Extract text from a binary file using the appropriate parser."""
        if file_type == "pdf":
            from agents.content_intelligence_agent.parsers.pdf_parser import PDFParser
            from agents.content_intelligence_agent.parsers.ocr_parser import OCRParser

            pdf_result = PDFParser().parse(file_path)
            if pdf_result.error_message:
                return ""

            if pdf_result.is_scanned:
                ocr_result = OCRParser().parse(file_path, "pdf")
                return ocr_result.extracted_text if not ocr_result.error_message else ""

            return pdf_result.extracted_text

        if file_type == "docx":
            from agents.content_intelligence_agent.parsers.docx_parser import DOCXParser

            result = DOCXParser().parse(file_path)
            return result.extracted_text if not result.error_message else ""

        if file_type in ["xlsx", "csv"]:
            from agents.content_intelligence_agent.parsers.excel_parser import ExcelParser

            result = ExcelParser().parse(file_path)
            return result.extracted_text if not result.error_message else ""

        if file_type in ["jpg", "jpeg", "png", "gif"]:
            from agents.content_intelligence_agent.parsers.image_parser import ImageParser

            result = ImageParser().parse(file_path)
            return result.extracted_text if not result.error_message else ""

        if file_type in ["mp3", "wav"]:
            from agents.content_intelligence_agent.parsers.audio_parser import AudioParser

            result = AudioParser().parse(file_path)
            return result.extracted_text if not result.error_message else ""

        return ""
