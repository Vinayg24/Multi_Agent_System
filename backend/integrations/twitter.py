import uuid
import time
import os
import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import httpx
import tweepy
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


class SimpleTwitterPublisher:
    """
    Lightweight publisher that reads credentials directly from environment
    settings. Use this for the /publish-direct endpoint.

    Credentials are re-read on every call (not cached in __init__) so that
    credentials added to .env after server start are picked up without restart.
    """

    def __init__(self):
        pass  # credentials read fresh on each call via _creds()

    def _creds(self) -> tuple[str, str, str, str]:
        """Return fresh credentials from settings on every call."""
        s = get_settings()
        return (
            s.TWITTER_API_KEY or "",
            s.TWITTER_API_SECRET or "",
            s.TWITTER_ACCESS_TOKEN or "",
            s.TWITTER_ACCESS_TOKEN_SECRET or "",
        )

    async def test_connection(self) -> dict:
        """Test whether the configured credentials can reach the Twitter API."""
        api_key, api_secret, access_token, access_token_secret = self._creds()

        if not api_key or not api_secret or not access_token or not access_token_secret:
            return {
                "connected": False,
                "message": "Twitter credentials not fully configured in env",
                "action_needed": (
                    "Add TWITTER_API_KEY, TWITTER_API_SECRET, "
                    "TWITTER_ACCESS_TOKEN, and TWITTER_ACCESS_TOKEN_SECRET to .env"
                ),
            }

        try:
            client = tweepy.Client(
                consumer_key=api_key,
                consumer_secret=api_secret,
                access_token=access_token,
                access_token_secret=access_token_secret,
            )
            # tweepy is sync — run in thread pool
            response = await asyncio.to_thread(client.get_me)
            if response and response.data:
                name = response.data.name
                username = response.data.username
                return {
                    "connected": True,
                    "message": f"Connected as {name} (@{username})",
                    "account": f"{name} (@{username})",
                    "username": username,
                }
            else:
                return {
                    "connected": False,
                    "message": "Twitter get_me returned empty response",
                }
        except Exception as exc:
            return {
                "connected": False,
                "message": f"Twitter authentication failed: {str(exc)}",
            }

    async def publish(self, content: str, media_path: Optional[str] = None) -> dict:
        """
        Publish a tweet to Twitter (X).
        Supports text and media.
        """
        api_key, api_secret, access_token, access_token_secret = self._creds()

        is_mock = not api_key or "mock" in api_key.lower()

        if is_mock:
            mock_id = f"mock_tw_post_{uuid.uuid4().hex[:12]}"
            return {
                "success": True,
                "platform": "twitter",
                "platform_post_id": mock_id,
                "post_url": f"https://twitter.com/user/status/{mock_id}",
                "published_at": datetime.utcnow().isoformat(),
            }

        try:
            client = tweepy.Client(
                consumer_key=api_key,
                consumer_secret=api_secret,
                access_token=access_token,
                access_token_secret=access_token_secret,
            )

            media_ids = []
            if media_path and os.path.exists(media_path):
                # Media upload needs OAuth1UserHandler + tweepy.API (v1.1)
                auth = tweepy.OAuth1UserHandler(
                    api_key, api_secret, access_token, access_token_secret
                )
                api_v1 = tweepy.API(auth)
                media = await asyncio.to_thread(api_v1.media_upload, filename=media_path)
                if media and hasattr(media, "media_id_string"):
                    media_ids.append(media.media_id_string)

            # Truncate to Twitter's 280-char limit
            tweet_text = content[:280]

            if media_ids:
                response = await asyncio.to_thread(
                    client.create_tweet, text=tweet_text, media_ids=media_ids
                )
            else:
                response = await asyncio.to_thread(
                    client.create_tweet, text=tweet_text
                )

            if response and response.data:
                tweet_id = response.data.get("id")
                return {
                    "success": True,
                    "platform": "twitter",
                    "platform_post_id": str(tweet_id),
                    "post_url": f"https://twitter.com/i/web/status/{tweet_id}",
                    "published_at": datetime.utcnow().isoformat(),
                }
            else:
                return {
                    "success": False,
                    "error": "Twitter API did not return a tweet ID",
                    "platform": "twitter",
                }
        except Exception as exc:
            logger.error(f"Twitter publish error: {exc}")
            return {
                "success": False,
                "error": f"Twitter API error: {str(exc)}",
                "platform": "twitter",
            }


