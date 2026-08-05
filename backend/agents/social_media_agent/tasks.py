import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ValidationError

from agents.social_media_agent.generator import SocialMediaGenerator
from config.settings import get_settings
from database.models import (
    File,
    Job,
    JobStatus,
    Post,
    PostStateEvent,
    Tenant,
)
from database.session import AsyncSessionLocal
from observability.logging import get_logger, set_log_context
from queues.celery_app import celery_app

settings = get_settings()
logger = get_logger(__name__)


class SocialMediaInput(BaseModel):
    """Input for social media content generation."""
    job_id: str
    trace_id: str
    tenant_id: str
    file_id: str
    extracted_text: str
    summary: str
    topic_tags: list[str]
    prior_recommendations: Optional[list[str]] = None
    platforms: list[str] = ["linkedin", "instagram", "facebook", "twitter"]
    variants_per_platform: int = 3


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=110,
    time_limit=120,
    queue="social_media_jobs",
)
def generate_social_content(self, job_message: dict):
    """
    Generate social media content for all platforms.
    
    Args:
        job_message: Dictionary with job details
    """
    # Parse input
    try:
        input_data = SocialMediaInput(**job_message)
    except ValidationError as e:
        logger.error(f"Invalid job message: {e}")
        return {"status": "error", "error": str(e)}
    
    # Set log context
    set_log_context(
        trace_id=input_data.trace_id,
        tenant_id=input_data.tenant_id,
        job_id=input_data.job_id,
    )
    
    logger.info(
        f"Starting social media content generation",
        extra={
            "job_id": input_data.job_id,
            "file_id": input_data.file_id,
            "platforms": input_data.platforms,
        },
    )
    
    # Update job status to running
    async def update_job_status(status: JobStatus, result: Optional[dict] = None):
        async with AsyncSessionLocal() as db:
            job = await db.get(Job, uuid.UUID(input_data.job_id))
            if job:
                job.status = status
                if result:
                    job.result = result
                job.started_at = datetime.utcnow() if status == JobStatus.running else job.started_at
                job.completed_at = datetime.utcnow() if status == JobStatus.completed else job.completed_at
                await db.commit()
    
    import asyncio
    asyncio.run(update_job_status(JobStatus.running))
    
    try:
        # Get tenant's hospital_name from PostgreSQL
        async def get_hospital_name():
            async with AsyncSessionLocal() as db:
                tenant = await db.get(Tenant, uuid.UUID(input_data.tenant_id))
                return tenant.name if tenant else "Unknown Hospital"
        
        hospital_name = asyncio.run(get_hospital_name())
        
        # Call SocialMediaGenerator
        generator = SocialMediaGenerator()
        generation_result = generator.generate_all_platforms(
            file_id=input_data.file_id,
            tenant_id=input_data.tenant_id,
            extracted_text=input_data.extracted_text,
            summary=input_data.summary,
            topic_tags=input_data.topic_tags,
            hospital_name=hospital_name,
            prior_recommendations=input_data.prior_recommendations,
        )
        
        # Create Post and PostState records for each variant
        post_ids = []
        
        async def create_posts():
            async with AsyncSessionLocal() as db:
                for variant in generation_result.variants:
                    # Create Post record
                    post = Post(
                        tenant_id=uuid.UUID(input_data.tenant_id),
                        file_id=uuid.UUID(input_data.file_id),
                        job_id=uuid.UUID(input_data.job_id),
                        platform=variant.platform,
                        variant_number=variant.variant_number,
                        content=variant.content,
                        hashtags=variant.hashtags,
                        suggested_time=variant.suggested_time,
                        created_at=datetime.utcnow(),
                    )
                    db.add(post)
                    await db.flush()
                    await db.refresh(post)
                    post_ids.append(str(post.id))
                    
                    # Create PostStateEvent: None -> draft
                    post_state_1 = PostStateEvent(
                        post_id=post.id,
                        tenant_id=post.tenant_id,
                        from_state=None,
                        to_state="draft",
                        transitioned_at=datetime.utcnow(),
                    )
                    db.add(post_state_1)
                    
                    # Create PostStateEvent: draft -> pending_review
                    post_state_2 = PostStateEvent(
                        post_id=post.id,
                        tenant_id=post.tenant_id,
                        from_state="draft",
                        to_state="pending_review",
                        transitioned_at=datetime.utcnow(),
                    )
                    db.add(post_state_2)
                    
                    await db.commit()
        
        asyncio.run(create_posts())
        
        # Publish to orchestrator_events
        celery_app.send_task(
            "agents.orchestrator.router.route_event_task",
            args=[
                {
                    "event_type": "content_generated",
                    "tenant_id": input_data.tenant_id,
                    "trace_id": input_data.trace_id,
                    "job_id": input_data.job_id,
                    "post_ids": post_ids,
                }
            ],
            queue="orchestrator_events",
        )
        
        # Update job status to completed
        async def update_completed():
            async with AsyncSessionLocal() as db:
                job = await db.get(Job, uuid.UUID(input_data.job_id))
                if job:
                    job.status = JobStatus.completed
                    job.result = {
                        "post_ids": post_ids,
                        "total_variants": len(generation_result.variants),
                        "total_tokens_used": generation_result.total_tokens_used,
                        "total_cost_usd": generation_result.total_cost_usd,
                        "cache_hits": generation_result.cache_hits,
                    }
                    job.completed_at = datetime.utcnow()
                    await db.commit()
        
        asyncio.run(update_completed())
        
        logger.info(
            f"Social media content generation completed successfully",
            extra={
                "job_id": input_data.job_id,
                "post_ids": post_ids,
                "total_variants": len(generation_result.variants),
            },
        )
        
        return {
            "status": "completed",
            "post_ids": post_ids,
            "total_variants": len(generation_result.variants),
            "total_tokens_used": generation_result.total_tokens_used,
            "total_cost_usd": generation_result.total_cost_usd,
            "cache_hits": generation_result.cache_hits,
        }
        
    except Exception as e:
        # Retry logic
        retry_count = self.request.retries
        
        logger.error(
            f"Social media content generation failed (attempt {retry_count + 1})",
            extra={
                "job_id": input_data.job_id,
                "error": str(e),
                "retry_count": retry_count,
            },
        )
        
        if retry_count < 3:
            # Retry with exponential backoff
            raise self.retry(countdown=30 * (2 ** retry_count))
        else:
            # Move to DLQ after 3 retries
            logger.error(
                f"Social media content generation failed after 3 retries, moving to DLQ",
                extra={"job_id": input_data.job_id},
            )
            
            async def update_failed():
                async with AsyncSessionLocal() as db:
                    job = await db.get(Job, uuid.UUID(input_data.job_id))
                    if job:
                        job.status = JobStatus.dead_lettered
                        job.error_message = str(e)
                        job.completed_at = datetime.utcnow()
                        await db.commit()
            
            asyncio.run(update_failed())
            
            return {"status": "failed", "error": str(e), "retries_exhausted": True}
