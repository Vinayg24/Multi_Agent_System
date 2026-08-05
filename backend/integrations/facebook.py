import uuid
import time
import os
import mimetypes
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


@dataclass
class PublishResult:
    """Result of a publish operation."""
    success: bool
    platform_post_id: str
    error_message: str
    error_code: str


class CircuitBreaker:
    """Circuit breaker pattern for API calls."""
    
    def __init__(self, failure_threshold: int = 5, timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
    
    def record_failure(self):
        """Record a failure and update circuit state."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = "open"
            logger.warning(
                "Circuit breaker opened",
                extra={"failure_count": self.failure_count},
            )
    
    def record_success(self):
        """Record a success and reset circuit state."""
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"
    
    def can_execute(self) -> bool:
        """Check if the circuit allows execution."""
        if self.state == "closed":
            return True
        
        if self.state == "open":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "half-open"
                logger.info("Circuit breaker moved to half-open")
                return True
            return False
        
        if self.state == "half-open":
            return True
        
        return False


class SimpleFacebookPublisher:
    """
    Lightweight publisher that reads credentials directly from environment
    settings. Use this for the /publish-direct endpoint.

    Credentials are re-read on every call (not cached in __init__) so that
    credentials added to .env after server start are picked up without restart.
    """

    def __init__(self):
        pass  # credentials read fresh on each call via _creds()

    def _creds(self) -> tuple[str, str]:
        """Return fresh credentials from settings on every call."""
        s = get_settings()
        return (
            s.FACEBOOK_PAGE_ID or "",
            s.FACEBOOK_PAGE_ACCESS_TOKEN or s.FACEBOOK_ACCESS_TOKEN or "",
        )

    def _headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    async def test_connection(self) -> dict:
        """Test whether the configured token can reach the Facebook API."""
        page_id, access_token = self._creds()

        if not access_token or not page_id:
            return {
                "connected": False,
                "message": "Facebook credentials not fully configured in env",
                "action_needed": "Add FACEBOOK_PAGE_ID and FACEBOOK_PAGE_ACCESS_TOKEN to .env",
            }

        try:
            url = f"https://graph.facebook.com/v18.0/{page_id}"
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url, headers=self._headers(access_token))
                if resp.status_code == 200:
                    data = resp.json()
                    name = data.get("name", "Facebook Page")
                    return {
                        "connected": True,
                        "message": f"Connected to Page: {name}",
                        "account": name,
                        "page_id": page_id,
                    }
                else:
                    return {
                        "connected": False,
                        "message": f"Facebook Graph API error: {resp.status_code}",
                        "details": resp.text[:200],
                    }
        except Exception as exc:
            return {
                "connected": False,
                "message": f"Facebook unreachable: {str(exc)}",
            }

    async def publish(self, content: str, media_path: Optional[str] = None) -> dict:
        """
        Publish a post to Facebook.
        Supports text, photo, and video publishing.
        """
        page_id, access_token = self._creds()

        is_mock = not access_token or "mock" in access_token.lower()

        if is_mock:
            mock_id = f"mock_fb_post_{uuid.uuid4().hex[:12]}"
            return {
                "success": True,
                "platform": "facebook",
                "platform_post_id": mock_id,
                "post_url": f"https://facebook.com/{mock_id}",
                "published_at": datetime.utcnow().isoformat(),
            }

        try:
            if media_path and os.path.exists(media_path):
                file_name = os.path.basename(media_path)
                ext = file_name.split(".")[-1].lower() if "." in file_name else ""

                if ext in ["jpg", "jpeg", "png", "gif", "webp"]:
                    url = f"https://graph.facebook.com/v18.0/{page_id}/photos"
                    params = {"caption": content}
                elif ext in ["mp4", "mov", "avi", "webm"]:
                    url = f"https://graph.facebook.com/v18.0/{page_id}/videos"
                    params = {"description": content}
                else:
                    url = f"https://graph.facebook.com/v18.0/{page_id}/feed"
                    params = {"message": f"{content}\n\n[Attachment: {file_name}]"}
                    media_path = None

                if media_path:
                    mime_type = mimetypes.guess_type(media_path)[0] or "application/octet-stream"
                    with open(media_path, "rb") as f:
                        files = {"source": (file_name, f, mime_type)}
                        async with httpx.AsyncClient(timeout=60.0) as client:
                            resp = await client.post(
                                url, params=params, files=files,
                                headers=self._headers(access_token)
                            )
                else:
                    async with httpx.AsyncClient(timeout=30.0) as client:
                        resp = await client.post(
                            url, json=params,
                            headers=self._headers(access_token)
                        )
            else:
                url = f"https://graph.facebook.com/v18.0/{page_id}/feed"
                params = {"message": content}
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        url, json=params,
                        headers=self._headers(access_token)
                    )

            if resp.status_code in (200, 201):
                data = resp.json()
                post_id = data.get("post_id") or data.get("id") or ""
                return {
                    "success": True,
                    "platform": "facebook",
                    "platform_post_id": post_id,
                    "post_url": f"https://facebook.com/{post_id}" if post_id else "",
                    "published_at": datetime.utcnow().isoformat(),
                }
            else:
                return {
                    "success": False,
                    "error": f"Facebook Graph API returned error {resp.status_code}: {resp.text[:200]}",
                    "platform": "facebook",
                }
        except Exception as exc:
            logger.error(f"Facebook publish error: {exc}")
            return {
                "success": False,
                "error": f"Facebook publish error: {str(exc)}",
                "platform": "facebook",
            }


class FacebookPublisher:
    """Publisher for Facebook social media platform."""
    
    def __init__(self, tenant_id: uuid.UUID, db: AsyncSession):
        self.tenant_id = tenant_id
        self.db = db
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        self.access_token: Optional[str] = None
        self.page_id: Optional[str] = None
    
    async def _load_credentials(self) -> bool:
        """Load Facebook credentials from database."""
        try:
            query = select(TenantIntegration).where(
                TenantIntegration.tenant_id == self.tenant_id,
                TenantIntegration.platform == Platform.facebook,
                TenantIntegration.is_active == True,
            )
            result = await self.db.execute(query)
            integration = result.scalar_one_or_none()
            
            if not integration:
                logger.error(
                    "No active Facebook integration found",
                    extra={"tenant_id": str(self.tenant_id)},
                )
                return False
            
            self.access_token = integration.access_token
            self.page_id = integration.page_id
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to load Facebook credentials",
                extra={"tenant_id": str(self.tenant_id), "error": str(e)},
            )
            return False
    
    async def publish(
        self,
        post_content: str,
        scheduled_for: Optional[datetime] = None,
        link_url: Optional[str] = None,
    ) -> PublishResult:
        """
        Publish content to Facebook.
        
        Uses Facebook Graph API: POST /{page-id}/feed
        
        Args:
            post_content: The content to publish
            scheduled_for: Optional scheduled datetime (not used for immediate publish)
            link_url: Optional link URL to include in the post
        
        Returns:
            PublishResult with success status and details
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
                error_message="Failed to load Facebook credentials",
                error_code="CREDENTIALS_ERROR",
            )
        
        start_time = time.time()
        
        try:
            # Facebook Graph API: POST /{page-id}/feed
            url = f"https://graph.facebook.com/v18.0/{self.page_id}/feed"
            
            headers = {
                "Authorization": f"Bearer {self.access_token}",
            }
            
            params = {
                "message": post_content,
            }
            
            if link_url:
                params["link"] = link_url
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, params=params, headers=headers)
                
            duration = time.time() - start_time
            
            # Handle rate limiting
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 60))
                self.circuit_breaker.record_failure()
                logger.warning(
                    "Facebook rate limit exceeded",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "retry_after": retry_after,
                        "duration": duration,
                    },
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
                    error_code="RATE_LIMIT",
                )
            
            # Handle auth expiration
            if response.status_code == 401:
                self.circuit_breaker.record_failure()
                logger.error(
                    "Facebook authentication expired",
                    extra={"tenant_id": str(self.tenant_id), "duration": duration},
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message="Authentication token expired",
                    error_code="AUTH_EXPIRED",
                )
            
            # Handle other errors
            if response.status_code >= 400:
                self.circuit_breaker.record_failure()
                error_text = response.text
                logger.error(
                    "Facebook API error",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "status_code": response.status_code,
                        "error": error_text,
                        "duration": duration,
                    },
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Facebook API error: {error_text}",
                    error_code=str(response.status_code),
                )
            
            # Success
            response_data = response.json()
            platform_post_id = response_data.get("id", "")
            
            self.circuit_breaker.record_success()
            
            logger.info(
                "Facebook publish successful",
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
            
        except httpx.HTTPError as e:
            duration = time.time() - start_time
            self.circuit_breaker.record_failure()
            logger.error(
                "Facebook HTTP error",
                extra={
                    "tenant_id": str(self.tenant_id),
                    "error": str(e),
                    "duration": duration,
                },
            )
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message=f"HTTP error: {str(e)}",
                error_code="HTTP_ERROR",
            )
            
        except Exception as e:
            duration = time.time() - start_time
            self.circuit_breaker.record_failure()
            logger.error(
                "Facebook publish unexpected error",
                extra={
                    "tenant_id": str(self.tenant_id),
                    "error": str(e),
                    "duration": duration,
                },
            )
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message=f"Unexpected error: {str(e)}",
                error_code="UNEXPECTED_ERROR",
            )


facebook_publisher = SimpleFacebookPublisher()
