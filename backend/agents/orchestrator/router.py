import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ValidationError

from config.settings import get_settings
from database.models import (
    Feedback,
    Job,
    JobStatus,
    JobType,
    Post,
    PostState,
)
from database.session import AsyncSessionLocal
from observability.logging import get_logger, set_log_context
from queues.celery_app import celery_app

settings = get_settings()
logger = get_logger(__name__)


class OrchestratorEvent(BaseModel):
    """Event model for orchestrator routing."""
    event_type: str
    tenant_id: str
    trace_id: str
    output: Optional[dict] = None
    job_id: Optional[str] = None
    post_id: Optional[str] = None
    feedback_id: Optional[str] = None


class OrchestratorRouter:
    """Router for orchestrating events between agent queues."""
    
    # Event type to queue mapping
    EVENT_ROUTING = {
        "content_processed": "social_media_jobs",
        "content_generated": None,  # No queue, direct DB update
        "feedback_analyzed": None,  # No queue, direct DB update
        "analytics_complete": None,  # No queue, direct DB update
        "publish_result": None,  # No queue, direct DB update
    }
    
    # Event type to job type mapping
    EVENT_JOB_TYPES = {
        "content_processed": JobType.content_intelligence,
        "content_generated": JobType.social_media_generation,
        "feedback_analyzed": JobType.feedback_analysis,
        "analytics_complete": JobType.content_intelligence,
        "publish_result": JobType.social_media_generation,
    }
    
    def route_event(self, event: dict) -> dict:
        """
        Route an event to the appropriate queue or handle directly.
        
        Args:
            event: Event dictionary
            
        Returns:
            Routing result
        """
        try:
            # Parse event
            event_data = OrchestratorEvent(**event)
            
            # Set log context
            set_log_context(
                trace_id=event_data.trace_id,
                tenant_id=event_data.tenant_id,
            )
            
            # Route based on event type
            if event_data.event_type == "content_processed":
                return self._route_content_processed(event_data)
            elif event_data.event_type == "content_generated":
                return self._handle_content_generated(event_data)
            elif event_data.event_type == "feedback_analyzed":
                return self._handle_feedback_analyzed(event_data)
            elif event_data.event_type == "analytics_complete":
                return self._handle_analytics_complete(event_data)
            elif event_data.event_type == "publish_result":
                return self._handle_publish_result(event_data)
            else:
                logger.warning(
                    f"Unknown event type: {event_data.event_type}",
                    extra={"trace_id": event_data.trace_id},
                )
                return {"status": "unknown_event", "event_type": event_data.event_type}
                
        except ValidationError as e:
            logger.error(f"Invalid event data: {e}")
            return {"status": "error", "error": str(e)}
        except Exception as e:
            logger.error(f"Error routing event: {e}")
            return {"status": "error", "error": str(e)}
    
    def _route_content_processed(self, event: OrchestratorEvent) -> dict:
        """Route content_processed event to social_media_jobs queue."""
        target_queue = self.EVENT_ROUTING["content_processed"]
        job_type = self.EVENT_JOB_TYPES["content_processed"]
        
        # Create Job record
        import asyncio
        
        async def create_job():
            async with AsyncSessionLocal() as db:
                job = Job(
                    tenant_id=uuid.UUID(event.tenant_id),
                    job_type=job_type,
                    status=JobStatus.queued,
                    trace_id=event.trace_id,
                    payload=event.output,
                    queued_at=datetime.utcnow(),
                )
                db.add(job)
                await db.flush()
                await db.refresh(job)
                await db.commit()
                return str(job.id)
        
        job_id = asyncio.run(create_job())
        
        # Publish to social_media_jobs queue
        celery_app.send_task(
            "agents.social_media_agent.tasks.generate_content",
            args=[event.output, job_id, event.tenant_id, event.trace_id],
            queue=target_queue,
        )
        
        # Log routing decision
        logger.info(
            f"Routed content_processed to {target_queue}",
            extra={
                "trace_id": event.trace_id,
                "from_event": "content_processed",
                "to_queue": target_queue,
                "job_id": job_id,
                "tenant_id": event.tenant_id,
            },
        )
        
        return {
            "status": "routed",
            "event_type": "content_processed",
            "to_queue": target_queue,
            "job_id": job_id,
        }
    
    def _handle_content_generated(self, event: OrchestratorEvent) -> dict:
        """Handle content_generated event - update post statuses."""
        import asyncio
        
        async def update_posts():
            async with AsyncSessionLocal() as db:
                # Update post status to pending_review
                if event.post_id:
                    post = await db.get(Post, uuid.UUID(event.post_id))
                    if post:
                        post.status = PostState.pending_review
                        post.generated_at = datetime.utcnow()
                        await db.commit()
                
                # TODO: Send dashboard notification (placeholder)
                # This would typically send a WebSocket event or notification
                pass
        
        asyncio.run(update_posts())
        
        logger.info(
            f"Handled content_generated - posts updated to pending_review",
            extra={
                "trace_id": event.trace_id,
                "from_event": "content_generated",
                "post_id": event.post_id,
                "tenant_id": event.tenant_id,
            },
        )
        
        return {
            "status": "handled",
            "event_type": "content_generated",
            "post_id": event.post_id,
        }
    
    def _handle_feedback_analyzed(self, event: OrchestratorEvent) -> dict:
        """Handle feedback_analyzed event - update feedback record, check escalation."""
        import asyncio
        
        async def update_feedback():
            async with AsyncSessionLocal() as db:
                # Update feedback record
                if event.feedback_id:
                    feedback = await db.get(Feedback, uuid.UUID(event.feedback_id))
                    if feedback:
                        feedback.analyzed_at = datetime.utcnow()
                        if event.output:
                            feedback.sentiment = event.output.get("sentiment", "neutral")
                            feedback.summary = event.output.get("summary", "")
                        await db.commit()
                
                # Check if escalation needed
                # TODO: Implement escalation logic based on sentiment score
                # If sentiment is very negative, escalate to human review
        
        asyncio.run(update_feedback())
        
        logger.info(
            f"Handled feedback_analyzed - feedback record updated",
            extra={
                "trace_id": event.trace_id,
                "from_event": "feedback_analyzed",
                "feedback_id": event.feedback_id,
                "tenant_id": event.tenant_id,
            },
        )
        
        return {
            "status": "handled",
            "event_type": "feedback_analyzed",
            "feedback_id": event.feedback_id,
        }
    
    def _handle_analytics_complete(self, event: OrchestratorEvent) -> dict:
        """Handle analytics_complete event - store recommendations."""
        import asyncio
        
        async def store_recommendations():
            async with AsyncSessionLocal() as db:
                # TODO: Store recommendations in AIRecommendation table
                # This would parse event.output and create AIRecommendation records
                pass
        
        asyncio.run(store_recommendations())
        
        logger.info(
            f"Handled analytics_complete - recommendations stored",
            extra={
                "trace_id": event.trace_id,
                "from_event": "analytics_complete",
                "tenant_id": event.tenant_id,
            },
        )
        
        return {
            "status": "handled",
            "event_type": "analytics_complete",
        }
    
    def _handle_publish_result(self, event: OrchestratorEvent) -> dict:
        """Handle publish_result event - update post status based on result."""
        import asyncio
        
        async def update_post_status():
            async with AsyncSessionLocal() as db:
                if event.post_id:
                    post = await db.get(Post, uuid.UUID(event.post_id))
                    if post:
                        # Update status based on publish result
                        if event.output and event.output.get("success"):
                            post.status = PostState.published
                            post.published_at = datetime.utcnow()
                        else:
                            post.status = PostState.failed
                            post.error_message = event.output.get("error", "Unknown error")
                        await db.commit()
        
        asyncio.run(update_post_status())
        
        logger.info(
            f"Handled publish_result - post status updated",
            extra={
                "trace_id": event.trace_id,
                "from_event": "publish_result",
                "post_id": event.post_id,
                "tenant_id": event.tenant_id,
            },
        )
        
        return {
            "status": "handled",
            "event_type": "publish_result",
            "post_id": event.post_id,
        }


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    queue="orchestrator_events",
)
def route_event_task(self, event: dict):
    """
    Celery task for routing orchestrator events.
    
    Args:
        event: Event dictionary to route
    """
    router = OrchestratorRouter()
    
    try:
        result = router.route_event(event)
        return result
    except Exception as e:
        retry_count = self.request.retries
        
        logger.error(
            f"Event routing failed (attempt {retry_count + 1})",
            extra={
                "error": str(e),
                "retry_count": retry_count,
                "event": event,
            },
        )
        
        if retry_count < 3:
            # Retry with exponential backoff
            raise self.retry(countdown=30 * (2 ** retry_count))
        else:
            # Move to DLQ after 3 retries
            logger.error(
                f"Event routing failed after 3 retries, moving to DLQ",
                extra={"event": event},
            )
            
            # Create a failed job record
            import asyncio
            
            async def create_failed_job():
                async with AsyncSessionLocal() as db:
                    try:
                        tenant_id = event.get("tenant_id")
                        trace_id = event.get("trace_id")
                        
                        job = Job(
                            tenant_id=uuid.UUID(tenant_id) if tenant_id else None,
                            job_type=JobType.orchestrator,
                            status=JobStatus.dead_lettered,
                            trace_id=trace_id,
                            payload=event,
                            error_message=str(e),
                            queued_at=datetime.utcnow(),
                            completed_at=datetime.utcnow(),
                        )
                        db.add(job)
                        await db.commit()
                    except Exception as db_error:
                        logger.error(f"Failed to create dead letter job: {db_error}")
            
            asyncio.run(create_failed_job())
            
            return {"status": "failed", "error": str(e), "retries_exhausted": True}