class TwitterPublisher:
    """Publisher for Twitter (X) social media platform."""
    
    def __init__(self, tenant_id: uuid.UUID, db: AsyncSession):
        self.tenant_id = tenant_id
        self.db = db
        self.circuit_breaker = CircuitBreaker(failure_threshold=5, timeout=60)
        self.access_token: Optional[str] = None
        self.account_id: Optional[str] = None
        self.bearer_token: Optional[str] = None
    
    async def _load_credentials(self) -> bool:
        """Load Twitter credentials from database."""
        try:
            query = select(TenantIntegration).where(
                TenantIntegration.tenant_id == self.tenant_id,
                TenantIntegration.platform == Platform.twitter,
                TenantIntegration.is_active == True,
            )
            result = await self.db.execute(query)
            integration = result.scalar_one_or_none()
            
            if not integration:
                logger.error(
                    "No active Twitter integration found",
                    extra={"tenant_id": str(self.tenant_id)},
                )
                return False
            
            self.access_token = integration.access_token
            self.account_id = integration.account_id
            self.bearer_token = integration.page_id
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to load Twitter credentials",
                extra={"tenant_id": str(self.tenant_id), "error": str(e)},
            )
            return False
    
    async def publish(
        self,
        post_content: str,
        scheduled_for: Optional[datetime] = None,
        media_path: Optional[str] = None,
    ) -> PublishResult:
        """
        Publish content to Twitter (X).
        Supports text and media.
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
                error_message="Failed to load Twitter credentials",
                error_code="CREDENTIALS_ERROR",
            )
        
        start_time = time.time()
        
        api_key = self.account_id or settings.TWITTER_API_KEY
        api_secret = settings.TWITTER_API_SECRET
        access_token = self.access_token or settings.TWITTER_ACCESS_TOKEN
        access_token_secret = settings.TWITTER_ACCESS_TOKEN_SECRET

        is_mock = not api_key or "mock" in api_key.lower()

        if is_mock:
            mock_id = f"mock_tw_post_{uuid.uuid4().hex[:12]}"
            return PublishResult(
                success=True,
                platform_post_id=mock_id,
                error_message="",
                error_code="",
            )

        try:
            client = tweepy.Client(
                consumer_key=api_key,
                consumer_secret=api_secret,
                access_token=access_token,
                access_token_secret=access_token_secret,
            )

            media_ids = []
            if media_path and os.path.exists(media_path):
                # Media upload needs OAuth1UserHandler + tweepy.API (v1.1)
                auth = tweepy.OAuth1UserHandler(
                    api_key, api_secret, access_token, access_token_secret
                )
                api_v1 = tweepy.API(auth)
                media = await asyncio.to_thread(api_v1.media_upload, filename=media_path)
                if media and hasattr(media, "media_id_string"):
                    media_ids.append(media.media_id_string)

            # Truncate to Twitter's 280-char limit
            tweet_text = post_content[:280]

            if media_ids:
                response = await asyncio.to_thread(
                    client.create_tweet, text=tweet_text, media_ids=media_ids
                )
            else:
                response = await asyncio.to_thread(
                    client.create_tweet, text=tweet_text
                )

            duration = time.time() - start_time

            if response and response.data:
                tweet_id = response.data.get("id")
                self.circuit_breaker.record_success()
                logger.info(
                    "Twitter publish successful",
                    extra={
                        "tenant_id": str(self.tenant_id),
                        "platform_post_id": str(tweet_id),
                        "duration": duration,
                    },
                )
                return PublishResult(
                    success=True,
                    platform_post_id=str(tweet_id),
                    error_message="",
                    error_code="",
                )
            else:
                self.circuit_breaker.record_failure()
                return PublishResult(
                    success=False,
                    platform_post_id="",
                    error_message="Twitter API did not return a tweet ID",
                    error_code="NO_ID",
                )
        except Exception as exc:
            duration = time.time() - start_time
            self.circuit_breaker.record_failure()
            logger.error(f"Twitter publish error: {exc}")
            return PublishResult(
                success=False,
                platform_post_id="",
                error_message=f"Twitter API error: {str(exc)}",
                error_code="TWITTER_API_ERROR",
            )


twitter_publisher = SimpleTwitterPublisher()

