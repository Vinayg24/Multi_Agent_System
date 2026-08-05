import uuid
import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import Post, PostEngagement, PostState, PostStateEvent, Tenant
from integrations.facebook import FacebookPublisher
from integrations.instagram import InstagramPublisher
from integrations.linkedin import LinkedInPublisher
from integrations.twitter import TwitterPublisher
from observability.logging import get_logger
from queues.celery_app import celery_app

logger = get_logger(__name__)


class PostPublisher:
    """Publisher for approved social media posts across all platforms."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()
    
    async def publish_approved_post(self, post_id: uuid.UUID) -> dict:
        """
        Publish an approved post to all configured platforms.
        
        Args:
            post_id: The post ID to publish
        
        Returns:
            dict with platform-specific results and metadata
        """
        # Import Redis client here to avoid circular imports
        from queues.celery_app import redis_client
        
        result = {
            "post_id": str(post_id),
            "already_published": False,
            "results_per_platform": {},
            "success_count": 0,
            "failure_count": 0,
        }
        
        try:
            # 1. Get post from DB, verify state = "scheduled"
            query = select(Post).where(Post.id == post_id)
            post_result = await self.db.execute(query)
            post = post_result.scalar_one_or_none()
            
            if not post:
                logger.error(
                    "Post not found for publishing",
                    extra={"post_id": str(post_id)},
                )
                result["error"] = "Post not found"
                return result
            
            # Get latest state from PostStateEvent
            state_query = (
                select(PostStateEvent.to_state)
                .where(PostStateEvent.post_id == post_id)
                .order_by(PostStateEvent.transitioned_at.desc())
                .limit(1)
            )
            state_result = await self.db.execute(state_query)
            current_state = state_result.scalar_one_or_none()
            
            if not current_state or current_state != PostState.scheduled:
                current_state_val = current_state.value if hasattr(current_state, "value") else str(current_state) if current_state else "unknown"
                logger.warning(
                    "Post not in scheduled state",
                    extra={
                        "post_id": str(post_id),
                        "current_state": current_state_val,
                    },
                )
                result["error"] = f"Post not in scheduled state: {current_state_val}"
                return result
            
            # Get tenant for idempotency key
            tenant_query = select(Tenant).where(Tenant.id == post.tenant_id)
            tenant_result = await self.db.execute(tenant_query)
            tenant = tenant_result.scalar_one_or_none()
            
            if not tenant or not tenant.is_active:
                logger.warning(
                    "Tenant not found or inactive",
                    extra={"tenant_id": str(post.tenant_id)},
                )
                result["error"] = "Tenant not found or inactive"
                return result
            
            # 2. Verify idempotency: check Redis key
            idempotency_key = f"tenant:{post.tenant_id}:published:{post_id}"
            existing = await redis_client.get(idempotency_key)
            
            if existing:
                logger.info(
                    "Post already published (idempotency check)",
                    extra={"post_id": str(post_id), "tenant_id": str(post.tenant_id)},
                )
                result["already_published"] = True
                return result
            
            # 3. Get correct publisher for each platform
            # For this post, we only publish to its specific platform
            platform = post.platform.value
            publishers = {}
            
            if platform == "linkedin":
                publishers["linkedin"] = LinkedInPublisher(post.tenant_id, self.db)
            elif platform == "instagram":
                publishers["instagram"] = InstagramPublisher(post.tenant_id, self.db)
            elif platform == "facebook":
                publishers["facebook"] = FacebookPublisher(post.tenant_id, self.db)
            elif platform == "twitter":
                publishers["twitter"] = TwitterPublisher(post.tenant_id, self.db)
            
            if not publishers:
                logger.error(
                    "No publisher found for platform",
                    extra={"post_id": str(post_id), "platform": platform},
                )
                result["error"] = f"No publisher found for platform: {platform}"
                return result

            # Download post media if present
            temp_file_path = None
            if post.file_id:
                try:
                    from database.models import File
                    file_query = select(File).where(File.id == post.file_id)
                    file_result = await self.db.execute(file_query)
                    file_rec = file_result.scalar_one_or_none()
                    
                    if file_rec and file_rec.drive_file_id:
                        from integrations.google_drive import download_file_from_drive
                        ext_to_mime = {
                            "pdf": "application/pdf",
                            "png": "image/png",
                            "jpg": "image/jpeg",
                            "jpeg": "image/jpeg",
                            "gif": "image/gif",
                            "webp": "image/webp",
                            "mp4": "video/mp4",
                            "mov": "video/quicktime",
                            "avi": "video/x-msvideo",
                            "webm": "video/webm",
                        }
                        mime_type = ext_to_mime.get(file_rec.file_type.lower(), "application/octet-stream")
                        
                        temp_file_path, _ = await asyncio.to_thread(
                            download_file_from_drive,
                            file_rec.drive_file_id,
                            file_rec.file_name,
                            mime_type,
                        )
                except Exception as e:
                    logger.error(f"Failed to download media for Celery post publishing: {e}")
            
            # 4. Run ALL platform publishes INDEPENDENTLY
            publish_tasks = []
            for platform_name, publisher in publishers.items():
                task = self._publish_single_platform(
                    publisher,
                    post.content,
                    post.scheduled_for,
                    media_path=temp_file_path,
                )
                publish_tasks.append((platform_name, task))
            
            # Execute all tasks with return_exceptions=True
            try:
                results = await asyncio.gather(
                    *[task for _, task in publish_tasks],
                    return_exceptions=True,
                )
            finally:
                if temp_file_path:
                    try:
                        import os
                        if os.path.exists(temp_file_path):
                            os.remove(temp_file_path)
                            logger.info(f"Deleted celery temporary file: {temp_file_path}")
                    except Exception as e:
                        logger.error(f"Failed to delete celery temporary file: {e}")
            
            # Map results back to platforms
            for (platform_name, _), publish_result in zip(publish_tasks, results):
                if isinstance(publish_result, Exception):
                    logger.error(
                        "Platform publish raised exception",
                        extra={
                            "post_id": str(post_id),
                            "platform": platform_name,
                            "error": str(publish_result),
                        },
                    )
                    result["results_per_platform"][platform_name] = {
                        "success": False,
                        "error": str(publish_result),
                        "error_code": "EXCEPTION",
                    }
                    result["failure_count"] += 1
                else:
                    result["results_per_platform"][platform_name] = {
                        "success": publish_result.success,
                        "platform_post_id": publish_result.platform_post_id,
                        "error_message": publish_result.error_message,
                        "error_code": publish_result.error_code,
                    }
                    
                    if publish_result.success:
                        result["success_count"] += 1
                    else:
                        result["failure_count"] += 1
            
            # 5. For each platform result
            for platform_name, platform_result in result["results_per_platform"].items():
                if platform_result["success"]:
                    # Update post platform_post_id
                    post.platform_post_id = platform_result["platform_post_id"]
                    
                    # Create PostEngagement record (all zeros initially)
                    engagement = PostEngagement(
                        post_id=post.id,
                        tenant_id=post.tenant_id,
                        platform=post.platform,
                        likes=0,
                        shares=0,
                        comments=0,
                        reach=0,
                        impressions=0,
                        engagement_rate=None,
                    )
                    self.db.add(engagement)
                    
                    logger.info(
                        "Platform publish successful",
                        extra={
                            "post_id": str(post_id),
                            "platform": platform_name,
                            "platform_post_id": platform_result["platform_post_id"],
                        },
                    )
                else:
                    # Log failure with error details
                    logger.error(
                        "Platform publish failed",
                        extra={
                            "post_id": str(post_id),
                            "platform": platform_name,
                            "error": platform_result.get("error_message"),
                            "error_code": platform_result.get("error_code"),
                        },
                    )
                    
                    # Publish retry event to dead letter queue if permanent failure
                    if self._is_permanent_failure(platform_result.get("error_code")):
                        await self._publish_retry_event(
                            post_id,
                            platform_name,
                            platform_result,
                        )
            
            # If at least one platform succeeded, transition to published
            if result["success_count"] > 0:
                self.db.add(PostStateEvent(
                    post_id=post.id,
                    tenant_id=post.tenant_id,
                    from_state="scheduled",
                    to_state=PostState.published,
                    note="Published to social media platform",
                    transitioned_at=datetime.utcnow()
                ))
                post.published_at = datetime.utcnow()
                post.updated_at = datetime.utcnow()
                await self.db.commit()
                await self.db.refresh(post)
            
            # 6. Set Redis idempotency key
            await redis_client.setex(
                idempotency_key,
                86400,  # 24 hours
                "done",
            )
            
            # 7. Publish result to orchestrator_events
            await self._publish_orchestrator_event(
                post_id,
                post.tenant_id,
                result,
            )
            
            return result
            
        except Exception as e:
            logger.error(
                "Publish approved post failed",
                extra={"post_id": str(post_id), "error": str(e)},
            )
            result["error"] = str(e)
            return result
    
    async def _publish_single_platform(
        self,
        publisher,
        content: str,
        scheduled_for: Optional[datetime],
        media_path: Optional[str] = None,
    ):
        """Publish to a single platform."""
        import inspect
        sig = inspect.signature(publisher.publish)
        if "media_path" in sig.parameters:
            return await publisher.publish(content, scheduled_for, media_path=media_path)
        return await publisher.publish(content, scheduled_for)
    
    def _is_permanent_failure(self, error_code: Optional[str]) -> bool:
        """Determine if a failure is permanent (non-retryable)."""
        permanent_errors = {
            "AUTH_EXPIRED",
            "CREDENTIALS_ERROR",
            "MISSING_MEDIA",
            "CIRCUIT_OPEN",
        }
        return error_code in permanent_errors
    
    async def _publish_retry_event(
        self,
        post_id: uuid.UUID,
        platform: str,
        platform_result: dict,
    ):
        """Publish a retry event to the dead letter queue."""
        try:
            from queues.queue_names import DEAD_LETTER_QUEUE
            
            retry_payload = {
                "post_id": str(post_id),
                "platform": platform,
                "error": platform_result.get("error_message"),
                "error_code": platform_result.get("error_code"),
                "timestamp": datetime.utcnow().isoformat(),
            }
            
            celery_app.send_task(
                "handle_publish_retry",
                args=[retry_payload],
                queue=DEAD_LETTER_QUEUE,
            )
            
            logger.info(
                "Published retry event to DLQ",
                extra={
                    "post_id": str(post_id),
                    "platform": platform,
                },
            )
            
        except Exception as e:
            logger.error(
                "Failed to publish retry event",
                extra={
                    "post_id": str(post_id),
                    "platform": platform,
                    "error": str(e),
                },
            )
    
    async def _publish_orchestrator_event(
        self,
        post_id: uuid.UUID,
        tenant_id: uuid.UUID,
        result: dict,
    ):
        """Publish result to orchestrator events queue."""
        try:
            from queues.queue_names import ORCHESTRATOR_EVENTS
            
            event_payload = {
                "event_type": "publish_result",
                "post_id": str(post_id),
                "tenant_id": str(tenant_id),
                "results_per_platform": result["results_per_platform"],
                "success_count": result["success_count"],
                "failure_count": result["failure_count"],
                "timestamp": datetime.utcnow().isoformat(),
            }
            
            celery_app.send_task(
                "handle_orchestrator_event",
                args=[event_payload],
                queue=ORCHESTRATOR_EVENTS,
            )
            
            logger.info(
                "Published orchestrator event",
                extra={
                    "post_id": str(post_id),
                    "tenant_id": str(tenant_id),
                    "event_type": "publish_result",
                },
            )
            
        except Exception as e:
            logger.error(
                "Failed to publish orchestrator event",
                extra={
                    "post_id": str(post_id),
                    "tenant_id": str(tenant_id),
                    "error": str(e),
                },
            )
