import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import (
    AuditLog,
    CostTracking,
    File,
    Job,
    JobStatus,
    PHIEvent,
    Tenant,
    User,
)
from database.session import get_db
from observability.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

router = APIRouter(prefix="/admin", tags=["admin"])


class TenantResponse(BaseModel):
    """Response model for tenant."""
    id: str
    name: str
    code: str
    is_active: bool
    created_at: datetime
    user_count: Optional[int] = None
    current_month_spend: Optional[float] = None
    monthly_cost_cap: Optional[float] = None


class CreateTenantRequest(BaseModel):
    """Request model for creating tenant."""
    name: str
    hospital_code: str
    drive_folder_id: str
    monthly_cost_cap: float
    admin_email: str
    admin_password: str


class CreateUserRequest(BaseModel):
    """Request model for creating user."""
    email: str
    password: str
    role: str


class UpdateCostCapRequest(BaseModel):
    """Request model for updating cost cap."""
    monthly_cost_cap: float


class UserResponse(BaseModel):
    """Response model for user."""
    id: str
    tenant_id: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class JobResponse(BaseModel):
    """Response model for job."""
    id: str
    tenant_id: str
    job_type: str
    status: str
    trace_id: Optional[str]
    error_message: Optional[str]
    queued_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class CostSummaryResponse(BaseModel):
    """Response model for cost summary."""
    tenant_id: str
    total_cost_usd: float
    total_tokens: int
    agent_breakdown: dict


@router.post("/tenants", response_model=dict)
async def create_tenant(
    request: CreateTenantRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new tenant.
    
    - Requires role: admin
    - Creates Tenant record
    - Creates ChromaDB collection: hospital_{tenant_id}
    - Creates admin User for the tenant
    - Returns: {tenant_id, tenant_name, admin_user_id}
    """
    # Create tenant
    tenant = Tenant(
        name=request.name,
        code=request.hospital_code,
        slug=request.hospital_code.lower().replace(" ", "-"),
        drive_folder_id=request.drive_folder_id,
        monthly_cost_cap=request.monthly_cost_cap,
        is_active=True,
    )
    db.add(tenant)
    await db.commit()
    await db.refresh(tenant)
    
    # Create ChromaDB collection
    try:
        embedder = ContentEmbedder()
        collection_name = f"hospital_{tenant.id}"
        embedder.create_collection(collection_name)
        logger.info(f"Created ChromaDB collection: {collection_name}")
    except Exception as e:
        logger.error(f"Failed to create ChromaDB collection: {e}")
        # Continue anyway, tenant is created
    
    # Create admin user
    admin_user = User(
        email=request.admin_email,
        name=f"Admin of {request.name}",
        tenant_id=tenant.id,
        role="admin",
        is_active=True,
    )
    # In production, hash the password
    admin_user.set_password(request.admin_password)
    db.add(admin_user)
    await db.commit()
    await db.refresh(admin_user)
    
    logger.info(
        f"Created tenant: {tenant.id}, name: {tenant.name}, admin: {admin_user.id}"
    )
    
    return {
        "tenant_id": str(tenant.id),
        "tenant_name": tenant.name,
        "admin_user_id": str(admin_user.id),
    }


@router.post("/tenants/{tenant_id}/users", response_model=dict)
async def create_tenant_user(
    tenant_id: str,
    request: CreateUserRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Create a user for a tenant.
    
    - Requires role: admin
    - Creates User record for the given tenant
    - Validates role is valid
    - Returns: {user_id, email, role}
    """
    # Validate tenant exists
    tenant = await db.get(Tenant, uuid.UUID(tenant_id))
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Validate role
    valid_roles = ["admin", "content_manager", "reviewer", "analyst"]
    if request.role not in valid_roles:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role. Must be one of: {valid_roles}",
        )
    
    # Check if user already exists
    existing_user = await db.execute(
        select(User).where(
            User.email == request.email,
            User.tenant_id == uuid.UUID(tenant_id),
        )
    )
    if existing_user.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="User already exists")
    
    # Create user
    user = User(
        email=request.email,
        name=request.email.split("@")[0].capitalize(),
        tenant_id=tenant.id,
        role=request.role,
        is_active=True,
    )
    user.set_password(request.admin_password)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    logger.info(f"Created user: {user.id}, email: {user.email}, role: {user.role}")
    
    return {
        "user_id": str(user.id),
        "email": user.email,
        "role": user.role,
    }


