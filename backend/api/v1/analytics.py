import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import AIRecommendation, CostTracking, File, Post, PostEngagement, PostState
from database.session import get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])


class AnalyticsResponse(BaseModel):
    """Response model for analytics data."""
    total_posts: int
    total_engagements: int
    total_likes: int
    total_comments: int
    total_shares: int
    platform_breakdown: dict


class RecommendationResponse(BaseModel):
    """Response model for AI recommendations."""
    id: str
    tenant_id: str
    recommendation_type: str
    recommendation_text: str
    confidence_score: float
    implemented: bool
    created_at: datetime


class TopPost(BaseModel):
    """Top performing post."""
    post_id: str
    platform: str
    engagements: int


class AnalyticsOverview(BaseModel):
    """Analytics overview for a tenant."""
    total_posts_this_month: int
    total_impressions: int
    total_engagements: int
    avg_engagement_rate: float
    best_platform: str
    top_5_posts: list[TopPost]
    llm_cost_this_month: float
    llm_cost_cap: float
    pending_approvals_count: int


class PostAnalytics(BaseModel):
    """Post-level analytics."""
    post_id: str
    platform: str
    content_preview: str
    likes: int
    comments: int
    shares: int
    impressions: int
    engagement_rate: float
    published_at: Optional[datetime]


class CampaignAnalytics(BaseModel):
    """Campaign-level analytics (grouped by source file)."""
    file_id: str
    file_name: str
    total_posts: int
    total_likes: int
    total_comments: int
    total_shares: int
    total_impressions: int
    avg_engagement_rate: float


