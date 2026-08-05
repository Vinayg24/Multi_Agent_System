from pydantic import BaseModel


class ValidationResult(BaseModel):
    """Result of file validation."""
    is_valid: bool
    error_code: str = ""
    error_message: str = ""
    normalized_type: str = ""


class FileValidator:
    """Validator for uploaded files."""

    # Allowed file extensions (lowercase)
    ALLOWED_EXTENSIONS = {
        "pdf",
        "docx",
        "xlsx",
        "csv",
        "txt",
        "mp3",
        "wav",
        "mp4",
        "mov",
        "jpg",
        "jpeg",
        "png",
        "gif",
    }

    # MIME type mappings
    MIME_TYPE_MAP = {
        "pdf": ["application/pdf"],
        "docx": ["application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
        "xlsx": ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"],
        "csv": ["text/plain", "text/csv"],
        "txt": ["text/plain", "text/csv"],
        "mp3": ["audio/mpeg"],
        "wav": ["audio/wav"],
        "mp4": ["video/mp4"],
        "mov": ["video/quicktime"],
        "jpg": ["image/jpeg"],
        "jpeg": ["image/jpeg"],
        "png": ["image/png"],
        "gif": ["image/gif"],
    }

    # Size limits in bytes
    SIZE_LIMITS = {
        "pdf": 52_428_800,  # 50MB
        "docx": 52_428_800,
        "xlsx": 52_428_800,
        "csv": 52_428_800,
        "txt": 52_428_800,
        "jpg": 26_214_400,  # 25MB
        "jpeg": 26_214_400,
        "png": 26_214_400,
        "gif": 26_214_400,
        "mp3": 209_715_200,  # 200MB
        "wav": 209_715_200,
        "mp4": 524_288_000,  # 500MB
        "mov": 524_288_000,
    }

    # Error codes
    ERROR_UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    ERROR_MIME_MISMATCH = "MIME_MISMATCH"
    ERROR_FILE_TOO_LARGE = "FILE_TOO_LARGE"
    ERROR_EMPTY_FILE = "EMPTY_FILE"

    def validate(
        self,
        file_name: str,
        file_type: str,
        file_size_bytes: int,
        mime_type: str,
    ) -> ValidationResult:
        """
        Validate a file based on extension, MIME type, and size.

        Args:
            file_name: Name of the file
            file_type: File extension (e.g., "pdf", "docx")
            file_size_bytes: Size of the file in bytes
            mime_type: MIME type of the file

        Returns:
            ValidationResult with validation status and details
        """
        # Normalize file type to lowercase without dot
        normalized_type = file_type.lower().lstrip(".")

        # Check for empty file
        if file_size_bytes == 0:
            return ValidationResult(
                is_valid=False,
                error_code=self.ERROR_EMPTY_FILE,
                error_message="File is empty",
                normalized_type=normalized_type,
            )

        # Check if file type is supported
        if normalized_type not in self.ALLOWED_EXTENSIONS:
            return ValidationResult(
                is_valid=False,
                error_code=self.ERROR_UNSUPPORTED_TYPE,
                error_message=f"Unsupported file type: {normalized_type}",
                normalized_type=normalized_type,
            )

        # Check MIME type
        allowed_mime_types = self.MIME_TYPE_MAP.get(normalized_type, [])
        if mime_type.lower() not in allowed_mime_types:
            return ValidationResult(
                is_valid=False,
                error_code=self.ERROR_MIME_MISMATCH,
                error_message=f"MIME type {mime_type} does not match expected types for {normalized_type}: {allowed_mime_types}",
                normalized_type=normalized_type,
            )

        # Check file size
        max_size = self.SIZE_LIMITS.get(normalized_type)
        if file_size_bytes > max_size:
            max_mb = max_size / (1024 * 1024)
            return ValidationResult(
                is_valid=False,
                error_code=self.ERROR_FILE_TOO_LARGE,
                error_message=f"File size {file_size_bytes} bytes exceeds maximum of {max_mb:.0f}MB for {normalized_type}",
                normalized_type=normalized_type,
            )

        # All validations passed
        return ValidationResult(
            is_valid=True,
            error_code="",
            error_message="",
            normalized_type=normalized_type,
        )


if __name__ == "__main__":
    # Unit tests
    validator = FileValidator()

    print("Running FileValidator unit tests...\n")

    # Test 1: Valid PDF
    result = validator.validate("document.pdf", "pdf", 10_000_000, "application/pdf")
    assert result.is_valid == True, "Test 1 failed: Valid PDF should pass"
    assert result.normalized_type == "pdf", "Test 1 failed: Normalized type should be pdf"
    print("✓ Test 1 passed: Valid PDF")

    # Test 2: Valid DOCX
    result = validator.validate("report.docx", "docx", 5_000_000, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert result.is_valid == True, "Test 2 failed: Valid DOCX should pass"
    print("✓ Test 2 passed: Valid DOCX")

    # Test 3: Valid image (PNG)
    result = validator.validate("image.png", "png", 1_000_000, "image/png")
    assert result.is_valid == True, "Test 3 failed: Valid PNG should pass"
    print("✓ Test 3 passed: Valid PNG")

    # Test 4: Unsupported file type
    result = validator.validate("file.exe", "exe", 1000, "application/octet-stream")
    assert result.is_valid == False, "Test 4 failed: EXE should be unsupported"
    assert result.error_code == "UNSUPPORTED_TYPE", "Test 4 failed: Wrong error code"
    print("✓ Test 4 passed: Unsupported file type")

    # Test 5: MIME type mismatch
    result = validator.validate("document.pdf", "pdf", 10_000_000, "image/jpeg")
    assert result.is_valid == False, "Test 5 failed: MIME mismatch should fail"
    assert result.error_code == "MIME_MISMATCH", "Test 5 failed: Wrong error code"
    print("✓ Test 5 passed: MIME type mismatch")

    # Test 6: File too large (PDF)
    result = validator.validate("large.pdf", "pdf", 100_000_000, "application/pdf")
    assert result.is_valid == False, "Test 6 failed: Large PDF should fail"
    assert result.error_code == "FILE_TOO_LARGE", "Test 6 failed: Wrong error code"
    print("✓ Test 6 passed: File too large (PDF)")

    # Test 7: File too large (image)
    result = validator.validate("large.jpg", "jpg", 50_000_000, "image/jpeg")
    assert result.is_valid == False, "Test 7 failed: Large image should fail"
    assert result.error_code == "FILE_TOO_LARGE", "Test 7 failed: Wrong error code"
    print("✓ Test 7 passed: File too large (image)")

    # Test 8: Empty file
    result = validator.validate("empty.pdf", "pdf", 0, "application/pdf")
    assert result.is_valid == False, "Test 8 failed: Empty file should fail"
    assert result.error_code == "EMPTY_FILE", "Test 8 failed: Wrong error code"
    print("✓ Test 8 passed: Empty file")

    # Test 9: Case insensitive extension
    result = validator.validate("document.PDF", "PDF", 10_000_000, "application/pdf")
    assert result.is_valid == True, "Test 9 failed: Uppercase PDF should pass"
    assert result.normalized_type == "pdf", "Test 9 failed: Should normalize to lowercase"
    print("✓ Test 9 passed: Case insensitive extension")

    # Test 10: Extension with dot
    result = validator.validate("document.pdf", ".pdf", 10_000_000, "application/pdf")
    assert result.is_valid == True, "Test 10 failed: Extension with dot should pass"
    assert result.normalized_type == "pdf", "Test 10 failed: Should strip dot"
    print("✓ Test 10 passed: Extension with dot")

    # Test 11: Valid CSV with text/plain MIME
    result = validator.validate("data.csv", "csv", 1_000_000, "text/plain")
    assert result.is_valid == True, "Test 11 failed: CSV with text/plain should pass"
    print("✓ Test 11 passed: CSV with text/plain MIME")

    # Test 12: Valid CSV with text/csv MIME
    result = validator.validate("data.csv", "csv", 1_000_000, "text/csv")
    assert result.is_valid == True, "Test 12 failed: CSV with text/csv should pass"
    print("✓ Test 12 passed: CSV with text/csv MIME")

    # Test 13: Valid MP3
    result = validator.validate("audio.mp3", "mp3", 50_000_000, "audio/mpeg")
    assert result.is_valid == True, "Test 13 failed: Valid MP3 should pass"
    print("✓ Test 13 passed: Valid MP3")

    # Test 14: Valid MP4
    result = validator.validate("video.mp4", "mp4", 100_000_000, "video/mp4")
    assert result.is_valid == True, "Test 14 failed: Valid MP4 should pass"
    print("✓ Test 14 passed: Valid MP4")

    # Test 15: JPEG with jpg extension
    result = validator.validate("photo.jpg", "jpg", 5_000_000, "image/jpeg")
    assert result.is_valid == True, "Test 15 failed: JPG with image/jpeg should pass"
    print("✓ Test 15 passed: JPEG with jpg extension")

    # Test 16: JPEG with jpeg extension
    result = validator.validate("photo.jpeg", "jpeg", 5_000_000, "image/jpeg")
    assert result.is_valid == True, "Test 16 failed: JPEG with jpeg extension should pass"
    print("✓ Test 16 passed: JPEG with jpeg extension")

    # Test 17: Case insensitive MIME type
    result = validator.validate("document.pdf", "pdf", 10_000_000, "Application/PDF")
    assert result.is_valid == True, "Test 17 failed: Case insensitive MIME should pass"
    print("✓ Test 17 passed: Case insensitive MIME type")

    # Test 18: File at exact size limit (PDF)
    result = validator.validate("exact.pdf", "pdf", 52_428_800, "application/pdf")
    assert result.is_valid == True, "Test 18 failed: File at exact limit should pass"
    print("✓ Test 18 passed: File at exact size limit (PDF)")

    # Test 19: File one byte over limit (PDF)
    result = validator.validate("over.pdf", "pdf", 52_428_801, "application/pdf")
    assert result.is_valid == False, "Test 19 failed: File one byte over should fail"
    assert result.error_code == "FILE_TOO_LARGE", "Test 19 failed: Wrong error code"
    print("✓ Test 19 passed: File one byte over limit (PDF)")

    print("\n✅ All unit tests passed!")
