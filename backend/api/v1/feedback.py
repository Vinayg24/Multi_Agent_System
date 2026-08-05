import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from database.models import Feedback, UserRole
from database.session import get_db

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackResponse(BaseModel):
    """Response model for feedback."""
    id: str
    tenant_id: str
    feedback_text: str
    source: str
    sentiment: Optional[str]
    sentiment_score: Optional[float]
    category: Optional[str]
    severity_score: Optional[int]
    action_items: Optional[list[str]]
    is_escalated: bool
    is_resolved: bool
    resolved_by: Optional[str]
    resolved_at: Optional[datetime]
    processed_at: Optional[datetime]
    created_at: datetime


class FeedbackCreateRequest(BaseModel):
    """Request model for creating feedback."""
    tenant_id: str
    feedback_text: str
    source: str


@router.post("", response_model=FeedbackResponse)
async def create_feedback(
    feedback_data: FeedbackCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create new feedback record."""
    feedback = Feedback(
        tenant_id=uuid.UUID(feedback_data.tenant_id),
        feedback_text=feedback_data.feedback_text,
        source=feedback_data.source,
        created_at=datetime.utcnow(),
    )
    
    db.add(feedback)
    await db.commit()
    await db.refresh(feedback)
    
    return FeedbackResponse(
        id=str(feedback.id),
        tenant_id=str(feedback.tenant_id),
        feedback_text=feedback.feedback_text,
        source=feedback.source,
        sentiment=feedback.sentiment,
        sentiment_score=feedback.sentiment_score,
        category=feedback.category,
        severity_score=feedback.severity_score,
        action_items=feedback.action_items,
        is_escalated=feedback.is_escalated,
        is_resolved=feedback.is_resolved,
        resolved_by=str(feedback.resolved_by) if feedback.resolved_by else None,
        resolved_at=feedback.resolved_at,
        processed_at=feedback.processed_at,
        created_at=feedback.created_at,
    )


@router.get("", response_model=list[FeedbackResponse])
async def list_feedback(
    sentiment: Optional[str] = None,
    category: Optional[str] = None,
    is_escalated: Optional[bool] = None,
    is_resolved: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    List all feedback for a tenant with optional filters.
    Escalated items first (ORDER BY is_escalated DESC).
    """
    tenant_id = current_user.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant ID not found in token")
    query = select(Feedback).where(Feedback.tenant_id == uuid.UUID(str(tenant_id)))
    
    if sentiment:
        query = query.where(Feedback.sentiment == sentiment)
    if category:
        query = query.where(Feedback.category == category)
    if is_escalated is not None:
        query = query.where(Feedback.is_escalated == is_escalated)
    if is_resolved is not None:
        query = query.where(Feedback.is_resolved == is_resolved)
    
    # Escalated items first, then by created_at desc
    query = query.order_by(Feedback.is_escalated.desc(), Feedback.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    feedback_list = result.scalars().all()
    
    return [
        FeedbackResponse(
            id=str(f.id),
            tenant_id=str(f.tenant_id),
            feedback_text=f.feedback_text,
            source=f.source,
            sentiment=f.sentiment,
            sentiment_score=f.sentiment_score,
            category=f.category,
            severity_score=f.severity_score,
            action_items=f.action_items,
            is_escalated=f.is_escalated,
            is_resolved=f.is_resolved,
            resolved_by=str(f.resolved_by) if f.resolved_by else None,
            resolved_at=f.resolved_at,
            processed_at=f.processed_at,
            created_at=f.created_at,
        )
        for f in feedback_list
    ]


@router.get("/{feedback_id}", response_model=FeedbackResponse)
async def get_feedback(feedback_id: str, db: AsyncSession = Depends(get_db)):
    """Get a specific feedback by ID with full detail including action items."""
    feedback = await db.get(Feedback, uuid.UUID(feedback_id))
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    return FeedbackResponse(
        id=str(feedback.id),
        tenant_id=str(feedback.tenant_id),
        feedback_text=feedback.feedback_text,
        source=feedback.source,
        sentiment=feedback.sentiment,
        sentiment_score=feedback.sentiment_score,
        category=feedback.category,
        severity_score=feedback.severity_score,
        action_items=feedback.action_items,
        is_escalated=feedback.is_escalated,
        is_resolved=feedback.is_resolved,
        resolved_by=str(feedback.resolved_by) if feedback.resolved_by else None,
        resolved_at=feedback.resolved_at,
        processed_at=feedback.processed_at,
        created_at=feedback.created_at,
    )


@router.patch("/{feedback_id}/resolve")
async def resolve_feedback(
    feedback_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Resolve feedback.
    Authenticated via JWT — any logged-in user with content_manager or admin role.
    Sets is_resolved=True and resolved_at timestamp.
    """
    tenant_id = current_user.get("tenant_id")
    role = current_user.get("role", "")
    user_id = current_user.get("sub")

    if role not in [UserRole.content_manager.value, UserRole.admin.value]:
        raise HTTPException(
            status_code=403,
            detail="Only content_manager or admin can resolve feedback",
        )

    try:
        fb_uuid = uuid.UUID(str(feedback_id))
        t_uuid = uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid ID format")

    result = await db.execute(
        select(Feedback).where(
            and_(
                Feedback.id == fb_uuid,
                Feedback.tenant_id == t_uuid,
            )
        )
    )
    feedback = result.scalar_one_or_none()

    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")

    feedback.is_resolved = True
    feedback.resolved_at = datetime.utcnow()
    if user_id:
        try:
            feedback.resolved_by = uuid.UUID(str(user_id))
        except (ValueError, AttributeError):
            pass

    await db.commit()

    return {
        "success": True,
        "feedback_id": str(feedback.id),
        "is_resolved": True,
        "resolved_at": feedback.resolved_at.isoformat(),
    }


@router.delete("/{feedback_id}")
async def delete_feedback(feedback_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a feedback record."""
    feedback = await db.get(Feedback, uuid.UUID(feedback_id))
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    await db.delete(feedback)
    await db.commit()
    
    return {"message": "Feedback deleted successfully"}


@router.get("/summary/tenant/{tenant_id}")
async def get_feedback_summary(
    tenant_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get summary statistics for feedback by tenant."""
    from sqlalchemy import func
    
    result = await db.execute(
        select(
            func.count(Feedback.id).label("total"),
            func.sum(func.case((Feedback.sentiment == "positive", 1), else_=0)).label("positive"),
            func.sum(func.case((Feedback.sentiment == "negative", 1), else_=0)).label("negative"),
            func.sum(func.case((Feedback.sentiment == "neutral", 1), else_=0)).label("neutral"),
            func.sum(func.case((Feedback.is_escalated == True, 1), else_=0)).label("escalated"),
            func.sum(func.case((Feedback.is_resolved == True, 1), else_=0)).label("resolved"),
        )
        .where(Feedback.tenant_id == uuid.UUID(tenant_id))
    )
    
    stats = result.fetchone()
    
    return {
        "total_feedback": stats.total or 0,
        "positive_count": stats.positive or 0,
        "negative_count": stats.negative or 0,
        "neutral_count": stats.neutral or 0,
        "escalated_count": stats.escalated or 0,
        "resolved_count": stats.resolved or 0,
    }
