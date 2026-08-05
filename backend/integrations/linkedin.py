"""
LinkedIn publishing integration.

Provides two classes:
- LinkedInPublisher: legacy DB-backed publisher (used by Celery workers).
- SimpleLinkedInPublisher: standalone publisher reading creds from settings
  (used by the direct-publish endpoint — no DB session required).
"""
import time
import uuid
import logging
import os
import mimetypes
import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import Platform, TenantIntegration
from observability.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


async def _upload_media_to_linkedin(
    client: httpx.AsyncClient,
    headers: dict,
    author_urn: str,
    media_path: str
) -> tuple[str, str]:
    """
    Registers, uploads, and polls a media asset on LinkedIn.
    Returns: (asset_urn, shareMediaCategory)
    """
    file_name = os.path.basename(media_path)
    ext = file_name.split(".")[-1].lower() if "." in file_name else ""
    file_size_bytes = os.path.getsize(media_path)

    if ext in ["jpg", "jpeg", "png", "gif", "webp"]:
        recipe = "urn:li:digitalmediaRecipe:feedshare-image"
        media_category = "IMAGE"
        content_type = mimetypes.guess_type(media_path)[0] or "image/jpeg"
    elif ext in ["mp4", "mov", "avi", "webm"]:
        recipe = "urn:li:digitalmediaRecipe:feedshare-video"
        media_category = "VIDEO"
        content_type = mimetypes.guess_type(media_path)[0] or "video/mp4"
    else:  # PDF / DOCX / PPTX → document
        recipe = "urn:li:digitalmediaRecipe:feedshare-document"
        media_category = "DOCUMENT"
        content_type = mimetypes.guess_type(media_path)[0] or "application/pdf"

    register_url = "https://api.linkedin.com/v2/assets?action=registerUpload"
    register_payload = {
        "registerUploadRequest": {
            "recipes": [recipe],
            "owner": author_urn,
            "supportedUploadMechanism": ["SYNCHRONOUS_UPLOAD"],
            "serviceRelationships": [
                {
                    "relationshipType": "OWNER",
                    "identifier": "urn:li:userGeneratedContent",
                }
            ],
        }
    }

    logger.info(f"Registering upload on LinkedIn with recipe {recipe} for {author_urn}")
    register_resp = await client.post(register_url, json=register_payload, headers=headers)
    if register_resp.status_code != 200:
        logger.error(f"LinkedIn registerUpload failed with status {register_resp.status_code}. Response: {register_resp.text}")
    register_resp.raise_for_status()
    register_data = register_resp.json()

    value = register_data.get("value", {})
    asset_urn = value.get("asset", "")
    if not asset_urn:
        raise ValueError(f"LinkedIn registerUpload returned no asset URN: {register_data}")

    # ── Locate the upload URL in whichever key LinkedIn returns ──────────────
    # New REST API: value.uploadMechanism["com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"].uploadUrl
    # Legacy API:   value.uploadMechanismSteps[0].uploadUrl
    upload_url: str = ""
    upload_mechanism = value.get("uploadMechanism", {})
    if upload_mechanism:
        for _key, _val in upload_mechanism.items():
            if isinstance(_val, dict) and "uploadUrl" in _val:
                upload_url = _val["uploadUrl"]
                break
    if not upload_url:
        steps = value.get("uploadMechanismSteps") or []
        if steps:
            upload_url = steps[0].get("uploadUrl", "")
    if not upload_url:
        raise ValueError(f"LinkedIn registerUpload returned no upload URL. Response: {register_data}")

    logger.info(f"Uploading '{file_name}' ({file_size_bytes / 1024:.1f} KB) to LinkedIn: {media_path}")
    with open(media_path, "rb") as f:
        binary_data = f.read()

    upload_headers = {
        "Authorization": headers["Authorization"],
        "Content-Type": content_type,
        "Content-Length": str(file_size_bytes),
    }

    upload_resp = await client.put(upload_url, content=binary_data, headers=upload_headers)
    if upload_resp.status_code not in (200, 201):
        raise ValueError(
            f"LinkedIn binary upload failed: {upload_resp.status_code} {upload_resp.text[:200]}"
        )

    # ── Poll until AVAILABLE (up to ~22 s) ──────────────────────────────────
    logger.info(f"Polling status of asset {asset_urn} until AVAILABLE")
    asset_id = asset_urn.split(":")[-1]
    status_url = f"https://api.linkedin.com/v2/assets/{asset_id}"

    for attempt in range(15):
        status_resp = await client.get(status_url, headers=headers)
        if status_resp.status_code == 200:
            status_data = status_resp.json()
            status = status_data.get("status")
            logger.info(f"Asset status: {status} (attempt {attempt + 1})")
            if status == "AVAILABLE":
                break
        await asyncio.sleep(1.5)

    logger.info(f"Asset {asset_urn} ready with category {media_category}")
    return asset_urn, media_category


