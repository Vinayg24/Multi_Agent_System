import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import Platform, Post, PostEngagement, PostState, Tenant, TenantIntegration
from observability.logging import get_logger

logger = get_logger(__name__)


@dataclass
class EngagementData:
    """Engagement data from social media platforms."""
    likes: int
    comments: int
    shares: int
    reach: int
    impressions: int


class EngagementPoller:
    """Poller for social media engagement metrics."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()
    
    async def poll_all(self):
        """
        Poll engagement for all published posts.
        
        Runs every 6 hours via Celery Beat.
        Queries all posts with status="published" and published_at >= 30 days ago
        for all active tenants.
        """
        try:
            # Calculate date threshold (30 days ago)
            threshold_date = datetime.utcnow() - timedelta(days=30)
            
            # Query all published posts for active tenants
            query = (
                select(Post)
                .join(Tenant, Post.tenant_id == Tenant.id)
                .where(
                    Post.status == PostState.published,
                    Post.published_at >= threshold_date,
                    Tenant.is_active == True,
                )
                .order_by(Post.published_at.desc())
            )
            
            result = await self.db.execute(query)
            posts = result.scalars().all()
            
            logger.info(
                f"Found {len(posts)} posts to poll for engagement",
                extra={"post_count": len(posts)},
            )
            
            # Poll engagement for each post
            polled_count = 0
            failed_count = 0
            
            for post in posts:
                try:
                    await self.poll_post_engagement(post)
                    polled_count += 1
                except Exception as e:
                    logger.error(
                        f"Failed to poll engagement for post {post.id}",
                        extra={"post_id": str(post.id), "error": str(e)},
                    )
                    failed_count += 1
            
            logger.info(
                "Engagement polling completed",
                extra={
                    "polled": polled_count,
                    "failed": failed_count,
                    "total": len(posts),
                },
            )
            
            return {
                "polled": polled_count,
                "failed": failed_count,
                "total": len(posts),
            }
            
        except Exception as e:
            logger.error(
                "Engagement polling failed",
                extra={"error": str(e)},
            )
            raise
    
    async def poll_post_engagement(self, post: Post) -> EngagementData:
        """
        Poll engagement for a single post.
        
        Args:
            post: The Post to poll engagement for
        
        Returns:
            EngagementData with metrics
        """
        platform = post.platform.value
        platform_post_id = post.platform_post_id
        
        if not platform_post_id:
            logger.warning(
                f"Post {post.id} has no platform_post_id, skipping",
                extra={"post_id": str(post.id)},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        # Get tenant integration credentials
        integration_query = select(TenantIntegration).where(
            TenantIntegration.tenant_id == post.tenant_id,
            TenantIntegration.platform == post.platform,
            TenantIntegration.is_active == True,
        )
        integration_result = await self.db.execute(integration_query)
        integration = integration_result.scalar_one_or_none()
        
        if not integration:
            logger.warning(
                f"No active integration found for {platform}",
                extra={"tenant_id": str(post.tenant_id), "platform": platform},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        # Poll based on platform
        if platform == "linkedin":
            engagement_data = await self._poll_linkedin(platform_post_id, integration.access_token)
        elif platform == "instagram":
            engagement_data = await self._poll_instagram(platform_post_id, integration.access_token)
        elif platform == "facebook":
            engagement_data = await self._poll_facebook(platform_post_id, integration.access_token)
        elif platform == "twitter":
            engagement_data = await self._poll_twitter(platform_post_id, integration.access_token)
        else:
            logger.warning(
                f"Unsupported platform: {platform}",
                extra={"platform": platform},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        # Create or update PostEngagement record
        engagement_query = select(PostEngagement).where(
            PostEngagement.post_id == post.id,
        )
        engagement_result = await self.db.execute(engagement_query)
        engagement = engagement_result.scalar_one_or_none()
        
        # Calculate engagement rate
        total_engagements = engagement_data.likes + engagement_data.comments + engagement_data.shares
        engagement_rate = (
            (total_engagements / engagement_data.impressions) * 100
            if engagement_data.impressions > 0
            else 0.0
        )
        
        if engagement:
            # Update existing record
            engagement.likes = engagement_data.likes
            engagement.comments = engagement_data.comments
            engagement.shares = engagement_data.shares
            engagement.reach = engagement_data.reach
            engagement.impressions = engagement_data.impressions
            engagement.engagement_rate = engagement_rate
            engagement.updated_at = datetime.utcnow()
        else:
            # Create new record
            engagement = PostEngagement(
                post_id=post.id,
                tenant_id=post.tenant_id,
                platform=post.platform,
                likes=engagement_data.likes,
                comments=engagement_data.comments,
                shares=engagement_data.shares,
                reach=engagement_data.reach,
                impressions=engagement_data.impressions,
                engagement_rate=engagement_rate,
            )
            self.db.add(engagement)
        
        await self.db.commit()
        
        logger.info(
            "Engagement polled successfully",
            extra={
                "post_id": str(post.id),
                "platform": platform,
                "likes": engagement_data.likes,
                "impressions": engagement_data.impressions,
                "engagement_rate": engagement_rate,
            },
        )
        
        return engagement_data
    
    async def _poll_linkedin(self, share_urn: str, access_token: str) -> EngagementData:
        """Poll LinkedIn engagement metrics."""
        url = f"https://api.linkedin.com/v2/organizationalEntityShareStatistics"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        }
        
        params = {
            "q": "organizationalEntityShareStatistics",
            "organizationalEntity": share_urn,
            "shareUrn": share_urn,
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params, headers=headers)
            
        if response.status_code != 200:
            logger.error(
                "LinkedIn API error",
                extra={"status_code": response.status_code, "response": response.text[:200]},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        data = response.json()
        
        return EngagementData(
            likes=data.get("likeCount", 0),
            comments=data.get("commentCount", 0),
            shares=data.get("shareCount", 0),
            reach=data.get("impressionCount", 0),
            impressions=data.get("impressionCount", 0),
        )
    
    async def _poll_instagram(self, media_id: str, access_token: str) -> EngagementData:
        """Poll Instagram engagement metrics."""
        url = f"https://graph.facebook.com/v18.0/{media_id}/insights"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
        }
        
        params = {
            "metric": "likes,comments,shares,reach,impressions",
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params, headers=headers)
            
        if response.status_code != 200:
            logger.error(
                "Instagram API error",
                extra={"status_code": response.status_code, "response": response.text[:200]},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        data = response.json()
        
        # Extract metrics from Instagram response
        metrics = data.get("data", [])
        metrics_dict = {m["name"]: m["values"][0]["value"] for m in metrics}
        
        return EngagementData(
            likes=metrics_dict.get("likes", 0),
            comments=metrics_dict.get("comments", 0),
            shares=metrics_dict.get("shares", 0),
            reach=metrics_dict.get("reach", 0),
            impressions=metrics_dict.get("impressions", 0),
        )
    
    async def _poll_facebook(self, post_id: str, access_token: str) -> EngagementData:
        """Poll Facebook engagement metrics."""
        url = f"https://graph.facebook.com/v18.0/{post_id}"
        
        headers = {
            "Authorization": f"Bearer {access_token}",
        }
        
        params = {
            "fields": "likes.summary(true),comments.summary(true),shares,insights.metric(impressions)",
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params, headers=headers)
            
        if response.status_code != 200:
            logger.error(
                "Facebook API error",
                extra={"status_code": response.status_code, "response": response.text[:200]},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        data = response.json()
        
        return EngagementData(
            likes=data.get("likes", {}).get("summary", {}).get("total_count", 0),
            comments=data.get("comments", {}).get("summary", {}).get("total_count", 0),
            shares=data.get("shares", {}).get("count", 0),
            reach=data.get("insights", {}).get("data", [{}])[0].get("values", [{}])[0].get("value", 0) if data.get("insights") else 0,
            impressions=data.get("insights", {}).get("data", [{}])[0].get("values", [{}])[0].get("value", 0) if data.get("insights") else 0,
        )
    
    async def _poll_twitter(self, tweet_id: str, bearer_token: str) -> EngagementData:
        """Poll Twitter engagement metrics."""
        url = f"https://api.twitter.com/2/tweets/{tweet_id}"
        
        headers = {
            "Authorization": f"Bearer {bearer_token}",
        }
        
        params = {
            "tweet.fields": "public_metrics",
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params, headers=headers)
            
        if response.status_code != 200:
            logger.error(
                "Twitter API error",
                extra={"status_code": response.status_code, "response": response.text[:200]},
            )
            return EngagementData(likes=0, comments=0, shares=0, reach=0, impressions=0)
        
        data = response.json()
        metrics = data.get("data", {}).get("public_metrics", {})
        
        return EngagementData(
            likes=metrics.get("like_count", 0),
            comments=metrics.get("reply_count", 0),
            shares=metrics.get("retweet_count", 0),
            reach=metrics.get("impression_count", 0),
            impressions=metrics.get("impression_count", 0),
        )
