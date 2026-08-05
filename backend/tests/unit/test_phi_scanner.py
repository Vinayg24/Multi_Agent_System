"""
Unit tests for PHI scanner.
"""
import pytest
from unittest.mock import Mock, patch
from presidio_analyzer import RecognizerResult

from agents.content_intelligence_agent.phi_scanner import (
    PHIDetectedError,
    PHIScanResult,
    PHIScanner,
)


@pytest.fixture
def mock_analyzer():
    """Mock Presidio AnalyzerEngine."""
    analyzer = Mock()
    return analyzer


@pytest.fixture
def phi_scanner(mock_analyzer):
    """Fixture for PHIScanner with mocked analyzer."""
    scanner = PHIScanner.__new__(PHIScanner)
    scanner.analyzer = mock_analyzer
    scanner.RECOGNIZERS = [
        "PERSON",
        "DATE_TIME",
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
    scanner.PHI_CONFIDENCE_THRESHOLD = 0.7
    return scanner


# Test cases that MUST trigger PHI detection

def test_detects_patient_name(phi_scanner, mock_analyzer):
    """Test that patient name is detected."""
    text = "Patient: John Smith was admitted yesterday."
    
    # Mock analyzer to return PERSON entity with high confidence
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=9,
            end=18,
            score=0.95,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert len(phi_result.entities_found) == 1
    assert phi_result.entities_found[0]["entity_type"] == "PERSON"
    assert phi_result.entities_found[0]["score"] == 0.95


def test_detects_phone_number(phi_scanner, mock_analyzer):
    """Test that phone number is detected."""
    text = "Contact: +1-555-123-4567 for appointments."
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PHONE_NUMBER",
            start=9,
            end=25,
            score=0.98,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "PHONE_NUMBER"
    assert phi_result.entities_found[0]["score"] == 0.98


def test_detects_email(phi_scanner, mock_analyzer):
    """Test that email address is detected."""
    text = "Email: patient@email.com for records."
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="EMAIL_ADDRESS",
            start=7,
            end=24,
            score=0.99,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "EMAIL_ADDRESS"
    assert phi_result.entities_found[0]["score"] == 0.99


def test_detects_date_of_birth(phi_scanner, mock_analyzer):
    """Test that date of birth is detected."""
    text = "DOB: 01/15/1980 is the patient's birth date."
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="DATE_TIME",
            start=5,
            end=15,
            score=0.92,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "DATE_TIME"
    assert phi_result.entities_found[0]["score"] == 0.92


def test_detects_ssn(phi_scanner, mock_analyzer):
    """Test that SSN is detected."""
    text = "SSN: 123-45-6789 for insurance purposes."
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="US_SSN",
            start=5,
            end=16,
            score=0.99,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "US_SSN"
    assert phi_result.entities_found[0]["score"] == 0.99


def test_detects_medical_record(phi_scanner, mock_analyzer):
    """Test that medical record number is detected."""
    text = "MRN: 00123456 for patient identification."
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="MEDICAL_RECORD",
            start=5,
            end=13,
            score=0.88,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "MEDICAL_RECORD"
    assert phi_result.entities_found[0]["score"] == 0.88


def test_detects_address(phi_scanner, mock_analyzer):
    """Test that address is detected."""
    text = "Address: 123 Main Street, Boston MA 02101"
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="LOCATION",
            start=9,
            end=40,
            score=0.85,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert phi_result.entities_found[0]["entity_type"] == "LOCATION"
    assert phi_result.entities_found[0]["score"] == 0.85


def test_combined_phi(phi_scanner, mock_analyzer):
    """Test detection of multiple PHI types together."""
    text = "Patient John Smith, DOB 01/15/1980, phone +1-555-123-4567"
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=8,
            end=17,
            score=0.95,
        ),
        RecognizerResult(
            entity_type="DATE_TIME",
            start=23,
            end=33,
            score=0.92,
        ),
        RecognizerResult(
            entity_type="PHONE_NUMBER",
            start=41,
            end=57,
            score=0.98,
        ),
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert phi_result.phi_detected is True
    assert len(phi_result.entities_found) == 3
    entity_types = [e["entity_type"] for e in phi_result.entities_found]
    assert "PERSON" in entity_types
    assert "DATE_TIME" in entity_types
    assert "PHONE_NUMBER" in entity_types


# Test cases that must NOT trigger PHI detection

def test_clean_medical_content(phi_scanner, mock_analyzer):
    """Test that clean medical content does not trigger PHI detection."""
    text = "Cardiology department offers advanced heart care services."
    
    # Mock analyzer to return no entities or low confidence
    mock_analyzer.analyze.return_value = []
    
    result = phi_scanner.scan(text, tenant_id="test-tenant")
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 0
    assert result.highest_confidence == 0.0


def test_clean_statistics(phi_scanner, mock_analyzer):
    """Test that clean statistics do not trigger PHI detection."""
    text = "Our hospital treated 5000 patients last year."
    
    mock_analyzer.analyze.return_value = []
    
    result = phi_scanner.scan(text, tenant_id="test-tenant")
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 0
    assert result.highest_confidence == 0.0