# ──────────────────────────────────────────────────────────────────────────────
# Exceptions
# ──────────────────────────────────────────────────────────────────────────────

class RateLimitError(Exception):
    """Raised when rate limit is exceeded."""
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__(f"Rate limit exceeded. Retry after {retry_after} seconds.")


class AuthExpiredError(Exception):
    """Raised when authentication token is expired."""
    pass


# ──────────────────────────────────────────────────────────────────────────────
# Data classes
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class PublishResult:
    """Result of a publish operation."""
    success: bool
    platform_post_id: str
    error_message: str
    error_code: str


# ──────────────────────────────────────────────────────────────────────────────
# Circuit breaker
# ──────────────────────────────────────────────────────────────────────────────

class CircuitBreaker:
    """Circuit breaker pattern for API calls."""

    def __init__(self, failure_threshold: int = 5, timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open

    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "open"
            logger.warning("Circuit breaker opened", extra={"failure_count": self.failure_count})

    def record_success(self):
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"

    def can_execute(self) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "half-open"
                logger.info("Circuit breaker moved to half-open")
                return True
            return False
        # half-open
        return True


# ──────────────────────────────────────────────────────────────────────────────
# Standalone publisher (reads from settings / env — no DB needed)
# ──────────────────────────────────────────────────────────────────────────────

class SimpleLinkedInPublisher:
    """
    Lightweight publisher that reads credentials directly from environment
    settings.  Use this for the /publish-direct endpoint.
    """

    BASE_URL = "https://api.linkedin.com/v2"

    def __init__(self):
        self.access_token: str = settings.LINKEDIN_ACCESS_TOKEN or ""
        self.org_id: str = settings.LINKEDIN_ORGANIZATION_ID or ""

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202304",
        }

    async def test_connection(self) -> dict:
        """Test whether the configured token can reach the LinkedIn API."""
        if not self.access_token:
            return {
                "connected": False,
                "message": "No LinkedIn access token configured",
                "action_needed": "Add LINKEDIN_ACCESS_TOKEN to .env",
            }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(f"{self.BASE_URL}/me", headers=self._headers())
                if resp.status_code == 200:
                    data = resp.json()
                    name = (
                        f"{data.get('localizedFirstName', '')} "
                        f"{data.get('localizedLastName', '')}".strip()
                    )
                    return {
                        "connected": True,
                        "message": f"Connected as {name}",
                        "account": name,
                        "member_id": data.get("id"),
                    }
                elif resp.status_code == 401:
                    return {
                        "connected": False,
                        "message": "LinkedIn token expired or invalid",
                        "action_needed": "Refresh your LinkedIn access token",
                    }
                else:
                    return {
                        "connected": False,
                        "message": f"LinkedIn error: {resp.status_code}",
                        "details": resp.text,
                    }
        except httpx.ConnectError:
            return {
                "connected": False,
                "message": "Cannot reach LinkedIn API — check internet connection",
            }
        except Exception as exc:
            return {"connected": False, "message": str(exc)}

    async def _get_member_id(self, client: httpx.AsyncClient) -> str | None:
        """Get LinkedIn member ID from /v2/userinfo (works with basic token scopes)."""
        try:
            resp = await client.get(
                f"{self.BASE_URL}/userinfo",
                headers=self._headers(),
            )
            if resp.status_code == 200:
                return resp.json().get("sub")
        except Exception as exc:
            logger.warning(f"Could not fetch LinkedIn member ID: {exc}")
        return None

    async def publish(self, content: str, media_path: Optional[str] = None) -> dict:
        """
        Publish a post to LinkedIn.

        Returns a plain dict (not a dataclass) with keys:
            success, platform_post_id, post_url, published_at, error
        """
        is_mock = False
        if not self.access_token or "mock" in self.access_token.lower():
            is_mock = True
        if not self.org_id or "mock" in self.org_id.lower():
            is_mock = True

        if is_mock:
            logger.info("Using mock LinkedIn publish since credentials are mock/missing")
            import uuid
            mock_id = f"mock_li_post_{uuid.uuid4().hex[:12]}"
            return {
                "success": True,
                "platform": "linkedin",
                "platform_post_id": mock_id,
                "post_url": f"https://www.linkedin.com/feed/update/{mock_id}",
                "published_at": datetime.utcnow().isoformat(),
            }

        def _build_payload(author: str, asset_urn: str = None, media_category: str = "NONE", file_name: str = "Media") -> dict:
            share_content = {
                "shareCommentary": {"text": content[:3000]},
                "shareMediaCategory": media_category,
            }
            if asset_urn:
                share_content["media"] = [
                    {
                        "status": "READY",
                        "description": {"text": "Post media"},
                        "media": asset_urn,
                        "title": {"text": file_name}
                    }
                ]
            return {
                "author": author,
                "lifecycleState": "PUBLISHED",
                "specificContent": {
                    "com.linkedin.ugc.ShareContent": share_content
                },
                "visibility": {
                    "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
                },
            }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                asset_urn = None
                media_category = "NONE"
                file_name = "Media"
                
                # ── Upload media if provided ──────────────────────────
                if media_path and os.path.exists(media_path):
                    org_author = f"urn:li:organization:{self.org_id}"
                    file_name = os.path.basename(media_path)
                    try:
                        asset_urn, media_category = await _upload_media_to_linkedin(
                            client, self._headers(), org_author, media_path
                        )
                    except Exception as e:
                        logger.warning(f"Failed to upload media as organization, trying member upload: {e}")
                        member_id = await self._get_member_id(client)
                        if member_id:
                            member_author = f"urn:li:person:{member_id}"
                            asset_urn, media_category = await _upload_media_to_linkedin(
                                client, self._headers(), member_author, media_path
                            )
                        else:
                            raise e

                # ── Attempt 1: post as organization ──────────────────────────
                org_author = f"urn:li:organization:{self.org_id}"
                resp = await client.post(
                    f"{self.BASE_URL}/ugcPosts",
                    headers=self._headers(),
                    json=_build_payload(org_author, asset_urn, media_category, file_name),
                )

                # If org post is not permitted, fall back to personal member post
                if resp.status_code == 403:
                    logger.warning(
                        "Org posting returned 403 — falling back to member post"
                    )
                    member_id = await self._get_member_id(client)
                    if member_id:
                        member_author = f"urn:li:person:{member_id}"
                        if media_path and os.path.exists(media_path) and (not asset_urn or not asset_urn.startswith("urn:li:person:")):
                            try:
                                asset_urn, media_category = await _upload_media_to_linkedin(
                                    client, self._headers(), member_author, media_path
                                )
                            except Exception as e:
                                logger.error(f"Failed to re-upload media for member: {e}")
                        resp = await client.post(
                            f"{self.BASE_URL}/ugcPosts",
                            headers=self._headers(),
                            json=_build_payload(member_author, asset_urn, media_category, file_name),
                        )
                    # If member_id fetch also failed, resp still holds the 403

            if resp.status_code == 201:
                post_id = resp.headers.get("x-restli-id", "")
                post_url = (
                    f"https://www.linkedin.com/feed/update/{post_id}" if post_id else ""
                )
                logger.info(f"LinkedIn post created: {post_id}")
                return {
                    "success": True,
                    "platform": "linkedin",
                    "platform_post_id": post_id,
                    "post_url": post_url,
                    "published_at": datetime.utcnow().isoformat(),
                }
            elif resp.status_code == 401:
                return {
                    "success": False,
                    "error": "LinkedIn token expired — refresh the access token",
                    "platform": "linkedin",
                }
            elif resp.status_code == 403:
                return {
                    "success": False,
                    "error": (
                        "Permission denied. The LinkedIn token needs the "
                        "w_member_social scope. Please regenerate the access token "
                        "with w_member_social permission."
                    ),
                    "platform": "linkedin",
                }
            elif resp.status_code == 422:
                return {
                    "success": False,
                    "error": f"Content validation failed: {resp.text}",
                    "platform": "linkedin",
                }
            else:
                return {
                    "success": False,
                    "error": f"LinkedIn API error {resp.status_code}: {resp.text}",
                    "platform": "linkedin",
                }

        except httpx.ConnectError:
            return {
                "success": False,
                "error": "Cannot reach LinkedIn API — check internet connection",
                "platform": "linkedin",
            }
        except Exception as exc:
            logger.error(f"LinkedIn publish error: {exc}")
            return {"success": False, "error": str(exc), "platform": "linkedin"}




