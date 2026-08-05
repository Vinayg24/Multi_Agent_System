import uuid
from datetime import datetime
from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import AuditLog, Post, PostStateEvent
from observability.logging import get_logger
from observability.notifications import send_transition_notification

logger = get_logger(__name__)


@dataclass
class TransitionResult:
    """Result of a state transition."""
    success: bool
    from_state: str
    to_state: str
    error_message: Optional[str] = None


class PostStateMachine:
    """Manages post state transitions with validation and audit logging."""
    
    # Valid state transitions: from_state -> [to_states]
    VALID_TRANSITIONS = {
        None: ["draft"],
        "draft": ["pending_review"],
        "pending_review": ["approved", "rejected"],
        "approved": ["scheduled"],
        "rejected": ["revision_requested"],
        "revision_requested": ["pending_review"],
        "scheduled": ["published"],
        "published": ["archived"],
        # Admin override: any state can go to archived
        "archived": [],  # Terminal state
    }
    
    # Admin-only transitions
    ADMIN_OVERRIDE_TRANSITIONS = {
        "draft": ["archived"],
        "pending_review": ["archived"],
        "approved": ["archived"],
        "rejected": ["archived"],
        "revision_requested": ["archived"],
        "scheduled": ["archived"],
        "published": ["archived"],
        "published": ["archived"],
    }
    
    @classmethod
    def is_valid_transition(
        cls,
        from_state: Optional[str],
        to_state: str,
        is_admin: bool = False,
    ) -> bool:
        """Check if a transition is valid."""
        # Check admin override for archived
        if to_state == "archived" and is_admin:
            return from_state in cls.ADMIN_OVERRIDE_TRANSITIONS
        
        # Check normal transitions
        valid_to_states = cls.VALID_TRANSITIONS.get(from_state, [])
        return to_state in valid_to_states
    
    @classmethod
    async def transition(
        cls,
        post_id: uuid.UUID,
        to_state: str,
        user_id: uuid.UUID,
        note: Optional[str] = None,
        db: AsyncSession = None,
        is_admin: bool = False,
        trace_id: Optional[str] = None,
    ) -> TransitionResult:
        """
        Execute a state transition for a post.
        
        Args:
            post_id: The post ID to transition
            to_state: The target state
            user_id: The user performing the transition
            note: Optional note for the transition
            db: Database session
            is_admin: Whether the user has admin privileges
            trace_id: Optional trace ID for logging
        
        Returns:
            TransitionResult with success status and details
        """
        trace_id = trace_id or str(uuid.uuid4())
        
        try:
            # 1. Get current post from DB (lock row with FOR UPDATE)
            result = await db.execute(
                select(Post).where(Post.id == post_id).with_for_update()
            )
            post = result.scalar_one_or_none()
            
            if not post:
                return TransitionResult(
                    success=False,
                    from_state="",
                    to_state=to_state,
                    error_message=f"Post {post_id} not found",
                )
            
            # 2. Get current state from latest PostStateEvent record
            current_state = await cls.get_current_state(post_id, db)
            
            # 3. Validate the transition is in the valid map
            if not cls.is_valid_transition(current_state, to_state, is_admin):
                valid_states = cls.VALID_TRANSITIONS.get(current_state, [])
                if is_admin and to_state == "archived":
                    valid_states = cls.ADMIN_OVERRIDE_TRANSITIONS.get(current_state, [])
                
                return TransitionResult(
                    success=False,
                    from_state=current_state or "None",
                    to_state=to_state,
                    error_message=(
                        f"Invalid transition from {current_state or 'None'} to {to_state}. "
                        f"Valid transitions: {valid_states}"
                    ),
                )
            
            # 5. Create new PostStateEvent record with all fields
            post_state = PostStateEvent(
                post_id=post.id,
                tenant_id=post.tenant_id,
                from_state=current_state or "",
                to_state=to_state,
                transitioned_by=user_id,
                note=note,
                transitioned_at=datetime.utcnow(),
            )
            db.add(post_state)
            
            # 6. Update post's updated_at timestamp
            post.updated_at = datetime.utcnow()
            
            # 7. Commit transaction
            await db.commit()
            await db.refresh(post)
            
            # 8. Call send_transition_notification
            await send_transition_notification(
                post_id=post.id,
                from_state=current_state or "None",
                to_state=to_state,
                tenant_id=post.tenant_id,
                post_title=post.content[:50] + "..." if len(post.content) > 50 else post.content,
            )
            
            # 9. Log transition with trace_id
            logger.info(
                "State transition successful",
                extra={
                    "trace_id": trace_id,
                    "post_id": str(post.id),
                    "tenant_id": str(post.tenant_id),
                    "user_id": str(user_id),
                    "from_state": current_state or "None",
                    "to_state": to_state,
                    "note": note,
                },
            )
            
            # Create audit log entry
            audit_log = AuditLog(
                user_id=user_id,
                tenant_id=post.tenant_id,
                action="state_transition",
                resource_type="Post",
                resource_id=post.id,
                details={
                    "from_state": current_state or "None",
                    "to_state": to_state,
                    "note": note,
                    "trace_id": trace_id,
                },
                created_at=datetime.utcnow(),
            )
            db.add(audit_log)
            await db.commit()
            
            return TransitionResult(
                success=True,
                from_state=current_state or "None",
                to_state=to_state,
            )
            
        except Exception as e:
            await db.rollback()
            logger.error(
                "State transition failed",
                extra={
                    "trace_id": trace_id,
                    "post_id": str(post_id),
                    "to_state": to_state,
                    "error": str(e),
                },
            )
            return TransitionResult(
                success=False,
                from_state="",
                to_state=to_state,
                error_message=f"Transition failed: {str(e)}",
            )
    
    @classmethod
    async def get_current_state(cls, post_id: uuid.UUID, db: AsyncSession) -> Optional[str]:
        """
        Get the current state of a post.
        
        Returns the to_state of the most recent PostStateEvent record.
        """
        query = (
            select(PostStateEvent)
            .where(PostStateEvent.post_id == post_id)
            .order_by(PostStateEvent.transitioned_at.desc())
            .limit(1)
        )
        
        result = await db.execute(query)
        latest_state = result.scalar_one_or_none()
        
        if latest_state:
            return latest_state.to_state
        
        return None
    
    @classmethod
    async def get_state_history(cls, post_id: uuid.UUID, db: AsyncSession) -> list[PostStateEvent]:
        """
        Get the state history of a post.
        
        Returns all PostStateEvent records ordered by transitioned_at ASC.
        """
        query = (
            select(PostStateEvent)
            .where(PostStateEvent.post_id == post_id)
            .order_by(PostStateEvent.transitioned_at.asc())
        )
        
        result = await db.execute(query)
        states = result.scalars().all()
        
        return list(states)
