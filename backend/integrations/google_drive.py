"""
Real Google Drive integration using a service account.

Provides:
- list_drive_files()        — list all files in the configured folder
- download_file_from_drive()— download (or export) a file to a local temp path
"""

import io
import json
import logging
import os
import tempfile
from typing import Optional

logger = logging.getLogger(__name__)

# MIME type map for Google Workspace formats → export targets
_GDRIVE_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document":
        ("application/pdf", "pdf"),
    "application/vnd.google-apps.spreadsheet":
        ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "application/vnd.google-apps.presentation":
        ("application/pdf", "pdf"),
    "application/vnd.google-apps.drawing":
        ("image/png", "png"),
    "application/vnd.google-apps.script":
        ("application/vnd.google-apps.script+json", "json"),
}

# Supported downloadable MIME types and their file extensions
_DOWNLOAD_EXT_MAP: dict[str, str] = {
    # Documents
    "application/pdf": "pdf",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    # Images
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
    # Audio
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/ogg": "ogg",
    "audio/x-m4a": "m4a",
    # Video
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/x-msvideo": "avi",
    "video/webm": "webm",
    "video/x-ms-wmv": "wmv",
}


def _build_service():
    """Build and return a Google Drive API service client."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from config.settings import get_settings

    settings = get_settings()
    creds_raw = settings.GOOGLE_DRIVE_CREDENTIALS

    if not creds_raw:
        raise ValueError("GOOGLE_DRIVE_CREDENTIALS is not configured")

    # Parse JSON string or dict
    if isinstance(creds_raw, str):
        creds_info = json.loads(creds_raw)
    else:
        creds_info = creds_raw

    credentials = service_account.Credentials.from_service_account_info(
        creds_info,
        scopes=["https://www.googleapis.com/auth/drive.readonly"],
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def list_drive_files(folder_id: Optional[str] = None) -> list[dict]:
    """
    Return a list of files in the configured Google Drive folder.
    Each item contains: id, name, mime_type, size_bytes, modified_time,
    description, is_google_workspace (bool).
    """
    from config.settings import get_settings

    settings = get_settings()
    target_folder = folder_id or settings.GOOGLE_DRIVE_FOLDER_ID

    if not settings.GOOGLE_DRIVE_CREDENTIALS:
        logger.warning("No GOOGLE_DRIVE_CREDENTIALS; returning empty file list.")
        return []

    try:
        service = _build_service()
        query_parts = [f"'{target_folder}' in parents", "trashed = false"]
        query = " and ".join(query_parts)

        results = (
            service.files()
            .list(
                q=query,
                pageSize=50,
                fields=(
                    "files(id, name, mimeType, size, modifiedTime, description, "
                    "fileExtension, thumbnailLink, iconLink)"
                ),
            )
            .execute()
        )

        files = results.get("files", [])
        normalized = []
        for f in files:
            mime = f.get("mimeType", "")
            is_gws = mime.startswith("application/vnd.google-apps.")
            ext = _get_effective_extension(mime, f.get("name", ""))
            file_id_val = f["id"]
            # Build a direct download URL for binary files; Workspace files need export
            if is_gws:
                drive_download_url = ""
            else:
                drive_download_url = (
                    f"https://drive.google.com/uc?export=download&id={file_id_val}"
                )
            normalized.append({
                "id": file_id_val,
                "name": f.get("name", "Untitled"),
                "mime_type": mime,
                "effective_extension": ext,
                "size_bytes": int(f.get("size", 0)) if f.get("size") else 0,
                "modified_time": f.get("modifiedTime", ""),
                "description": f.get("description", ""),
                "thumbnail_link": f.get("thumbnailLink", ""),
                "is_google_workspace": is_gws,
                "drive_download_url": drive_download_url,
            })

        logger.info(f"Listed {len(normalized)} files from Drive folder {target_folder}")
        return normalized

    except Exception as exc:
        logger.error(f"Failed to list Drive files: {exc}")
        raise


def download_file_from_drive(
    file_id: str,
    file_name: str,
    mime_type: str,
    dest_dir: Optional[str] = None,
) -> tuple[str, str]:
    """
    Download (or export) a file from Google Drive to a local temp path.

    Returns (local_file_path, effective_file_type)
    where effective_file_type is the extension (pdf, docx, mp4, jpg, …)
    """
    service = _build_service()

    if dest_dir is None:
        dest_dir = tempfile.gettempdir()

    is_gws = mime_type.startswith("application/vnd.google-apps.")

    if is_gws:
        export_mime, ext = _GDRIVE_EXPORT_MAP.get(mime_type, ("application/pdf", "pdf"))
        logger.info(f"Exporting Google Workspace file '{file_name}' as {ext}")
        request = service.files().export_media(fileId=file_id, mimeType=export_mime)
    else:
        ext = _get_effective_extension(mime_type, file_name)
        logger.info(f"Downloading Drive file '{file_name}' ({ext})")
        request = service.files().get_media(fileId=file_id)

    # Stream download into a buffer then write to disk
    from googleapiclient.http import MediaIoBaseDownload

    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()

    safe_stem = "".join(c if c.isalnum() or c in "_-" else "_" for c in file_name[:40])
    local_path = os.path.join(dest_dir, f"{file_id}_{safe_stem}.{ext}")
    buf.seek(0)
    with open(local_path, "wb") as fh:
        fh.write(buf.read())

    logger.info(f"Saved Drive file to {local_path}")
    return local_path, ext


def _get_effective_extension(mime_type: str, file_name: str) -> str:
    """Return the best file extension for a given MIME type or filename."""
    if mime_type in _GDRIVE_EXPORT_MAP:
        return _GDRIVE_EXPORT_MAP[mime_type][1]
    if mime_type in _DOWNLOAD_EXT_MAP:
        return _DOWNLOAD_EXT_MAP[mime_type]
    # Fall back to original filename extension
    if "." in file_name:
        return file_name.rsplit(".", 1)[-1].lower()
    return "bin"