# ──────────────────────────────────────────────────────────────────────────────
# DB-backed publisher (used by Celery workers — preserves existing behaviour)
# ──────────────────────────────────────────────────────────────────────────────

class LinkedInPublisher:
    """Publisher for LinkedIn that loads credentials from the DB per tenant."""

    def __init__(self, tenant_id: uuid.UUID, db: AsyncSession):
        self.tenant_id = tenant_id
        self.db = db
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        self.access_token: Optional[str] = None
        self.page_id: Optional[str] = None

    async def _load_credentials(self) -> bool:
        try:
            query = select(TenantIntegration).where(
                TenantIntegration.tenant_id == self.tenant_id,
                TenantIntegration.platform == Platform.linkedin,
                TenantIntegration.is_active == True,
            )
            result = await self.db.execute(query)
            integration = result.scalar_one_or_none()

            if not integration:
                logger.error(
                    "No active LinkedIn integration found",
                    extra={"tenant_id": str(self.tenant_id)},
                )
                return False

            self.access_token = integration.access_token
            self.page_id = integration.page_id
            return True

        except Exception as exc:
            logger.error(
                "Failed to load LinkedIn credentials",
                extra={"tenant_id": str(self.tenant_id), "error": str(exc)},
            )
            return False

    async def publish(
        self,
        post_content: str,
        scheduled_for: Optional[datetime] = None,
        media_path: Optional[str] = None,
    ) -> PublishResult:
        """
        Publish content to LinkedIn using tenant DB credentials.
        Returns a PublishResult dataclass.
        """
        if not self.circuit_breaker.can_execute():
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message="Circuit breaker is open. Too many recent failures.",
                error_code="CIRCUIT_OPEN",
            )

        if not await self._load_credentials():
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message="Failed to load LinkedIn credentials",
                error_code="CREDENTIALS_ERROR",
            )

        start_time = time.time()

        try:
            url = "https://api.linkedin.com/v2/ugcPosts"
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                "X-Restli-Protocol-Version": "2.0.0",
            }
            
            author_urn = f"urn:li:organization:{self.page_id}"
            asset_urn = None
            media_category = "NONE"
            file_name = "Media"
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                if media_path and os.path.exists(media_path):
                    file_name = os.path.basename(media_path)
                    try:
                        asset_urn, media_category = await _upload_media_to_linkedin(
                            client, headers, author_urn, media_path
                        )
                    except Exception as e:
                        logger.error(f"Failed to upload media to LinkedIn for organization: {e}")
                        # Fallback: try member upload
                        try:
                            resp = await client.get("https://api.linkedin.com/v2/userinfo", headers=headers)
                            if resp.status_code == 200:
                                member_id = resp.json().get("sub")
                                if member_id:
                                    author_urn = f"urn:li:person:{member_id}"
                                    asset_urn, media_category = await _upload_media_to_linkedin(
                                        client, headers, author_urn, media_path
                                    )
                                else:
                                    raise e
                            else:
                                raise e
                        except Exception as e2:
                            logger.error(f"Fallback member upload also failed: {e2}")
                            return PublishResult(
                                success=False,
                                platform_post_id="",
                                error_message=f"Failed to upload media: {str(e2)}",
                                error_code="MEDIA_UPLOAD_FAILED",
                            )

                share_content = {
                    "shareCommentary": {"text": post_content[:3000]},
                    "shareMediaCategory": media_category,
                }
                if asset_urn:
                    share_content["media"] = [
                        {
                            "status": "READY",
                            "description": {"text": "Post media"},
                            "media": asset_urn,
                            "title": {"text": file_name}
                        }
                    ]
                
                body = {
                    "author": author_urn,
                    "lifecycleState": "PUBLISHED",
                    "specificContent": {
                        "com.linkedin.ugc.ShareContent": share_content
                    },
                    "visibility": {
                        "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"
                    },
                }

                response = await client.post(url, json=body, headers=headers)

                # If org post is not permitted (403), fall back to member post
                if response.status_code == 403 and author_urn.startswith("urn:li:organization:"):
                    try:
                        resp = await client.get("https://api.linkedin.com/v2/userinfo", headers=headers)
                        if resp.status_code == 200:
                            member_id = resp.json().get("sub")
                            if member_id:
                                member_author = f"urn:li:person:{member_id}"
                                if media_path and os.path.exists(media_path) and (not asset_urn or not asset_urn.startswith("urn:li:person:")):
                                    asset_urn, media_category = await _upload_media_to_linkedin(
                                        client, headers, member_author, media_path
                                    )
                                    share_content["media"] = [
                                        {
                                            "status": "READY",
                                            "description": {"text": "Post media"},
                                            "media": asset_urn,
                                            "title": {"text": file_name}
                                        }
                                    ]
                                body["author"] = member_author
                                body["specificContent"]["com.linkedin.ugc.ShareContent"] = share_content
                                response = await client.post(url, json=body, headers=headers)
                    except Exception as e3:
                        logger.error(f"Fallback member publish failed: {e3}")

            duration = time.time() - start_time

            if response.status_code == 429:
                retry_after = int(response.headers.get("X-RateLimit-Reset", 60))
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
                    error_code="RATE_LIMIT",
                )

            if response.status_code == 401:
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message="Authentication token expired",
                    error_code="AUTH_EXPIRED",
                )

            if response.status_code >= 400:
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"LinkedIn API error: {response.text}",
                    error_code=str(response.status_code),
                )

            response_data = response.json()
            platform_post_id = response_data.get("id", "")
            self.circuit_breaker.record_success()

            logger.info(
                "LinkedIn publish successful",
                extra={
                    "tenant_id": str(self.tenant_id),
                    "platform_post_id": platform_post_id,
                    "duration": duration,
                },
            )
            return PublishResult(
                success=True,
                platform_post_id=platform_post_id,
                error_message="",
                error_code="",
            )


        except httpx.HTTPError as exc:
            self.circuit_breaker.record_failure()
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message=f"HTTP error: {exc}",
                error_code="HTTP_ERROR",
            )
        except Exception as exc:
            self.circuit_breaker.record_failure()
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message=f"Unexpected error: {exc}",
                error_code="UNEXPECTED_ERROR",
            )


# ──────────────────────────────────────────────────────────────────────────────
# Module-level singleton (settings-based, usable anywhere without a DB session)
# ──────────────────────────────────────────────────────────────────────────────
linkedin_publisher = SimpleLinkedInPublisher()