@router.patch("/tenants/{tenant_id}/cost-cap", response_model=TenantResponse)
async def update_tenant_cost_cap(
    tenant_id: str,
    request: UpdateCostCapRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Update tenant monthly cost cap.
    
    - Requires role: admin
    - Updates tenant monthly cap
    - Returns updated tenant
    """
    tenant = await db.get(Tenant, uuid.UUID(tenant_id))
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    tenant.monthly_cost_cap = request.monthly_cost_cap
    await db.commit()
    await db.refresh(tenant)
    
    logger.info(f"Updated cost cap for tenant {tenant_id}: {request.monthly_cost_cap}")
    
    return TenantResponse(
        id=str(tenant.id),
        name=tenant.name,
        code=tenant.code,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
        monthly_cost_cap=tenant.monthly_cost_cap,
    )


@router.get("/tenants", response_model=list[TenantResponse])
async def list_tenants(
    is_active: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    List all tenants.
    
    - Requires role: admin (super-admin sees all, tenant admin sees own only)
    - Returns all tenants with user count and current month spend
    """
    query = select(Tenant)
    
    if is_active is not None:
        query = query.where(Tenant.is_active == is_active)
    
    query = query.order_by(Tenant.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    tenants = result.scalars().all()
    
    # Get user count and current month spend for each tenant
    tenant_responses = []
    for tenant in tenants:
        # Count users
        user_count_result = await db.execute(
            select(func.count(User.id)).where(User.tenant_id == tenant.id)
        )
        user_count = user_count_result.scalar() or 0
        
        # Get current month spend
        current_month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        spend_result = await db.execute(
            select(func.sum(CostTracking.cost_usd)).where(
                CostTracking.tenant_id == tenant.id,
                CostTracking.created_at >= current_month_start,
            )
        )
        current_month_spend = spend_result.scalar() or 0.0
        
        tenant_responses.append(
            TenantResponse(
                id=str(tenant.id),
                name=tenant.name,
                code=tenant.code,
                is_active=tenant.is_active,
                created_at=tenant.created_at,
                user_count=user_count,
                current_month_spend=current_month_spend,
                monthly_cost_cap=tenant.monthly_cost_cap,
            )
        )
    
    return tenant_responses


@router.get("/tenants/{tenant_id}", response_model=TenantResponse)
async def get_tenant(tenant_id: str, db: AsyncSession = Depends(get_db)):
    """Get a specific tenant."""
    tenant = await db.get(Tenant, uuid.UUID(tenant_id))
    
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    return TenantResponse(
        id=str(tenant.id),
        name=tenant.name,
        code=tenant.code,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
    )


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    tenant_id: Optional[str] = None,
    role: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """List all users."""
    query = select(User)
    
    if tenant_id:
        query = query.where(User.tenant_id == uuid.UUID(tenant_id))
    
    if role:
        query = query.where(User.role == role)
    
    query = query.order_by(User.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    users = result.scalars().all()
    
    return [
        UserResponse(
            id=str(u.id),
            tenant_id=str(u.tenant_id),
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            created_at=u.created_at,
        )
        for u in users
    ]


@router.get("/jobs", response_model=list[dict])
async def list_jobs(
    tenant_id: Optional[str] = None,
    status: Optional[str] = None,
    queue_name: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """
    List all jobs with optional filters.
    
    - Requires role: admin
    - Query params: status, tenant_id, queue_name, limit
    - Returns jobs list including DLQ jobs
    - Shows: job_id, type, status, tenant, created_at, retry_count, error_message
    """
    query = select(Job)
    
    if tenant_id:
        query = query.where(Job.tenant_id == uuid.UUID(tenant_id))
    
    if status:
        query = query.where(Job.status == JobStatus(status))
    
    if queue_name:
        query = query.where(Job.queue_name == queue_name)
    
    query = query.order_by(Job.queued_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    jobs = result.scalars().all()
    
    return [
        {
            "job_id": str(j.id),
            "type": j.job_type.value,
            "status": j.status.value,
            "tenant_id": str(j.tenant_id),
            "queue_name": j.queue_name,
            "created_at": j.queued_at,
            "retry_count": j.retry_count,
            "error_message": j.error_message,
            "trace_id": j.trace_id,
        }
        for j in jobs
    ]


@router.post("/jobs/{job_id}/retry")
async def retry_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Retry a dead-lettered job.
    
    - Requires role: admin
    - Re-queues a dead-lettered job
    - Resets retry_count to 0
    """
    job = await db.get(Job, uuid.UUID(job_id))
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status != JobStatus.failed:
        raise HTTPException(
            status_code=400,
            detail=f"Job must be in failed status to retry. Current status: {job.status.value}",
        )
    
    # Reset job for retry
    job.status = JobStatus.queued
    job.retry_count = 0
    job.error_message = None
    job.queued_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(job)
    
    # Re-queue the job in Celery
    from queues.celery_app import celery_app
    
    try:
        celery_app.send_task(
            job.job_type.value,
            args=[str(job.file_id)],
            queue=job.queue_name,
        )
        logger.info(f"Retried job: {job_id}")
    except Exception as e:
        logger.error(f"Failed to retry job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retry job: {str(e)}")
    
    return {"job_id": str(job.id), "status": "queued", "message": "Job re-queued for retry"}


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    """Get a specific job."""
    job = await db.get(Job, uuid.UUID(job_id))
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return JobResponse(
        id=str(job.id),
        tenant_id=str(job.tenant_id),
        job_type=job.job_type.value,
        status=job.status.value,
        trace_id=job.trace_id,
        error_message=job.error_message,
        queued_at=job.queued_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


@router.get("/costs/{tenant_id}", response_model=CostSummaryResponse)
async def get_cost_summary(
    tenant_id: str,
    date_range_start: Optional[str] = None,
    date_range_end: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get cost summary for a tenant."""
    query = select(CostTracking).where(CostTracking.tenant_id == uuid.UUID(tenant_id))
    
    if date_range_start:
        start_date = datetime.fromisoformat(date_range_start)
        query = query.where(CostTracking.created_at >= start_date)
    
    if date_range_end:
        end_date = datetime.fromisoformat(date_range_end)
        query = query.where(CostTracking.created_at <= end_date)
    
    result = await db.execute(query)
    costs = result.scalars().all()
    
    # Aggregate costs
    total_cost = sum(c.cost_usd for c in costs)
    total_tokens = sum(c.tokens for c in costs)
    
    # Break down by agent
    agent_breakdown = {}
    for c in costs:
        if c.agent not in agent_breakdown:
            agent_breakdown[c.agent] = {"cost_usd": 0.0, "tokens": 0}
        agent_breakdown[c.agent]["cost_usd"] += c.cost_usd
        agent_breakdown[c.agent]["tokens"] += c.tokens
    
    return CostSummaryResponse(
        tenant_id=tenant_id,
        total_cost_usd=total_cost,
        total_tokens=total_tokens,
        agent_breakdown=agent_breakdown,
    )


@router.get("/phi-events", response_model=list[dict])
async def list_phi_events(
    tenant_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """List PHI detection events."""
    query = select(PHIEvent)
    
    if tenant_id:
        query = query.where(PHIEvent.tenant_id == uuid.UUID(tenant_id))
    
    query = query.order_by(PHIEvent.detected_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    events = result.scalars().all()
    
    return [
        {
            "id": str(e.id),
            "tenant_id": str(e.tenant_id),
            "file_id": str(e.file_id),
            "phi_types": e.phi_types,
            "confidence_score": e.confidence_score,
            "detected_at": e.detected_at,
        }
        for e in events
    ]


@router.get("/audit-logs", response_model=list[dict])
async def list_audit_logs(
    tenant_id: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """List audit logs."""
    query = select(AuditLog)
    
    if tenant_id:
        query = query.where(AuditLog.tenant_id == uuid.UUID(tenant_id))
    
    if action:
        query = query.where(AuditLog.action == action)
    
    query = query.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    
    result = await db.execute(query)
    logs = result.scalars().all()
    
    return [
        {
            "id": str(l.id),
            "tenant_id": str(l.tenant_id),
            "user_id": str(l.user_id) if l.user_id else None,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": str(l.resource_id) if l.resource_id else None,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.get("/system/health")
async def system_health(db: AsyncSession = Depends(get_db)):
    """
    Get system health status.
    
    - Requires role: admin
    - Returns: {postgres: ok/error, redis: ok/error, chromadb: ok/error, queue_depths: {}, active_tenants: count}
    """
    # Check PostgreSQL connection
    postgres_status = "ok"
    try:
        await db.execute(select(func.count()).select_from(Tenant))
    except Exception as e:
        postgres_status = f"error: {str(e)}"
    
    # Check Redis connection
    redis_status = "ok"
    try:
        from redis.asyncio import Redis
        redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
        await redis_client.ping()
        await redis_client.close()
    except Exception as e:
        redis_status = f"error: {str(e)}"
    
    # Check ChromaDB connection
    chromadb_status = "ok"
    try:
        from agents.content_intelligence_agent.embedder import ContentEmbedder
        # ContentEmbedder requires a tenant_id on init
        embedder = ContentEmbedder("health_check_tenant")
    except Exception as e:
        chromadb_status = f"error: {str(e)}"
    
    # Get queue depths
    queue_depths = {}
    try:
        from redis.asyncio import Redis
        redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
        
        # Get queue lengths for each queue
        queues = ["content_intelligence", "social_media", "feedback", "analytics"]
        for queue in queues:
            queue_key = f"celery:{queue}"
            queue_depth = await redis_client.llen(queue_key)
            queue_depths[queue] = queue_depth
        
        await redis_client.close()
    except Exception as e:
        queue_depths = {"error": str(e)}
    
    # Count active tenants
    tenants_result = await db.execute(
        select(func.count(Tenant.id)).where(Tenant.is_active == True)
    )
    active_tenants = tenants_result.scalar() or 0
    
    # Count active jobs
    active_jobs_result = await db.execute(
        select(func.count(Job.id)).where(Job.status == JobStatus.running)
    )
    active_jobs = active_jobs_result.scalar() or 0
    
    # Count queued jobs
    queued_jobs_result = await db.execute(
        select(func.count(Job.id)).where(Job.status == JobStatus.queued)
    )
    queued_jobs = queued_jobs_result.scalar() or 0
    
    # Count failed jobs (DLQ)
    failed_jobs_result = await db.execute(
        select(func.count(Job.id)).where(Job.status == JobStatus.failed)
    )
    failed_jobs = failed_jobs_result.scalar() or 0
    
    overall_status = "ok"
    if postgres_status != "ok" or redis_status != "ok" or chromadb_status != "ok":
        overall_status = "degraded"
    
    return {
        "status": overall_status,
        "postgres": postgres_status,
        "redis": redis_status,
        "chromadb": chromadb_status,
        "queue_depths": queue_depths,
        "active_tenants": active_tenants,
        "active_jobs": active_jobs,
        "queued_jobs": queued_jobs,
        "failed_jobs": failed_jobs,
        "timestamp": datetime.utcnow().isoformat(),
    }
