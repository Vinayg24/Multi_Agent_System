"""
Rate limiting middleware using Redis sliding window algorithm.
"""
import time
import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, Request, Response
from redis.asyncio import Redis

from config.settings import get_settings
from observability.logging import get_logger

logger = get_logger(__name__)

settings = get_settings()


class PlatformRateLimitError(Exception):
    """Raised when platform rate limit is exceeded."""
    pass


class RateLimitMiddleware:
    """
    Rate limiting middleware using Redis sliding window algorithm.
    
    Per user: 100 requests per minute
    Key: tenant:{tenant_id}:ratelimit:{user_id}
    Algorithm: sliding window in Redis
    On limit exceeded: return 429 with Retry-After header
    Exempt: /health, /api/v1/auth/login
    """
    
    def __init__(self):
        """Initialize the rate limit middleware."""
        self.redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
        self.requests_per_minute = 100
        self.exempt_paths = {"/health", "/api/v1/auth/login"}
    
    async def __call__(self, request: Request, call_next):
        """
        Process request and apply rate limiting.
        
        Args:
            request: FastAPI request
            call_next: Next middleware/route handler
        
        Returns:
            Response or HTTPException if rate limited
        """
        # Check if path is exempt
        if request.url.path in self.exempt_paths:
            return await call_next(request)
        
        # Extract tenant_id and user_id from JWT (from request.state)
        tenant_id = getattr(request.state, "tenant_id", None)
        user_id = getattr(request.state, "user_id", None)
        
        if not tenant_id or not user_id:
            # If no auth info, skip rate limiting (will be handled by auth middleware)
            return await call_next(request)
        
        # Check rate limit
        rate_limit_key = f"tenant:{tenant_id}:ratelimit:{user_id}"
        is_allowed, retry_after = await self._check_rate_limit(rate_limit_key)
        
        if not is_allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )
        
        response = await call_next(request)
        return response
    
    async def _check_rate_limit(self, key: str) -> tuple[bool, int]:
        """
        Check rate limit using sliding window algorithm.
        
        Args:
            key: Redis key for rate limiting
        
        Returns:
            (is_allowed, retry_after_seconds)
        """
        current_time = time.time()
        window_start = current_time - 60  # 60 second window
        
        # Remove timestamps outside the window
        await self.redis_client.zremrangebyscore(key, 0, window_start)
        
        # Count requests in window
        request_count = await self.redis_client.zcard(key)
        
        if request_count >= self.requests_per_minute:
            # Rate limit exceeded
            # Calculate retry after (oldest timestamp + 60 - current time)
            oldest_result = await self.redis_client.zrange(key, 0, 0, withscores=True)
            if oldest_result:
                oldest_timestamp = oldest_result[0][1]
                retry_after = int(oldest_timestamp + 60 - current_time)
                return False, max(1, retry_after)
            return False, 60
        
        # Add current request timestamp
        await self.redis_client.zadd(key, {str(uuid.uuid4()): current_time})
        await self.redis_client.expire(key, 60)  # Auto-expire after 60s
        
        return True, 0


# Platform rate limits
PLATFORM_RATE_LIMITS = {
    "linkedin": 150,  # per day
    "instagram": 50,  # per day (safe default)
    "facebook": 200,  # per day
    "twitter": 300,  # per day
}


async def track_platform_call(platform: str, tenant_id: str):
    """
    Track platform API call and check against daily limits.
    
    Args:
        platform: Platform name (linkedin, instagram, facebook, twitter)
        tenant_id: Tenant ID
    
    Raises:
        PlatformRateLimitError: If limit exceeded
    """
    redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
    
    # Get daily limit for platform
    daily_limit = PLATFORM_RATE_LIMITS.get(platform.lower(), 100)
    
    # Get today's date as key suffix
    today = datetime.utcnow().strftime("%Y-%m-%d")
    key = f"tenant:{tenant_id}:platform:{platform}:{today}"
    
    # Increment counter
    current_count = await redis_client.incr(key)
    
    # Set expiry at end of day
    end_of_day = (datetime.utcnow().replace(hour=23, minute=59, second=59) - datetime.utcnow()).seconds
    await redis_client.expire(key, end_of_day)
    
    # Check if limit exceeded
    if current_count > daily_limit:
        logger.warning(
            "Platform rate limit exceeded",
            extra={
                "tenant_id": tenant_id,
                "platform": platform,
                "current_count": current_count,
                "daily_limit": daily_limit,
            },
        )
        raise PlatformRateLimitError(
            f"Platform {platform} daily limit of {daily_limit} exceeded. "
            f"Current count: {current_count}"
        )
    
    logger.info(
        "Platform call tracked",
        extra={
            "tenant_id": tenant_id,
            "platform": platform,
            "current_count": current_count,
            "daily_limit": daily_limit,
        },
    )


async def get_platform_call_count(platform: str, tenant_id: str) -> int:
    """
    Get current daily call count for a platform.
    
    Args:
        platform: Platform name
        tenant_id: Tenant ID
    
    Returns:
        Current call count for today
    """
    redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
    
    today = datetime.utcnow().strftime("%Y-%m-%d")
    key = f"tenant:{tenant_id}:platform:{platform}:{today}"
    
    count = await redis_client.get(key)
    return int(count) if count else 0
