from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from database.session import get_db
from database.models import Post, PostStateEvent
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from config.settings import get_settings
import uuid
import logging

router = APIRouter(prefix="/api/v1/internal", tags=["internal"])
settings = get_settings()
logger = logging.getLogger(__name__)


class PublishCallbackBody(BaseModel):
    post_id: str
    platform: str
    tenant_id: str
    success: bool
    platform_post_id: Optional[str] = None
    error_message: Optional[str] = None
    published_at: Optional[str] = None
    callback_secret: str


@router.post("/publish-callback")
async def publish_callback(
    body: PublishCallbackBody,
    db: AsyncSession = Depends(get_db)
):
    """
    Receives publishing result from n8n.
    Updates post state to published or failed.
    """
    
    # Verify callback secret
    if body.callback_secret != settings.PUBLISH_CALLBACK_SECRET:
        logger.warning(
            f"Invalid callback secret for post {body.post_id}"
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid callback secret"
        )
    
    logger.info(
        f"Publish callback: post={body.post_id} "
        f"platform={body.platform} "
        f"success={body.success}"
    )
    
    try:
        post_uuid = uuid.UUID(body.post_id)
        
        # Get the post
        result = await db.execute(
            select(Post).where(Post.id == post_uuid)
        )
        post = result.scalar_one_or_none()
        
        if not post:
            logger.error(f"Post {body.post_id} not found in callback")
            return {"received": True, "warning": "Post not found"}
        
        if body.success:
            # Update post with platform post ID
            post.platform_post_id = body.platform_post_id
            post.published_at = datetime.utcnow()
            
            # Transition to published
            db.add(PostStateEvent(
                id=uuid.uuid4(),
                post_id=post.id,
                tenant_id=post.tenant_id,
                from_state="scheduled",
                to_state="published",
                note=f"Published successfully. Platform ID: {body.platform_post_id}",
                transitioned_at=datetime.utcnow()
            ))
            
            logger.info(
                f"Post {body.post_id} published on {body.platform}. "
                f"Platform post ID: {body.platform_post_id}"
            )
            
        else:
            # Transition to failed state
            db.add(PostStateEvent(
                id=uuid.uuid4(),
                post_id=post.id,
                tenant_id=post.tenant_id,
                from_state="scheduled",
                to_state="revision_requested",
                note=f"Publishing failed: {body.error_message}",
                transitioned_at=datetime.utcnow()
            ))
            
            logger.error(
                f"Post {body.post_id} failed on {body.platform}: "
                f"{body.error_message}"
            )
        
        await db.commit()
        
        return {
            "received": True,
            "post_id": body.post_id,
            "status": "published" if body.success else "failed"
        }
        
    except Exception as e:
        logger.error(f"Callback error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.get("/publish-status/{post_id}")
async def get_publish_status(
    post_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Check current publishing status of a post."""
    result = await db.execute(
        select(PostStateEvent)
        .where(PostStateEvent.post_id == uuid.UUID(post_id))
        .order_by(PostStateEvent.transitioned_at.desc())
        .limit(1)
    )
    state = result.scalar_one_or_none()
    
    return {
        "post_id": post_id,
        "current_state": state.to_state if state else "unknown",
        "last_updated": state.transitioned_at.isoformat() if state else None
    }