@router.get("/dashboard/{tenant_id}", response_model=AnalyticsResponse)
async def get_dashboard_analytics(
    tenant_id: str,
    date_range_start: Optional[str] = None,
    date_range_end: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get dashboard analytics for a tenant."""
    # Build query with date filters if provided
    engagement_query = select(PostEngagement).where(PostEngagement.tenant_id == uuid.UUID(tenant_id))
    
    if date_range_start:
        start_date = datetime.fromisoformat(date_range_start)
        engagement_query = engagement_query.where(PostEngagement.engaged_at >= start_date)
    
    if date_range_end:
        end_date = datetime.fromisoformat(date_range_end)
        engagement_query = engagement_query.where(PostEngagement.engaged_at <= end_date)
    
    # Get engagement data
    result = await db.execute(engagement_query)
    engagements = result.scalars().all()
    
    # Aggregate metrics
    platform_breakdown = {}
    for e in engagements:
        platform = e.platform
        if platform not in platform_breakdown:
            platform_breakdown[platform] = {"engagements": 0, "likes": 0, "comments": 0, "shares": 0}
        platform_breakdown[platform]["engagements"] += 1
        platform_breakdown[platform]["likes"] += e.likes or 0
        platform_breakdown[platform]["comments"] += e.comments or 0
        platform_breakdown[platform]["shares"] += e.shares or 0
    
    # Get total posts count
    posts_query = select(func.count(Post.id)).where(Post.tenant_id == uuid.UUID(tenant_id))
    if date_range_start:
        posts_query = posts_query.where(Post.created_at >= start_date)
    if date_range_end:
        posts_query = posts_query.where(Post.created_at <= end_date)
    
    posts_result = await db.execute(posts_query)
    total_posts = posts_result.scalar() or 0
    
    return AnalyticsResponse(
        total_posts=total_posts,
        total_engagements=len(engagements),
        total_likes=sum(e.likes or 0 for e in engagements),
        total_comments=sum(e.comments or 0 for e in engagements),
        total_shares=sum(e.shares or 0 for e in engagements),
        platform_breakdown=platform_breakdown,
    )


@router.get("/recommendations/{tenant_id}", response_model=list[RecommendationResponse])
async def get_recommendations(
    tenant_id: str,
    recommendation_type: Optional[str] = None,
    implemented: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get AI recommendations for a tenant."""
    query = select(AIRecommendation).where(AIRecommendation.tenant_id == uuid.UUID(tenant_id))
    
    if recommendation_type:
        query = query.where(AIRecommendation.recommendation_type == recommendation_type)
    
    if implemented is not None:
        query = query.where(AIRecommendation.implemented == implemented)
    
    query = query.order_by(AIRecommendation.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    recommendations = result.scalars().all()
    
    return [
        RecommendationResponse(
            id=str(r.id),
            tenant_id=str(r.tenant_id),
            recommendation_type=r.recommendation_type,
            recommendation_text=r.recommendation_text,
            confidence_score=r.confidence_score,
            implemented=r.implemented,
            created_at=r.created_at,
        )
        for r in recommendations
    ]


@router.patch("/recommendations/{recommendation_id}")
async def mark_recommendation_implemented(
    recommendation_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Mark a recommendation as implemented."""
    recommendation = await db.get(AIRecommendation, uuid.UUID(recommendation_id))
    
    if not recommendation:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    
    recommendation.implemented = True
    recommendation.implemented_at = datetime.utcnow()
    await db.commit()
    
    return {"message": "Recommendation marked as implemented"}


@router.get("/engagement/timeline/{tenant_id}")
async def get_engagement_timeline(
    tenant_id: str,
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
):
    """Get engagement timeline data for a tenant."""
    from datetime import timedelta
    
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days)
    
    query = select(PostEngagement).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.engaged_at >= start_date,
        PostEngagement.engaged_at <= end_date,
    ).order_by(PostEngagement.engaged_at)
    
    result = await db.execute(query)
    engagements = result.scalars().all()
    
    # Group by date
    timeline = {}
    for e in engagements:
        date_key = e.engaged_at.date().isoformat()
        if date_key not in timeline:
            timeline[date_key] = {"engagements": 0, "likes": 0, "comments": 0, "shares": 0}
        timeline[date_key]["engagements"] += 1
        timeline[date_key]["likes"] += e.likes or 0
        timeline[date_key]["comments"] += e.comments or 0
        timeline[date_key]["shares"] += e.shares or 0
    
    return {
        "tenant_id": tenant_id,
        "date_range": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "timeline": timeline,
    }


@router.get("/overview/{tenant_id}", response_model=AnalyticsOverview)
async def get_analytics_overview(
    tenant_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get analytics overview for a tenant."""
    settings = get_settings()
    
    # Calculate month start
    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    # Total posts this month
    posts_query = select(func.count(Post.id)).where(
        Post.tenant_id == uuid.UUID(tenant_id),
        Post.created_at >= month_start,
    )
    posts_result = await db.execute(posts_query)
    total_posts_this_month = posts_result.scalar() or 0
    
    # Total impressions this month
    impressions_query = select(func.sum(PostEngagement.impressions)).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.created_at >= month_start,
    )
    impressions_result = await db.execute(impressions_query)
    total_impressions = impressions_result.scalar() or 0
    
    # Total engagements (likes + comments + shares) this month
    engagements_query = select(
        func.sum(PostEngagement.likes) +
        func.sum(PostEngagement.comments) +
        func.sum(PostEngagement.shares)
    ).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.created_at >= month_start,
    )
    engagements_result = await db.execute(engagements_query)
    total_engagements = engagements_result.scalar() or 0
    
    # Average engagement rate
    avg_engagement_rate_query = select(func.avg(PostEngagement.engagement_rate)).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.created_at >= month_start,
    )
    avg_rate_result = await db.execute(avg_engagement_rate_query)
    avg_engagement_rate = avg_rate_result.scalar() or 0.0
    
    # Best platform (by total engagements)
    platform_query = select(
        PostEngagement.platform,
        func.sum(PostEngagement.likes + PostEngagement.comments + PostEngagement.shares).label("total_engagements")
    ).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.created_at >= month_start,
    ).group_by(PostEngagement.platform).order_by(func.sum(PostEngagement.likes + PostEngagement.comments + PostEngagement.shares).desc())
    
    platform_result = await db.execute(platform_query)
    platform_row = platform_result.first()
    best_platform = platform_row.platform.value if platform_row else "none"
    
    # Top 5 posts by total engagements
    top_posts_query = select(
        PostEngagement.post_id,
        PostEngagement.platform,
        (PostEngagement.likes + PostEngagement.comments + PostEngagement.shares).label("total_engagements")
    ).where(
        PostEngagement.tenant_id == uuid.UUID(tenant_id),
        PostEngagement.created_at >= month_start,
    ).order_by((PostEngagement.likes + PostEngagement.comments + PostEngagement.shares).desc()).limit(5)
    
    top_posts_result = await db.execute(top_posts_query)
    top_posts_rows = top_posts_result.all()
    
    top_5_posts = [
        TopPost(
            post_id=str(row.post_id),
            platform=row.platform.value,
            engagements=row.total_engagements,
        )
        for row in top_posts_rows
    ]
    
    # LLM cost this month
    cost_query = select(func.sum(CostTracking.cost_usd)).where(
        CostTracking.tenant_id == uuid.UUID(tenant_id),
        CostTracking.created_at >= month_start,
    )
    cost_result = await db.execute(cost_query)
    llm_cost_this_month = cost_result.scalar() or 0.0
    
    # LLM cost cap from settings
    llm_cost_cap = settings.LLM_COST_CAP
    
    # Pending approvals count
    pending_query = select(func.count(Post.id)).where(
        Post.tenant_id == uuid.UUID(tenant_id),
        Post.status == PostState.pending_review,
    )
    pending_result = await db.execute(pending_query)
    pending_approvals_count = pending_result.scalar() or 0
    
    return AnalyticsOverview(
        total_posts_this_month=total_posts_this_month,
        total_impressions=total_impressions,
        total_engagements=total_engagements,
        avg_engagement_rate=avg_engagement_rate,
        best_platform=best_platform,
        top_5_posts=top_5_posts,
        llm_cost_this_month=llm_cost_this_month,
        llm_cost_cap=llm_cost_cap,
        pending_approvals_count=pending_approvals_count,
    )


