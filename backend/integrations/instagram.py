import uuid
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Platform, TenantIntegration
from observability.logging import get_logger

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


class InstagramPublisher:
    """Publisher for Instagram social media platform."""
    
    def __init__(self, tenant_id: uuid.UUID, db: AsyncSession):
        self.tenant_id = tenant_id
        self.db = db
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        self.access_token: Optional[str] = None
        self.ig_user_id: Optional[str] = None
    
    async def _load_credentials(self) -> bool:
        """Load Instagram credentials from database."""
        try:
            query = select(TenantIntegration).where(
                TenantIntegration.tenant_id == self.tenant_id,
                TenantIntegration.platform == Platform.instagram,
                TenantIntegration.is_active == True,
            )
            result = await self.db.execute(query)
            integration = result.scalar_one_or_none()
            
            if not integration:
                logger.error(
                    "No active Instagram integration found",
                    extra={"tenant_id": str(self.tenant_id)},
                )
                return False
            
            self.access_token = integration.access_token
            self.ig_user_id = integration.account_id  # Instagram user ID
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to load Instagram credentials",
                extra={"tenant_id": str(self.tenant_id), "error": str(e)},
            )
            return False
    
    async def publish(
        self,
        post_content: str,
        image_url: Optional[str] = None,
        scheduled_for: Optional[datetime] = None,
    ) -> PublishResult:
        """
        Publish content to Instagram.
        
        Instagram requires a two-step process:
        1. POST /{ig-user-id}/media - Create media container
        2. POST /{ig-user-id}/media_publish - Publish the media
        
        Args:
            post_content: The caption/content to publish
            image_url: Optional image URL (Instagram requires media)
            scheduled_for: Optional scheduled datetime (not used for immediate publish)
        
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
                error_message="Failed to load Instagram credentials",
                error_code="CREDENTIALS_ERROR",
            )
        
        if not image_url:
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message="Instagram requires an image URL to publish",
                error_code="MISSING_MEDIA",
            )
        
        start_time = time.time()
        
        try:
            # Step 1: Create media container
            media_url = f"https://graph.facebook.com/v18.0/{self.ig_user_id}/media"
            
            headers = {
                "Authorization": f"Bearer {self.access_token}",
            }
            
            media_params = {
                "image_url": image_url,
                "caption": post_content,
            }
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                media_response = await client.post(media_url, params=media_params, headers=headers)
                
            # Handle rate limiting
            if media_response.status_code == 429:
                retry_after = int(media_response.headers.get("Retry-After", 60))
                self.circuit_breaker.record_failure()
                logger.warning(
                    "Instagram rate limit exceeded",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "retry_after": retry_after,
                        "duration": time.time() - start_time,
                    },
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
                    error_code="RATE_LIMIT",
                )
            
            # Handle auth expiration
            if media_response.status_code == 401:
                self.circuit_breaker.record_failure()
                logger.error(
                    "Instagram authentication expired",
                    extra={"tenant_id": str(self.tenant_id), "duration": time.time() - start_time},
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message="Authentication token expired",
                    error_code="AUTH_EXPIRED",
                )
            
            if media_response.status_code >= 400:
                self.circuit_breaker.record_failure()
                error_text = media_response.text
                logger.error(
                    "Instagram media creation error",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "status_code": media_response.status_code,
                        "error": error_text,
                        "duration": time.time() - start_time,
                    },
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Instagram media creation error: {error_text}",
                    error_code=str(media_response.status_code),
                )
            
            media_data = media_response.json()
            media_container_id = media_data.get("id", "")
            
            # Step 2: Publish the media
            publish_url = f"https://graph.facebook.com/v18.0/{self.ig_user_id}/media_publish"
            
            publish_params = {
                "creation_id": media_container_id,
            }
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                publish_response = await client.post(publish_url, params=publish_params, headers=headers)
                
            duration = time.time() - start_time
            
            if publish_response.status_code == 429:
                retry_after = int(publish_response.headers.get("Retry-After", 60))
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
                    error_code="RATE_LIMIT",
                )
            
            if publish_response.status_code == 401:
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message="Authentication token expired",
                    error_code="AUTH_EXPIRED",
                )
            
            if publish_response.status_code >= 400:
                self.circuit_breaker.record_failure()
                error_text = publish_response.text
                logger.error(
                    "Instagram publish error",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "status_code": publish_response.status_code,
                        "error": error_text,
                        "duration": duration,
                    },
                )
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message=f"Instagram publish error: {error_text}",
                    error_code=str(publish_response.status_code),
                )
            
            publish_data = publish_response.json()
            platform_post_id = publish_data.get("id", "")
            
            self.circuit_breaker.record_success()
            
            logger.info(
                "Instagram publish successful",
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
                "Instagram HTTP error",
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
                "Instagram publish unexpected error",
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
