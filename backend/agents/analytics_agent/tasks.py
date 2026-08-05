import uuid
from datetime import datetime
from typing import Optional

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from config.settings import get_settings
from database.models import AIRecommendation, Job, JobStatus, Post, PostEngagement
from database.session import AsyncSessionLocal
from observability.logging import get_logger, log_cost, set_log_context
from queues.celery_app import celery_app

settings = get_settings()
logger = get_logger(__name__)


class AnalyticsInput(BaseModel):
    """Input for analytics processing."""
    job_id: str
    trace_id: str
    tenant_id: str
    date_range_start: str
    date_range_end: str
    metrics: list[str] = ["engagement", "reach", "impressions", "clicks"]


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=120,
    time_limit=150,
    queue="analytics_jobs",
)
def process_analytics(self, job_message: dict):
    """
    Process analytics and generate AI recommendations.
    
    Args:
        job_message: Dictionary with job details
    """
    try:
        input_data = AnalyticsInput(**job_message)
    except ValidationError as e:
        logger.error(f"Invalid job message: {e}")
        return {"status": "error", "error": str(e)}
    
    set_log_context(
        trace_id=input_data.trace_id,
        tenant_id=input_data.tenant_id,
        job_id=input_data.job_id,
    )
    
    logger.info(f"Starting analytics processing", extra={"tenant_id": input_data.tenant_id})
    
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
        # Fetch engagement data from PostgreSQL
        async def fetch_engagement_data():
            async with AsyncSessionLocal() as db:
                from sqlalchemy import select
                from datetime import datetime
                
                start_date = datetime.fromisoformat(input_data.date_range_start)
                end_date = datetime.fromisoformat(input_data.date_range_end)
                
                result = await db.execute(
                    select(PostEngagement)
                    .where(PostEngagement.tenant_id == uuid.UUID(input_data.tenant_id))
                    .where(PostEngagement.engaged_at >= start_date)
                    .where(PostEngagement.engaged_at <= end_date)
                )
                engagements = result.scalars().all()
                
                # Aggregate metrics
                metrics_summary = {
                    "total_engagements": len(engagements),
                    "total_likes": sum(e.likes or 0 for e in engagements),
                    "total_comments": sum(e.comments or 0 for e in engagements),
                    "total_shares": sum(e.shares or 0 for e in engagements),
                    "platforms": {},
                }
                
                for e in engagements:
                    platform = e.platform
                    if platform not in metrics_summary["platforms"]:
                        metrics_summary["platforms"][platform] = {
                            "engagements": 0,
                            "likes": 0,
                            "comments": 0,
                            "shares": 0,
                        }
                    metrics_summary["platforms"][platform]["engagements"] += 1
                    metrics_summary["platforms"][platform]["likes"] += e.likes or 0
                    metrics_summary["platforms"][platform]["comments"] += e.comments or 0
                    metrics_summary["platforms"][platform]["shares"] += e.shares or 0
                
                return metrics_summary
        
        metrics_data = asyncio.run(fetch_engagement_data())
        
        # Generate AI recommendations using GPT-4o-mini
        openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
        
        analytics_prompt = (
            "Analyze this healthcare social media analytics data and provide actionable recommendations. "
            "Return a JSON object with: "
            "{\"recommendations\": [\"recommendation1\", \"recommendation2\", ...], "
            "\"top_performing_platform\": \"platform_name\", "
            "\"improvement_areas\": [\"area1\", \"area2\"], "
            "\"summary\": \"brief summary\"}"
        )
        
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a healthcare social media analytics expert."},
                {"role": "user", "content": f"{analytics_prompt}\n\nAnalytics Data:\n{metrics_data}"},
            ],
            temperature=0.3,
            max_tokens=800,
        )
        
        import json
        recommendations = json.loads(response.choices[0].message.content)
        
        # Track cost
        if hasattr(response, "usage"):
            tokens = response.usage.total_tokens
            cost_usd = tokens * 0.15 / 1_000_000
            log_cost(input_data.tenant_id, "analytics_agent", "gpt-4o-mini", tokens, cost_usd, False)
        
        # Store recommendations in AIRecommendation table
        async def store_recommendations():
            async with AsyncSessionLocal() as db:
                for rec in recommendations.get("recommendations", []):
                    ai_rec = AIRecommendation(
                        tenant_id=uuid.UUID(input_data.tenant_id),
                        recommendation_type="analytics",
                        recommendation_text=rec,
                        confidence_score=0.8,
                        implemented=False,
                        created_at=datetime.utcnow(),
                    )
                    db.add(ai_rec)
                await db.commit()
        
        asyncio.run(store_recommendations())
        
        # Publish to orchestrator
        celery_app.send_task(
            "agents.orchestrator.router.route_event_task",
            args=[
                {
                    "event_type": "analytics_complete",
                    "tenant_id": input_data.tenant_id,
                    "trace_id": input_data.trace_id,
                    "output": recommendations,
                }
            ],
            queue="orchestrator_events",
        )
        
        # Update job status
        result_data = {
            "metrics": metrics_data,
            "recommendations": recommendations,
        }
        asyncio.run(update_job_status(JobStatus.completed, result=result_data))
        
        logger.info(f"Analytics processing completed", extra={"tenant_id": input_data.tenant_id})
        
        return {"status": "completed", "result": result_data}
        
    except Exception as e:
        retry_count = self.request.retries
        logger.error(f"Analytics processing failed (attempt {retry_count + 1})", extra={"error": str(e)})
        
        if retry_count < 3:
            raise self.retry(countdown=30 * (2 ** retry_count))
        else:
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


@celery_app.task(
    bind=True,
    name="poll_engagement",
    max_retries=3,
    default_retry_delay=60,
    queue="analytics_jobs",
)
def poll_engagement_task(self):
    """Celery task wrapper to poll social media engagement."""
    import asyncio
    from agents.analytics_agent.engagement import EngagementPoller
    
    async def run():
        async with AsyncSessionLocal() as db:
            poller = EngagementPoller(db)
            await poller.poll_all()
            
    try:
        asyncio.run(run())
        return {"status": "completed"}
    except Exception as e:
        logger.error(f"Engagement polling task failed: {e}")
        raise self.retry(exc=e)