@router.get("/posts/{tenant_id}", response_model=list[PostAnalytics])
async def get_post_analytics(
    tenant_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    Get post-level breakdown.
    Returns each post with platform, content preview, engagement metrics, published_at.
    """
    query = select(Post, PostEngagement).join(PostEngagement, Post.id == PostEngagement.post_id).where(
        Post.tenant_id == uuid.UUID(tenant_id),
    ).order_by(Post.published_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    posts = result.all()
    
    return [
        PostAnalytics(
            post_id=str(post.id),
            platform=post.platform.value,
            content_preview=post.content[:200] if post.content else "",
            likes=engagement.likes or 0,
            comments=engagement.comments or 0,
            shares=engagement.shares or 0,
            impressions=engagement.impressions or 0,
            engagement_rate=engagement.engagement_rate or 0.0,
            published_at=post.published_at,
        )
        for post, engagement in posts
    ]


@router.get("/campaigns/{tenant_id}", response_model=list[CampaignAnalytics])
async def get_campaign_analytics(
    tenant_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Groups posts by source file.
    Shows aggregate engagement per campaign.
    """
    query = select(
        File.id.label("file_id"),
        File.filename.label("file_name"),
        func.count(Post.id).label("total_posts"),
        func.sum(PostEngagement.likes).label("total_likes"),
        func.sum(PostEngagement.comments).label("total_comments"),
        func.sum(PostEngagement.shares).label("total_shares"),
        func.sum(PostEngagement.impressions).label("total_impressions"),
        func.avg(PostEngagement.engagement_rate).label("avg_engagement_rate"),
    ).join(Post, File.id == Post.source_file_id).join(
        PostEngagement, Post.id == PostEngagement.post_id
    ).where(
        Post.tenant_id == uuid.UUID(tenant_id),
    ).group_by(File.id, File.filename).order_by(func.sum(PostEngagement.likes + PostEngagement.comments + PostEngagement.shares).desc())
    
    result = await db.execute(query)
    campaigns = result.all()
    
    return [
        CampaignAnalytics(
            file_id=str(row.file_id),
            file_name=row.file_name,
            total_posts=row.total_posts,
            total_likes=row.total_likes or 0,
            total_comments=row.total_comments or 0,
            total_shares=row.total_shares or 0,
            total_impressions=row.total_impressions or 0,
            avg_engagement_rate=row.avg_engagement_rate or 0.0,
        )
        for row in campaigns
    ]
