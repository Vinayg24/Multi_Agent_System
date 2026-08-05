"""
LinkedIn media uploader service.

This module re-exports the upload helper from the main linkedin integration so
that other modules can import from a consistent location:

    from services.linkedin_media import LinkedInMediaUploader, linkedin_media_uploader

The actual upload logic lives in integrations/linkedin.py to avoid circular
imports and to keep the auth/org-fallback logic centralised.
"""
import logging

logger = logging.getLogger(__name__)

# ─── Size limits (same as drive_downloader.py) ────────────────────────────────
MAX_VIDEO_SIZE_MB = 200
MAX_IMAGE_SIZE_MB = 100
MAX_DOC_SIZE_MB   = 100


class LinkedInMediaUploader:
    """
    Thin facade over the upload helper in integrations/linkedin.py.

    Methods mirror the interface expected by posts.py and any other callers.
    """

    async def upload_image(self, image_path: str) -> dict:
        from integrations.linkedin import _upload_media_to_linkedin
        import httpx, os
        from config.settings import get_settings

        settings = get_settings()
        token = settings.LINKEDIN_ACCESS_TOKEN
        org_id = settings.LINKEDIN_ORGANIZATION_ID

        if not token or not org_id:
            return {"success": False, "error": "No LinkedIn credentials configured"}

        author_urn = f"urn:li:organization:{org_id}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202304",
        }

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                asset_urn, _category = await _upload_media_to_linkedin(
                    client, headers, author_urn, image_path
                )
            return {"success": True, "asset_urn": asset_urn}
        except Exception as exc:
            logger.error(f"Image upload error: {exc}")
            return {"success": False, "error": str(exc)}

    async def upload_video(self, video_path: str) -> dict:
        import os
        size_mb = os.path.getsize(video_path) / 1024 / 1024
        if size_mb > MAX_VIDEO_SIZE_MB:
            return {
                "success": False,
                "error": f"Video is {size_mb:.0f} MB — LinkedIn max is {MAX_VIDEO_SIZE_MB} MB. Posting text only.",
                "fallback_to_text": True,
            }

        from integrations.linkedin import _upload_media_to_linkedin
        import httpx
        from config.settings import get_settings

        settings = get_settings()
        token = settings.LINKEDIN_ACCESS_TOKEN
        org_id = settings.LINKEDIN_ORGANIZATION_ID

        if not token or not org_id:
            return {"success": False, "error": "No LinkedIn credentials configured"}

        author_urn = f"urn:li:organization:{org_id}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202304",
        }

        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                asset_urn, _category = await _upload_media_to_linkedin(
                    client, headers, author_urn, video_path
                )
            return {"success": True, "asset_urn": asset_urn}
        except Exception as exc:
            logger.error(f"Video upload error: {exc}")
            return {"success": False, "error": str(exc)}

    async def upload_document(self, doc_path: str, doc_title: str = "Healthcare Document") -> dict:
        from integrations.linkedin import _upload_media_to_linkedin
        import httpx
        from config.settings import get_settings

        settings = get_settings()
        token = settings.LINKEDIN_ACCESS_TOKEN
        org_id = settings.LINKEDIN_ORGANIZATION_ID

        if not token or not org_id:
            return {"success": False, "error": "No LinkedIn credentials configured"}

        author_urn = f"urn:li:organization:{org_id}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202304",
        }

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                asset_urn, _category = await _upload_media_to_linkedin(
                    client, headers, author_urn, doc_path
                )
            return {"success": True, "asset_urn": asset_urn, "title": doc_title}
        except Exception as exc:
            logger.warning(f"Document upload failed: {exc} — will post as text only")
            return {"success": False, "error": str(exc), "fallback_to_text": True}


# Module-level singleton
linkedin_media_uploader = LinkedInMediaUploader()
