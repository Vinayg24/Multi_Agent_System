import json
import uuid
from datetime import datetime, timedelta
from typing import Optional

from openai import OpenAI
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import AIRecommendation, File, Post, PostEngagement
from observability.langfuse_client import get_tracker
from observability.logging import get_logger, log_cost
from observability.tracing import extract_trace_id
from queues.celery_app import celery_app
from queues.queue_names import ORCHESTRATOR_EVENTS

logger = get_logger(__name__)


class AnalyticsReporter:
    """Reporter for generating analytics recommendations."""
    
    def __init__(self, tenant_id: uuid.UUID, db: AsyncSession):
        self.tenant_id = tenant_id
        self.db = db
        self.settings = get_settings()
        self.openai_client = OpenAI(api_key=self.settings.OPENAI_API_KEY)
    
    async def generate_recommendations(self):
        """
        Generate content recommendations based on engagement data.
        
        Runs after every engagement poll cycle.
        """
        try:
            # 1. Query last 30 days of post_engagement data
            threshold_date = datetime.utcnow() - timedelta(days=30)
            
            engagement_query = select(PostEngagement).join(Post).where(
                Post.tenant_id == self.tenant_id,
                PostEngagement.created_at >= threshold_date,
            )
            engagement_result = await self.db.execute(engagement_query)
            engagements = engagement_result.scalars().all()
            
            if not engagements:
                logger.info(
                    "No engagement data found for recommendations",
                    extra={"tenant_id": str(self.tenant_id)},
                )
                return None
            
            # 2. Find top 5 performing posts (by engagement_rate)
            top_posts_query = select(Post, PostEngagement).join(PostEngagement).where(
                Post.tenant_id == self.tenant_id,
                PostEngagement.created_at >= threshold_date,
            ).order_by(PostEngagement.engagement_rate.desc()).limit(5)
            
            top_posts_result = await self.db.execute(top_posts_query)
            top_posts = top_posts_result.all()
            
            # 3. Find bottom 5 performing posts
            bottom_posts_query = select(Post, PostEngagement).join(PostEngagement).where(
                Post.tenant_id == self.tenant_id,
                PostEngagement.created_at >= threshold_date,
            ).order_by(PostEngagement.engagement_rate.asc()).limit(5)
            
            bottom_posts_result = await self.db.execute(bottom_posts_query)
            bottom_posts = bottom_posts_result.all()
            
            # 4. Find best performing platform
            platform_query = select(
                PostEngagement.platform,
                func.avg(PostEngagement.engagement_rate).label("avg_rate")
            ).join(Post).where(
                Post.tenant_id == self.tenant_id,
                PostEngagement.created_at >= threshold_date,
            ).group_by(PostEngagement.platform).order_by(func.avg(PostEngagement.engagement_rate).desc())
            
            platform_result = await self.db.execute(platform_query)
            platform_row = platform_result.first()
            best_platform = platform_row.platform.value if platform_row else "none"
            
            # 5. Find best performing topic_tags (join with files table via posts)
            topics_query = select(
                File.topic_tags,
                func.avg(PostEngagement.engagement_rate).label("avg_rate")
            ).join(Post, File.id == Post.source_file_id).join(PostEngagement).where(
                Post.tenant_id == self.tenant_id,
                PostEngagement.created_at >= threshold_date,
                File.topic_tags.isnot(None),
            ).group_by(File.topic_tags).order_by(func.avg(PostEngagement.engagement_rate).desc()).limit(5)
            
            topics_result = await self.db.execute(topics_query)
            best_topics = [row.topic_tags for row in topics_result.all()]
            
            # Prepare summaries for GPT
            top_posts_summary = [
                {
                    "platform": post.platform.value,
                    "engagement_rate": round(engagement.engagement_rate, 2),
                    "content_preview": post.content[:100] if post.content else "",
                }
                for post, engagement in top_posts
            ]
            
            bottom_posts_summary = [
                {
                    "platform": post.platform.value,
                    "engagement_rate": round(engagement.engagement_rate, 2),
                    "content_preview": post.content[:100] if post.content else "",
                }
                for post, engagement in bottom_posts
            ]
            
            # 6. Call GPT-4o-mini
            system_prompt = "You are a healthcare social media strategist."
            user_prompt = (
                "Based on this engagement data for a hospital's social media, "
                "generate content recommendations.\n\n"
                f"Top posts: {json.dumps(top_posts_summary, indent=2)}\n"
                f"Bottom posts: {json.dumps(bottom_posts_summary, indent=2)}\n"
                f"Best platform: {best_platform}\n"
                f"Best topics: {best_topics}\n\n"
                "Return ONLY valid JSON:\n"
                "{\n"
                '  "recommended_topics": [list of 5 topics],\n'
                '  "recommended_formats": [list of 3 format suggestions],\n'
                '  "best_posting_times": {platform: time},\n'
                '  "summary": "one paragraph summary"\n'
                "}"
            )
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.7,
                max_tokens=500,
            )
            
            # Parse JSON response with retry
            content = response.choices[0].message.content
            try:
                recommendations = json.loads(content)
            except json.JSONDecodeError:
                # Retry once
                response = self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt + "\n\nPlease return ONLY valid JSON, no markdown formatting."},
                    ],
                    temperature=0.7,
                    max_tokens=500,
                )
                content = response.choices[0].message.content
                recommendations = json.loads(content)
            
            # Track cost with Langfuse
            if hasattr(response, "usage"):
                prompt_tokens = response.usage.prompt_tokens if hasattr(response.usage, "prompt_tokens") else 0
                completion_tokens = response.usage.completion_tokens if hasattr(response.usage, "completion_tokens") else 0
                total_tokens = response.usage.total_tokens
                cost_usd = total_tokens * 0.15 / 1_000_000
                
                # Track with Langfuse
                tracker = get_tracker()
                trace_id = extract_trace_id() or str(uuid.uuid4())
                await tracker.track_llm_call(
                    trace_id=trace_id,
                    agent_name="analytics_agent",
                    model="gpt-4o-mini",
                    prompt=user_prompt,
                    response=content,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cost_usd=cost_usd,
                    tenant_id=str(self.tenant_id),
                    cached=False,
                    metadata={"task": "generate_recommendations"},
                )
                
                # Also log via observability
                log_cost(str(self.tenant_id), "analytics_agent", "gpt-4o-mini", total_tokens, cost_usd, False)
            
            # 7. Store as AIRecommendation record
            recommendation = AIRecommendation(
                tenant_id=self.tenant_id,
                recommendation_type="content_strategy",
                recommendation_text=json.dumps(recommendations),
                confidence_score=0.85,  # Default confidence
                implemented=False,
            )
            self.db.add(recommendation)
            await self.db.commit()
            
            # 8. Publish to orchestrator_events
            celery_app.send_task(
                "handle_orchestrator_event",
                args=[{
                    "event_type": "analytics_complete",
                    "tenant_id": str(self.tenant_id),
                    "recommendation_id": str(recommendation.id),
                }],
                queue=ORCHESTRATOR_EVENTS,
            )
            
            logger.info(
                "Analytics recommendations generated",
                extra={
                    "tenant_id": str(self.tenant_id),
                    "recommendation_id": str(recommendation.id),
                },
            )
            
            return recommendations
            
        except Exception as e:
            logger.error(
                "Failed to generate analytics recommendations",
                extra={"tenant_id": str(self.tenant_id), "error": str(e)},
            )
            raise