def test_empty_text(phi_scanner, mock_analyzer):
    """Test that empty text does not trigger PHI detection."""
    text = ""
    
    mock_analyzer.analyze.return_value = []
    
    result = phi_scanner.scan(text, tenant_id="test-tenant")
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 0
    assert result.highest_confidence == 0.0


def test_phi_detected_error_raised(phi_scanner, mock_analyzer):
    """Test that PHIDetectedError is raised, not just returned."""
    text = "Patient: John Smith"
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=9,
            end=18,
            score=0.95,
        )
    ]
    
    # Must raise PHIDetectedError
    with pytest.raises(PHIDetectedError):
        phi_scanner.scan(text, tenant_id="test-tenant")


def test_low_confidence_not_detected(phi_scanner, mock_analyzer):
    """Test that entities below confidence threshold don't trigger detection."""
    text = "Some text that might look like PHI but low confidence."
    
    # Return entity with confidence below threshold (0.7)
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=0,
            end=10,
            score=0.5,  # Below threshold
        )
    ]
    
    result = phi_scanner.scan(text, tenant_id="test-tenant")
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 1
    assert result.entities_found[0]["score"] == 0.5


# Test return value validation

def test_returns_correct_entity_types(phi_scanner, mock_analyzer):
    """Test that entity types are correctly returned in result."""
    text = "Patient John Smith"
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=8,
            end=18,
            score=0.95,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    assert "entity_type" in phi_result.entities_found[0]
    assert "score" in phi_result.entities_found[0]
    assert "text_snippet" in phi_result.entities_found[0]


def test_confidence_score_range(phi_scanner, mock_analyzer):
    """Test that confidence scores are in valid range 0.0 to 1.0."""
    text = "Test text"
    
    # Test with various confidence scores
    test_scores = [0.0, 0.5, 0.7, 0.9, 1.0]
    
    for score in test_scores:
        mock_analyzer.analyze.return_value = [
            RecognizerResult(
                entity_type="PERSON",
                start=0,
                end=10,
                score=score,
            )
        ]
        
        if score >= 0.7:
            with pytest.raises(PHIDetectedError) as exc_info:
                phi_scanner.scan(text, tenant_id="test-tenant")
            phi_result = exc_info.value.phi_result
        else:
            phi_result = phi_scanner.scan(text, tenant_id="test-tenant")
        
        assert 0.0 <= phi_result.highest_confidence <= 1.0
        assert 0.0 <= phi_result.entities_found[0]["score"] <= 1.0


def test_never_returns_full_text_in_snippet(phi_scanner, mock_analyzer):
    """Test that text snippet is always <= 20 characters."""
    text = "This is a very long text that should not be fully returned in the snippet"
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=0,
            end=len(text),
            score=0.95,
        )
    ]
    
    with pytest.raises(PHIDetectedError) as exc_info:
        phi_scanner.scan(text, tenant_id="test-tenant")
    
    phi_result = exc_info.value.phi_result
    snippet = phi_result.entities_found[0]["text_snippet"]
    assert len(snippet) <= 20


def test_scan_duration_measured(phi_scanner, mock_analyzer):
    """Test that scan duration is measured and returned."""
    text = "Test text"
    
    mock_analyzer.analyze.return_value = []
    
    result = phi_scanner.scan(text, tenant_id="test-tenant")
    
    assert result.scan_duration_ms >= 0
    assert isinstance(result.scan_duration_ms, int)


def test_scan_file_content_audio_video(phi_scanner):
    """Test that audio/video files return no PHI (transcription happens later)."""
    import asyncio
    
    file_content = b"fake audio content"
    
    result = asyncio.run(phi_scanner.scan_file_content(file_content, "mp3"))
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 0
    assert result.highest_confidence == 0.0
    assert result.scan_duration_ms == 0
    
    result = asyncio.run(phi_scanner.scan_file_content(file_content, "mp4"))
    
    assert result.phi_detected is False
    assert len(result.entities_found) == 0


def test_scan_file_content_text_file(phi_scanner, mock_analyzer):
    """Test that text files are decoded and scanned."""
    import asyncio
    
    text = "Patient John Smith"
    file_content = text.encode("utf-8")
    
    mock_analyzer.analyze.return_value = [
        RecognizerResult(
            entity_type="PERSON",
            start=8,
            end=18,
            score=0.95,
        )
    ]
    
    with pytest.raises(PHIDetectedError):
        asyncio.run(phi_scanner.scan_file_content(file_content, "txt", tenant_id="test-tenant"))


def test_scan_file_content_binary_file(phi_scanner):
    """Test that invalid binary PDF content returns no PHI after parse attempt."""
    import asyncio

    file_content = b"fake binary content"

    result = asyncio.run(phi_scanner.scan_file_content(file_content, "pdf", tenant_id="test-tenant"))

    assert result.phi_detected is False
    assert len(result.entities_found) == 0
    assert result.highest_confidence == 0.0
    assert result.scan_duration_ms >= 0
