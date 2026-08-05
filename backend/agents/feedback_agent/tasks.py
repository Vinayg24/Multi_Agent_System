import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ValidationError

from agents.feedback_agent.escalation import EscalationHandler
from agents.feedback_agent.sentiment import SentimentAnalyzer
from config.settings import get_settings
from database.models import Feedback, Job, JobStatus
from database.session import AsyncSessionLocal
from observability.logging import get_logger, set_log_context
from queues.celery_app import celery_app
from queues.queue_names import ORCHESTRATOR_EVENTS

settings = get_settings()
logger = get_logger(__name__)


class FeedbackInput(BaseModel):
    """Input for feedback analysis."""
    job_id: str
    trace_id: str
    tenant_id: str
    feedback_id: str
    feedback_text: str
    source: str  # "survey", "social_media", "direct", etc.


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=20,
    time_limit=60,
    queue="feedback_jobs",
)
def analyze_feedback(self, job_message: dict):
    """
    Analyze feedback using sentiment analysis.
    
    Args:
        job_message: Dictionary with job details
    """
    try:
        input_data = FeedbackInput(**job_message)
    except ValidationError as e:
        logger.error(f"Invalid job message: {e}")
        return {"status": "error", "error": str(e)}
    
    set_log_context(
        trace_id=input_data.trace_id,
        tenant_id=input_data.tenant_id,
        job_id=input_data.job_id,
    )
    
    logger.info(f"Starting feedback analysis", extra={"feedback_id": input_data.feedback_id})
    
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
        # 4. Call SentimentAnalyzer.analyze() with feedback text
        async def analyze_and_update():
            async with AsyncSessionLocal() as db:
                # 3. Get Feedback record from DB
                feedback = await db.get(Feedback, uuid.UUID(input_data.feedback_id))
                if not feedback:
                    logger.error(f"Feedback not found: {input_data.feedback_id}")
                    return None
                
                # Initialize sentiment analyzer
                sentiment_analyzer = SentimentAnalyzer(tenant_id=uuid.UUID(input_data.tenant_id))
                
                # Analyze sentiment
                sentiment_result = await sentiment_analyzer.analyze(
                    feedback_text=input_data.feedback_text,
                    source=input_data.source,
                    tenant_id=uuid.UUID(input_data.tenant_id),
                    db=db,
                )
                
                # 5. Update Feedback record with all sentiment results
                feedback.sentiment = sentiment_result.sentiment
                feedback.sentiment_score = sentiment_result.sentiment_score
                feedback.category = sentiment_result.category
                feedback.severity_score = sentiment_result.severity_score
                feedback.action_items = sentiment_result.action_items
                feedback.processed_at = datetime.utcnow()
                
                is_escalated = False
                
                # 6. If requires_escalation: Call EscalationHandler.handle_escalation()
                if sentiment_result.requires_escalation:
                    escalation_handler = EscalationHandler(tenant_id=uuid.UUID(input_data.tenant_id))
                    escalation_result = await escalation_handler.handle_escalation(
                        feedback_id=uuid.UUID(input_data.feedback_id),
                        sentiment_result=sentiment_result,
                        tenant_id=uuid.UUID(input_data.tenant_id),
                        db=db,
                    )
                    is_escalated = escalation_result.escalated
                
                await db.commit()
                
                # 7. Publish to orchestrator_events
                celery_app.send_task(
                    "handle_orchestrator_event",
                    args=[{
                        "event_type": "feedback_analyzed",
                        "feedback_id": str(input_data.feedback_id),
                        "is_escalated": is_escalated,
                        "tenant_id": input_data.tenant_id,
                        "trace_id": input_data.trace_id,
                    }],
                    queue=ORCHESTRATOR_EVENTS,
                )
                
                return {
                    "sentiment": sentiment_result.sentiment,
                    "is_escalated": is_escalated,
                }
        
        result = asyncio.run(analyze_and_update())
        
        # 8. Update Job status = "completed"
        asyncio.run(update_job_status(JobStatus.completed, result=result))
        
        logger.info(f"Feedback analysis completed", extra={"feedback_id": input_data.feedback_id})
        
        return {"status": "completed", "result": result}
        
    except Exception as e:
        retry_count = self.request.retries
        logger.error(f"Feedback analysis failed (attempt {retry_count + 1})", extra={"error": str(e)})
        
        # 9. Retry on failure with exponential backoff
        if retry_count < 3:
            raise self.retry(countdown=20 * (2 ** retry_count))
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
    name="weekly_feedback_summary",
    max_retries=3,
    default_retry_delay=60,
    queue="feedback_jobs",
)
def weekly_feedback_summary_task(self):
    """Celery task wrapper to generate weekly feedback summary."""
    import asyncio
    from agents.feedback_agent.sentiment import weekly_summary
    
    async def run():
        async with AsyncSessionLocal() as db:
            await weekly_summary(db)
            
    try:
        asyncio.run(run())
        return {"status": "completed"}
    except Exception as e:
        logger.error(f"Weekly summary task failed: {e}")
        raise self.retry(exc=e)

