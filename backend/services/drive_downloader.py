"""
Google Drive file downloader service.

Determines media type from MIME type and delegates actual download to the
existing Google Drive service-account integration.

Usage:
    from services.drive_downloader import download_drive_file, get_media_type, cleanup_file
"""
import os
import logging
import asyncio
from typing import Optional

logger = logging.getLogger(__name__)

# ─── MIME-type → media_type mapping ──────────────────────────────────────────

SUPPORTED_IMAGE_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
}

SUPPORTED_VIDEO_TYPES: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-msvideo": ".avi",
    "video/mpeg": ".mpeg",
    "video/webm": ".webm",
}

SUPPORTED_DOC_TYPES: dict[str, str] = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.ms-powerpoint": ".ppt",
    # Google Workspace exports (already converted by Drive API)
    "application/vnd.google-apps.document": ".pdf",
    "application/vnd.google-apps.presentation": ".pdf",
}

SUPPORTED_AUDIO_TYPES: dict[str, str] = {
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/mp4": ".m4a",
}

MAX_VIDEO_SIZE_BYTES = 200 * 1024 * 1024   # 200 MB
MAX_IMAGE_SIZE_BYTES = 100 * 1024 * 1024   # 100 MB
MAX_DOC_SIZE_BYTES   = 100 * 1024 * 1024   # 100 MB


def get_media_type(mime_type: str) -> str:
    """
    Return 'image', 'video', 'document', 'audio', or 'none' for a given MIME type.
    """
    if not mime_type:
        return "none"
    if mime_type in SUPPORTED_IMAGE_TYPES:
        return "image"
    if mime_type in SUPPORTED_VIDEO_TYPES:
        return "video"
    if mime_type in SUPPORTED_DOC_TYPES:
        return "document"
    if mime_type in SUPPORTED_AUDIO_TYPES:
        return "audio"
    # Broad prefix fallbacks
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("video/"):
        return "video"
    if mime_type.startswith("audio/"):
        return "audio"
    return "none"


async def download_drive_file(
    drive_file_id: str,
    file_name: str,
    mime_type: str,
) -> tuple[Optional[str], str]:
    """
    Download a file from Google Drive via the service-account SDK.

    Returns:
        (local_file_path, media_type)
        local_file_path is None if the download failed or MIME is unsupported.
    """
    media_type = get_media_type(mime_type)

    if media_type == "none":
        logger.info(f"Unsupported media type '{mime_type}' for {file_name} — skipping download")
        return None, "none"

    try:
        from integrations.google_drive import download_file_from_drive

        logger.info(f"Downloading '{file_name}' ({mime_type}) from Google Drive …")
        local_path, _ext = await asyncio.to_thread(
            download_file_from_drive,
            drive_file_id,
            file_name,
            mime_type,
        )
        # Size guard
        size = os.path.getsize(local_path)
        if media_type == "video" and size > MAX_VIDEO_SIZE_BYTES:
            logger.warning(
                f"Video '{file_name}' is {size / 1024 / 1024:.0f} MB — exceeds 200 MB limit. "
                "Posting as text only."
            )
            await cleanup_file(local_path)
            return None, media_type

        logger.info(f"Downloaded '{file_name}': {size / 1024:.1f} KB → {local_path}")
        return local_path, media_type

    except Exception as exc:
        logger.error(f"Drive download failed for '{file_name}': {exc}")
        return None, media_type


async def cleanup_file(file_path: Optional[str]) -> None:
    """Remove a temporary local file after it has been processed."""
    try:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
            logger.debug(f"Cleaned up temp file: {file_path}")
    except Exception as exc:
        logger.warning(f"Cleanup failed for {file_path}: {exc}")
