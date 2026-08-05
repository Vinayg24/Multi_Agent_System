import uuid
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, and_, func, over
from sqlalchemy.orm import aliased
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import AuditLog, Post, PostStateEvent, Tenant, File
from database.session import get_db
from api.dependencies import get_current_user

router = APIRouter(prefix="/posts", tags=["posts"])


class PostResponse(BaseModel):
    """Response model for post."""
    id: str
    tenant_id: str
    file_id: Optional[str]
    job_id: Optional[str]
    platform: str
    variant_number: int
    content: str
    hashtags: list[str]
    suggested_time: Optional[str]
    status: str
    character_count: int
    created_at: Optional[str]
    generated_at: Optional[str]
    published_at: Optional[str]
    scheduled_for: Optional[str]
    platform_post_id: Optional[str] = None
    current_state: Optional[str] = None
    file_name: Optional[str] = None


class PostDetailResponse(BaseModel):
    """Response model for post with state history."""
    post: PostResponse
    state_history: list[dict]


class PostApproveRequest(BaseModel):
    """Request model for approving a post."""
    scheduled_for: datetime
    selected_variant: int


class ApprovePostBody(BaseModel):
    scheduled_for: Optional[datetime] = None
    selected_variant: int = 1


class PostRejectRequest(BaseModel):
    """Request model for rejecting a post."""
    reason: str


class PostReviseRequest(BaseModel):
    """Request model for requesting revision."""
    note: str


class PostEditRequest(BaseModel):
    """Request model for editing post content."""
    content: str


class GeneratePostsBody(BaseModel):
    content: str
    content_type: str = "medical_awareness"
    hospital_name: Optional[str] = None
    topic_tags: Optional[List[str]] = None
    platforms: Optional[List[str]] = None
    variants_per_platform: int = 3


class PublishDirectBody(BaseModel):
    """Request model for direct LinkedIn publish."""
    edited_content: Optional[str] = None
    scheduled_for: Optional[datetime] = None


def create_audit_log(
    db: AsyncSession,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: Optional[uuid.UUID] = None,
    details: Optional[dict] = None,
):
    """Helper to create audit log entries."""
    audit_log = AuditLog(
        user_id=user_id,
        tenant_id=tenant_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        entity_type=resource_type,
        entity_id=resource_id,
        details=details or {},
        created_at=datetime.utcnow(),
    )
    db.add(audit_log)


def send_notification(tenant_id: str, message: str, notification_type: str):
    """Helper to send notifications (placeholder for n8n integration)."""
    # TODO: Integrate with n8n webhook for notifications
    pass


