import uuid
import asyncio
from datetime import datetime

from celery import shared_task
from sqlalchemy import select, and_, func

from database.models import Post, PostStateEvent, Tenant
from database.session import AsyncSessionLocal
from observability.logging import get_logger

logger = get_logger(__name__)


def run_async(coro):
    """Helper to run async coroutine in synchronous context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


@shared_task(
    bind=True,
    name="check_and_publish",
    queue="social_media_jobs",
    max_retries=3,
    default_retry_delay=60,
)
def check_and_publish(self):
    """
    Celery Beat task to check for scheduled posts and publish them.
    
    Runs every 5 minutes via Celery Beat schedule.
    """
    return run_async(_check_and_publish_async())


async def _check_and_publish_async():
    try:
        async with AsyncSessionLocal() as session:
            # Window-function subquery: get the single latest state per post
            state_rn_subq = (
                select(
                    PostStateEvent.post_id,
                    PostStateEvent.to_state,
                    PostStateEvent.transitioned_at,
                    func.row_number().over(
                        partition_by=PostStateEvent.post_id,
                        order_by=[
                            PostStateEvent.transitioned_at.desc(),
                            PostStateEvent.id.desc(),
                        ],
                    ).label("rn"),
                )
                .subquery()
            )

            latest_state = (
                select(state_rn_subq)
                .where(state_rn_subq.c.rn == 1)
                .subquery()
            )

            query = (
                select(Post)
                .join(Tenant, Post.tenant_id == Tenant.id)
                .join(latest_state, Post.id == latest_state.c.post_id)
                .where(
                    latest_state.c.to_state == "scheduled",
                    Post.scheduled_for <= datetime.utcnow(),
                    Tenant.is_active == True,
                )
                .order_by(Post.scheduled_for.asc())
            )
            
            result = await session.execute(query)
            posts_to_publish = result.scalars().all()
            
            if not posts_to_publish:
                logger.info("No scheduled posts to publish")
                return {"published": 0, "skipped": 0}
            
            logger.info(
                f"Found {len(posts_to_publish)} scheduled posts to publish",
                extra={"count": len(posts_to_publish)},
            )
            
            # Run as individual Celery tasks per post (isolate failures)
            published_count = 0
            skipped_count = 0
            
            for post in posts_to_publish:
                try:
                    # Trigger individual publish task for each post
                    publish_single_post_task.delay(str(post.id))
                    published_count += 1
                    
                    logger.info(
                        "Triggered publish task for post",
                        extra={
                            "post_id": str(post.id),
                            "tenant_id": str(post.tenant_id),
                            "platform": post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
                            "scheduled_for": post.scheduled_for.isoformat(),
                        },
                    )
                    
                except Exception as e:
                    logger.error(
                        "Failed to trigger publish task for post",
                        extra={
                            "post_id": str(post.id),
                            "error": str(e),
                        },
                    )
                    skipped_count += 1
            
            return {
                "published": published_count,
                "skipped": skipped_count,
                "total": len(posts_to_publish),
            }
            
    except Exception as e:
        logger.error(
            "check_and_publish task failed",
            extra={"error": str(e)},
        )
        raise


@shared_task(
    bind=True,
    name="publish_single_post",
    queue="social_media_jobs",
    max_retries=3,
    default_retry_delay=60,
)
def publish_single_post_task(self, post_id: str):
    """
    Individual task to publish a single post.
    """
    return run_async(_publish_single_post_async(post_id))


async def _publish_single_post_async(post_id: str):
    from agents.social_media_agent.publisher import PostPublisher
    try:
        async with AsyncSessionLocal() as session:
            publisher = PostPublisher(session)
            result = await publisher.publish_approved_post(uuid.UUID(post_id))
            
            logger.info(
                "Publish single post task completed",
                extra={
                    "post_id": post_id,
                    "result": result,
                },
            )
            
            return result
            
    except Exception as e:
        logger.error(
            "publish_single_post task failed",
            extra={
                "post_id": post_id,
                "error": str(e),
            },
        )
        raise


@shared_task(
    bind=True,
    name="handle_publish_retry",
    queue="social_media_jobs",
    max_retries=2,
    default_retry_delay=300,
)
def handle_publish_retry(self, retry_payload: dict):
    """
    Handle publish retry events from the dead letter queue.
    """
    try:
        post_id = retry_payload.get("post_id")
        platform = retry_payload.get("platform")
        error_code = retry_payload.get("error_code")
        error_message = retry_payload.get("error")
        
        logger.warning(
            "Handling publish retry",
            extra={
                "post_id": post_id,
                "platform": platform,
                "error_code": error_code,
                "error_message": error_message,
            },
        )
        
        # For permanent failures, log and notify instead of retrying
        permanent_errors = {
            "AUTH_EXPIRED",
            "CREDENTIALS_ERROR",
            "MISSING_MEDIA",
            "CIRCUIT_OPEN",
        }
        
        if error_code in permanent_errors:
            logger.error(
                "Permanent publish failure - manual intervention required",
                extra={
                    "post_id": post_id,
                    "platform": platform,
                    "error_code": error_code,
                    "error_message": error_message,
                },
            )
            
            return {
                "status": "permanent_failure",
                "post_id": post_id,
                "platform": platform,
                "error_code": error_code,
            }
        
        # For transient failures, could retry (but this is from DLQ, so limited)
        logger.info(
            "Transient failure - could retry",
            extra={
                "post_id": post_id,
                "platform": platform,
                "error_code": error_code,
            },
        )
        
        return {
            "status": "transient_failure",
            "post_id": post_id,
            "platform": platform,
            "error_code": error_code,
        }
        
    except Exception as e:
        logger.error(
            "handle_publish_retry task failed",
            extra={
                "retry_payload": retry_payload,
                "error": str(e),
            },
        )
        raise