@router.get("", response_model=list[PostResponse])
async def list_posts(
    status: Optional[str] = None,
    platform: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """List all posts for the current tenant with optional filters."""
    tenant_id = current_user.get("tenant_id")

    # Window-function subquery: pick the single latest state event per post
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
        select(Post, latest_state.c.to_state.label("current_state"), File.file_name.label("file_name"))
        .outerjoin(latest_state, Post.id == latest_state.c.post_id)
        .outerjoin(File, Post.file_id == File.id)
        .where(Post.tenant_id == uuid.UUID(tenant_id))
    )

    if status:
        query = query.where(latest_state.c.to_state == status)

    if platform:
        query = query.where(Post.platform == platform)

    query = query.order_by(Post.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    rows = result.fetchall()
    
    posts_list = []
    for row in rows:
        post = row[0]
        current_state = row[1] or "draft"
        file_name = row[2] or ""
        
        posts_list.append({
            "id": str(post.id),
            "tenant_id": str(post.tenant_id),
            "file_id": str(post.file_id) if post.file_id else "",
            "job_id": str(post.job_id) if post.job_id else "",
            "platform": post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
            "variant_number": post.variant_number,
            "content": post.content,
            "hashtags": post.hashtags or [],
            "suggested_time": post.suggested_time.isoformat() if post.suggested_time else None,
            "status": current_state,
            "current_state": current_state,
            "character_count": len(post.content),
            "created_at": post.created_at.isoformat() if post.created_at else None,
            "generated_at": post.created_at.isoformat() if post.created_at else None,
            "published_at": post.published_at.isoformat() if post.published_at else None,
            "scheduled_for": post.scheduled_for.isoformat() if post.scheduled_for else None,
            "platform_post_id": post.platform_post_id or "",
            "file_name": file_name
        })
    
    return posts_list


@router.get("/published", response_model=list[PostResponse])
async def get_published_posts(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Fetch all posts where current state is published."""
    tenant_id = current_user.get("tenant_id")

    # Window-function subquery: pick the single latest state event per post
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
        select(Post, latest_state.c.to_state.label("current_state"), File.file_name.label("file_name"))
        .outerjoin(latest_state, Post.id == latest_state.c.post_id)
        .outerjoin(File, Post.file_id == File.id)
        .where(Post.tenant_id == uuid.UUID(tenant_id))
        .where(latest_state.c.to_state == "published")
        .order_by(Post.published_at.desc())
    )

    result = await db.execute(query)
    rows = result.fetchall()

    posts_list = []
    for row in rows:
        post = row[0]
        current_state = row[1] or "published"
        file_name = row[2] or ""

        posts_list.append({
            "id": str(post.id),
            "tenant_id": str(post.tenant_id),
            "file_id": str(post.file_id) if post.file_id else "",
            "job_id": str(post.job_id) if post.job_id else "",
            "platform": post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
            "variant_number": post.variant_number,
            "content": post.content,
            "hashtags": post.hashtags or [],
            "suggested_time": post.suggested_time.isoformat() if post.suggested_time else None,
            "status": current_state,
            "current_state": current_state,
            "character_count": len(post.content),
            "created_at": post.created_at.isoformat() if post.created_at else None,
            "generated_at": post.created_at.isoformat() if post.created_at else None,
            "published_at": post.published_at.isoformat() if post.published_at else None,
            "scheduled_for": post.scheduled_for.isoformat() if post.scheduled_for else None,
            "platform_post_id": post.platform_post_id or "",
            "file_name": file_name
        })

    return posts_list


@router.get("/{post_id}", response_model=PostDetailResponse)
async def get_post(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Get a specific post with full state history."""
    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("user_id")
    
    post = await db.get(Post, uuid.UUID(post_id))
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Enforce tenant isolation
    if str(post.tenant_id) != tenant_id:
        raise HTTPException(status_code=403, detail="Access denied: Post belongs to different tenant")
    
    # Get state history
    query = select(PostStateEvent).where(PostStateEvent.post_id == post.id).order_by(PostStateEvent.transitioned_at.desc())
    result = await db.execute(query)
    states = result.scalars().all()
    
    state_history = [
        {
            "from_state": state.from_state,
            "to_state": state.to_state,
            "transitioned_at": state.transitioned_at,
            "note": state.note,
        }
        for state in states
    ]
    # Note: audit log skipped here — audit_logs schema mismatch causes 500

    file_name = ""
    if post.file_id:
        file_rec = await db.get(File, post.file_id)
        if file_rec:
            file_name = file_rec.file_name

    current_status = states[0].to_state if states else "draft"
    return PostDetailResponse(
        post=PostResponse(
            id=str(post.id),
            tenant_id=str(post.tenant_id),
            file_id=str(post.file_id) if post.file_id else "",
            job_id=str(post.job_id) if post.job_id else "",
            platform=post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
            variant_number=post.variant_number,
            content=post.content,
            hashtags=post.hashtags or [],
            suggested_time=post.suggested_time.isoformat() if post.suggested_time else None,
            status=current_status,
            current_state=current_status,
            platform_post_id=post.platform_post_id or "",
            character_count=len(post.content),
            created_at=post.created_at.isoformat() if post.created_at else None,
            generated_at=post.created_at.isoformat() if post.created_at else None,
            published_at=post.published_at.isoformat() if post.published_at else None,
            scheduled_for=post.scheduled_for.isoformat() if post.scheduled_for else None,
            file_name=file_name
        ),
        state_history=state_history,
    )


@router.patch("/{post_id}/approve")
async def approve_post(
    post_id: str,
    body: ApprovePostBody,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Approve a post and trigger publishing via n8n.
    
    Flow:
    1. Validate post exists and is pending_review
    2. Update state to approved then scheduled
    3. Call n8n webhook to publish
    4. Return success with publishing status
    """
    from services.n8n_publisher import n8n_publisher
    from database.models import PostStateEvent
    
    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("sub")
    
    # Get the post
    result = await db.execute(
        select(Post).where(
            Post.id == uuid.UUID(post_id),
            Post.tenant_id == uuid.UUID(tenant_id)
        )
    )
    post = result.scalar_one_or_none()
    
    if not post:
        raise HTTPException(
            status_code=404,
            detail="Post not found"
        )
    
    # Get current state
    state_result = await db.execute(
        select(PostStateEvent)
        .where(PostStateEvent.post_id == uuid.UUID(post_id))
        .order_by(PostStateEvent.transitioned_at.desc())
        .limit(1)
    )
    current_state = state_result.scalar_one_or_none()
    
    if not current_state or current_state.to_state != "pending_review":
        raise HTTPException(
            status_code=400,
            detail=f"Post must be in pending_review state. Current: {current_state.to_state if current_state else 'unknown'}"
        )
        # Transition to approved
    db.add(PostStateEvent(
        id=uuid.uuid4(),
        post_id=post.id,
        tenant_id=post.tenant_id,
        from_state="pending_review",
        to_state="approved",
        transitioned_by=uuid.UUID(user_id) if user_id else None,
        note="Approved by reviewer",
        transitioned_at=datetime.utcnow()
    ))
    await db.flush()
    
    sched_time = body.scheduled_for
    if sched_time.tzinfo is not None:
        sched_time = sched_time.replace(tzinfo=None)
        
    is_future_schedule = sched_time > datetime.utcnow()
    current_state_str = "approved"
    publish_result = {}
    
    if is_future_schedule:
        post.scheduled_for = sched_time
        db.add(PostStateEvent(
            id=uuid.uuid4(),
            post_id=post.id,
            tenant_id=post.tenant_id,
            from_state="approved",
            to_state="scheduled",
            transitioned_by=uuid.UUID(user_id) if user_id else None,
            note=f"Scheduled for {sched_time}",
            transitioned_at=datetime.utcnow()
        ))
        await db.commit()
        
        # Send to n8n for publishing (since it's scheduled)
        drive_file_id = None
        file_name = None
        file_type = None
        
        if post.file_id:
            try:
                file_result = await db.execute(
                    select(File).where(File.id == post.file_id)
                )
                file_rec = file_result.scalar_one_or_none()
                if file_rec:
                    drive_file_id = file_rec.drive_file_id
                    file_name = file_rec.file_name
                    file_type = file_rec.file_type
            except Exception:
                pass

        publish_result = await n8n_publisher.publish_post(
            post_id=str(post.id),
            platform=post.platform,
            content=post.content,
            tenant_id=tenant_id,
            scheduled_for=sched_time.isoformat(),
            hashtags=post.hashtags or [],
            drive_file_id=drive_file_id,
            file_name=file_name,
            file_type=file_type,
        )
        
        current_state_str = "scheduled"
        if publish_result.get("success") and publish_result.get("platform_post_id"):
            post.platform_post_id = publish_result.get("platform_post_id")
            post.published_at = datetime.utcnow()
            db.add(PostStateEvent(
                id=uuid.uuid4(),
                post_id=post.id,
                tenant_id=post.tenant_id,
                from_state="scheduled",
                to_state="published",
                transitioned_by=uuid.UUID(user_id) if user_id else None,
                note=f"Published successfully via fallback direct publish. Platform ID: {post.platform_post_id}",
                transitioned_at=datetime.utcnow()
            ))
            await db.commit()
            current_state_str = "published"
    else:
        # Just commit the approved state change without scheduling or publishing
        await db.commit()
        
    return {
        "success": True,
        "post_id": str(post.id),
        "platform": post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
        "previous_state": "pending_review",
        "current_state": current_state_str,
        "scheduled_for": sched_time.isoformat(),
        "publishing": publish_result,
        "message": f"Post state updated to {current_state_str}"
    }


@router.post("/{post_id}/publish-direct")
async def publish_direct(
    post_id: str,
    body: PublishDirectBody,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Directly publish an approved (or pending) post to LinkedIn.
    Bypasses n8n for immediate synchronous publishing.
    Supports editing the content before publishing.
    Supports Image / Video / Document media from Google Drive.
    """
    from integrations.linkedin import linkedin_publisher
    from integrations.twitter import twitter_publisher
    from integrations.facebook import facebook_publisher
    from services.drive_downloader import download_drive_file, get_media_type, cleanup_file

    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("user_id") or current_user.get("sub")

    try:
        post_uuid = uuid.UUID(str(post_id))
        tenant_uuid = uuid.UUID(str(tenant_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid post or tenant ID")

    # Load the post
    result = await db.execute(
        select(Post).where(
            and_(
                Post.id == post_uuid,
                Post.tenant_id == tenant_uuid,
            )
        )
    )
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    # Determine current state
    state_result = await db.execute(
        select(PostStateEvent)
        .where(PostStateEvent.post_id == post_uuid)
        .order_by(PostStateEvent.transitioned_at.desc())
        .limit(1)
    )
    latest = state_result.scalar_one_or_none()
    current_state = latest.to_state if latest else "draft"

    user_uuid: Optional[uuid.UUID] = None
    if user_id:
        try:
            user_uuid = uuid.UUID(str(user_id))
        except (ValueError, AttributeError):
            pass

    # Use edited content if provided, otherwise use stored content
    content = (body.edited_content or "").strip() or post.content

    now = datetime.utcnow()

    # Transition pending_review → approved if needed
    if str(current_state) == "pending_review":
        db.add(PostStateEvent(
            id=uuid.uuid4(),
            post_id=post_uuid,
            tenant_id=tenant_uuid,
            from_state="pending_review",
            to_state="approved",
            transitioned_by=user_uuid,
            note="Auto-approved via direct publish",
            transitioned_at=now,
        ))
        await db.commit()
        current_state = "approved"

    # ── Fetch file record & download for media publishing ────────────────────
    temp_file_path: Optional[str] = None
    media_type_to_publish = "none"
    file_rec = None

    if post.file_id:
        try:
            file_result = await db.execute(
                select(File).where(File.id == post.file_id)
            )
            file_rec = file_result.scalar_one_or_none()
        except Exception:
            file_rec = None

    if file_rec and file_rec.drive_file_id:
        # Prefer saved mime_type; fall back to extension-based guess
        mime = file_rec.mime_type or ""
        if not mime:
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
                "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            }
            mime = ext_to_mime.get((file_rec.file_type or "").lower(), "application/octet-stream")

        media_type_to_publish = get_media_type(mime)

        if media_type_to_publish != "none":
            import logging as _logging
            _log = _logging.getLogger(__name__)
            _log.info(
                f"publish-direct: downloading '{file_rec.file_name}' "
                f"({mime}) for {media_type_to_publish} post"
            )
            temp_file_path, _ = await download_drive_file(
                drive_file_id=file_rec.drive_file_id,
                file_name=file_rec.file_name,
                mime_type=mime,
            )

            if not temp_file_path:
                _log.warning(
                    f"Drive download failed for '{file_rec.file_name}' — "
                    "posting text only"
                )
                # For oversized videos, add a note in the post body
                if media_type_to_publish == "video":
                    content = content + "\n\n[Video available on our Google Drive]"
                media_type_to_publish = "none"

    # ── Call the platform publisher ───────────────────────────────────────────
    platform_str = post.platform.value if hasattr(post.platform, "value") else str(post.platform)

    try:
        if platform_str == "linkedin":
            publish_result = await linkedin_publisher.publish(
                content=content,
                media_path=temp_file_path,
            )
        elif platform_str == "twitter":
            publish_result = await twitter_publisher.publish(
                content=content,
                media_path=temp_file_path,
            )
        elif platform_str == "facebook":
            publish_result = await facebook_publisher.publish(
                content=content,
                media_path=temp_file_path,
            )
        else:
            publish_result = {
                "success": False,
                "error": (
                    f"Direct publish is not yet supported for {platform_str}. "
                    "Use the n8n workflow instead."
                ),
                "platform": platform_str,
            }
    finally:
        # Always clean up temp file
        if temp_file_path:
            await cleanup_file(temp_file_path)

    # ── Persist result ────────────────────────────────────────────────────────
    if publish_result.get("success"):
        post.platform_post_id = publish_result.get("platform_post_id", "")
        post.published_at = datetime.utcnow()
        post.media_type = media_type_to_publish
        # Apply edited content if it differs
        if body.edited_content and body.edited_content.strip():
            post.content = body.edited_content.strip()

        db.add(PostStateEvent(
            id=uuid.uuid4(),
            post_id=post_uuid,
            tenant_id=tenant_uuid,
            from_state=str(current_state),
            to_state="published",
            transitioned_by=user_uuid,
            note=(
                f"Published to {platform_str} with {media_type_to_publish}. "
                f"Post ID: {publish_result.get('platform_post_id', '')}"
            ),
            transitioned_at=datetime.utcnow(),
        ))

        db.add(AuditLog(
            id=uuid.uuid4(),
            tenant_id=tenant_uuid,
            user_id=user_uuid,
            action=f"post_published_{platform_str}",
            resource_type="post",
            resource_id=post_uuid,
            entity_type="post",
            entity_id=post_uuid,
            details={
                "platform_post_id": publish_result.get("platform_post_id"),
                "post_url": publish_result.get("post_url"),
                "media_type": media_type_to_publish,
                "published_at": datetime.utcnow().isoformat(),
            },
        ))

        await db.commit()

    return {
        "success": publish_result.get("success", False),
        "post_id": str(post.id),
        "platform": platform_str,
        "media_type": media_type_to_publish,
        "had_media": temp_file_path is not None and publish_result.get("success", False),
        "platform_post_id": publish_result.get("platform_post_id"),
        "post_url": publish_result.get("post_url"),
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "error": publish_result.get("error"),
        "state": "published" if publish_result.get("success") else str(current_state),
        "message": (
            f"Post published to {platform_str} with {media_type_to_publish}!"
            if publish_result.get("success")
            else publish_result.get("error", "Publishing failed")
        ),
    }



@router.patch("/{post_id}/reject")
async def reject_post(
    post_id: str,
    reject_data: PostRejectRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Reject a post."""
    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("sub") or current_user.get("user_id")
    user_role = current_user.get("role")

    # Allow any authenticated tenant user to reject posts
    # (admin, content_manager, reviewer, analyst — all can reject)
    ALLOWED_ROLES = ["reviewer", "admin", "content_manager", "analyst", "compliance", "read_only"]
    if user_role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail="Insufficient permissions to reject posts")

    result = await db.execute(
        select(Post).where(
            Post.id == uuid.UUID(post_id),
            Post.tenant_id == uuid.UUID(tenant_id)
        )
    )
    post = result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    # Get latest state
    state_result = await db.execute(
        select(PostStateEvent)
        .where(PostStateEvent.post_id == uuid.UUID(post_id))
        .order_by(PostStateEvent.transitioned_at.desc())
        .limit(1)
    )
    current_state = state_result.scalar_one_or_none()

    if not current_state or current_state.to_state != "pending_review":
        current_str = current_state.to_state if current_state else "unknown"
        raise HTTPException(
            status_code=400,
            detail=f"Cannot reject post in {current_str} state. Post must be in pending_review state.",
        )

    # Transition: pending_review -> rejected
    db.add(PostStateEvent(
        id=uuid.uuid4(),
        post_id=post.id,
        tenant_id=post.tenant_id,
        from_state="pending_review",
        to_state="rejected",
        transitioned_by=uuid.UUID(user_id) if user_id else None,
        note=reject_data.reason,
        transitioned_at=datetime.utcnow(),
    ))

    # Log audit
    create_audit_log(
        db,
        uuid.UUID(user_id),
        uuid.UUID(tenant_id),
        "reject_post",
        "Post",
        post.id,
        {"reason": reject_data.reason},
    )

    await db.commit()

    # Send notification
    send_notification(
        tenant_id,
        f"Post rejected: {reject_data.reason}",
        "post_rejected",
    )

    return {
        "success": True,
        "post_id": str(post.id),
        "current_state": "rejected",
        "reason": reject_data.reason
    }


@router.patch("/{post_id}/revise")
async def request_revision(
    post_id: str,
    revise_data: PostReviseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Request revision for a rejected post."""
    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("sub") or current_user.get("user_id")
    user_role = current_user.get("role")

    # Check role
    if user_role not in ["reviewer", "admin"]:
        raise HTTPException(status_code=403, detail="Insufficient permissions: requires reviewer or admin role")

    result = await db.execute(
        select(Post).where(
            Post.id == uuid.UUID(post_id),
            Post.tenant_id == uuid.UUID(tenant_id)
        )
    )
    post = result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    # Get latest state
    state_result = await db.execute(
        select(PostStateEvent)
        .where(PostStateEvent.post_id == uuid.UUID(post_id))
        .order_by(PostStateEvent.transitioned_at.desc())
        .limit(1)
    )
    current_state = state_result.scalar_one_or_none()

    if not current_state or current_state.to_state != "rejected":
        current_str = current_state.to_state if current_state else "unknown"
        raise HTTPException(
            status_code=400,
            detail=f"Cannot request revision for post in {current_str} state. Post must be in rejected state.",
        )

    # Transition: rejected -> revision_requested -> pending_review
    db.add(PostStateEvent(
        id=uuid.uuid4(),
        post_id=post.id,
        tenant_id=post.tenant_id,
        from_state="rejected",
        to_state="revision_requested",
        transitioned_by=uuid.UUID(user_id) if user_id else None,
        note=revise_data.note,
        transitioned_at=datetime.utcnow(),
    ))
    db.add(PostStateEvent(
        id=uuid.uuid4(),
        post_id=post.id,
        tenant_id=post.tenant_id,
        from_state="revision_requested",
        to_state="pending_review",
        transitioned_by=uuid.UUID(user_id) if user_id else None,
        transitioned_at=datetime.utcnow(),
    ))

    # Log audit
    create_audit_log(
        db,
        uuid.UUID(user_id),
        uuid.UUID(tenant_id),
        "request_revision",
        "Post",
        post.id,
        {"note": revise_data.note},
    )

    await db.commit()

    # Send notification
    send_notification(
        tenant_id,
        f"Revision requested for post: {revise_data.note}",
        "revision_requested",
    )

    return {
        "success": True,
        "post_id": str(post.id),
        "current_state": "pending_review",
        "note": revise_data.note
    }


@router.patch("/{post_id}/edit", response_model=PostResponse)
async def edit_post(
    post_id: str,
    edit_data: PostEditRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Edit post content."""
    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("user_id")
    user_role = current_user.get("role")
    
    # Check role
    if user_role not in ["reviewer", "content_manager", "admin"]:
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions: requires reviewer, content_manager, or admin role",
        )
    
    post = await db.get(Post, uuid.UUID(post_id))
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Enforce tenant isolation
    if str(post.tenant_id) != tenant_id:
        raise HTTPException(status_code=403, detail="Access denied: Post belongs to different tenant")
    
    # Store old content for audit
    old_content = post.content
    
    # Update post content
    post.content = edit_data.content
    post.updated_at = datetime.utcnow()
    
    # Log audit with old and new content
    create_audit_log(
        db,
        uuid.UUID(user_id),
        uuid.UUID(tenant_id),
        "edit_post",
        "Post",
        post.id,
        {"old_content": old_content, "new_content": edit_data.content},
    )
    
    await db.commit()
    await db.refresh(post)
    
    return PostResponse(
        id=str(post.id),
        tenant_id=str(post.tenant_id),
        file_id=str(post.file_id) if post.file_id else "",
        job_id=str(post.job_id) if post.job_id else "",
        platform=post.platform.value if hasattr(post.platform, 'value') else str(post.platform),
        variant_number=post.variant_number,
        content=post.content,
        hashtags=post.hashtags or [],
        suggested_time=post.suggested_time.isoformat() if post.suggested_time else None,
        status="draft",
        character_count=len(post.content),
        created_at=post.created_at.isoformat() if post.created_at else None,
        generated_at=post.created_at.isoformat() if post.created_at else None,
        published_at=post.published_at.isoformat() if post.published_at else None,
        scheduled_for=post.scheduled_for.isoformat() if post.scheduled_for else None,
    )


@router.post("/generate")
async def generate_posts_from_content(
    body: GeneratePostsBody,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    from agents.social_media_agent.generator import social_media_generator

    tenant_id = current_user.get("tenant_id")
    if not tenant_id:
        raise HTTPException(
            status_code=400,
            detail="tenant_id not found in token"
        )

    if len(body.content.strip()) < 50:
        raise HTTPException(
            status_code=422,
            detail="Content must be at least 50 characters"
        )

    try:
        tenant_result = await db.execute(
            select(Tenant).where(
                Tenant.id == uuid.UUID(str(tenant_id))
            )
        )
        tenant = tenant_result.scalar_one_or_none()
        hospital_name = (
            tenant.name if tenant
            else body.hospital_name or "Our Hospital"
        )

        platforms = body.platforms or [
            "linkedin", "instagram",
            "facebook", "twitter"
        ]
        variants = min(body.variants_per_platform or 3, 3)

        generation_result = await (
            social_media_generator.generate_all_platforms(
                extracted_text=body.content,
                summary=body.content[:500],
                topic_tags=body.topic_tags or ["healthcare"],
                content_type=body.content_type or "medical_awareness",
                hospital_name=hospital_name,
                variants_per_platform=variants
            )
        )

        created_posts = []
        for generated_post in generation_result.posts:
            if generated_post.platform not in platforms:
                continue

            post_id = uuid.uuid4()

            suggested_dt = datetime.fromisoformat(
                generated_post.suggested_time
            )

            post = Post(
                id=post_id,
                tenant_id=uuid.UUID(str(tenant_id)),
                platform=generated_post.platform,
                variant_number=generated_post.variant_number,
                content=generated_post.content,
                hashtags=generated_post.hashtags,
                suggested_time=suggested_dt,
                idempotency_key=str(uuid.uuid4()),
                schema_version="1.0"
            )
            db.add(post)
            await db.flush()

            db.add(PostStateEvent(
                id=uuid.uuid4(),
                post_id=post_id,
                tenant_id=uuid.UUID(str(tenant_id)),
                from_state=None,
                to_state="draft",
                transitioned_at=datetime.utcnow()
            ))

            db.add(PostStateEvent(
                id=uuid.uuid4(),
                post_id=post_id,
                tenant_id=uuid.UUID(str(tenant_id)),
                from_state="draft",
                to_state="pending_review",
                transitioned_at=datetime.utcnow()
            ))

            created_posts.append({
                "id": str(post_id),
                "platform": generated_post.platform,
                "variant_number": generated_post.variant_number,
                "content": generated_post.content,
                "hashtags": generated_post.hashtags,
                "suggested_time": generated_post.suggested_time,
                "character_count": generated_post.character_count
            })

        await db.commit()

        return {
            "success": True,
            "posts_generated": len(created_posts),
            "model_used": generation_result.model_used,
            "platforms": list(set(
                p["platform"] for p in created_posts
            )),
            "message": f"Generated {len(created_posts)} posts successfully. They are ready for review in Approvals.",
            "posts": created_posts
        }

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Generation failed: {str(e)}"
        )
