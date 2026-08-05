import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum

from sqlalchemy import (
    ARRAY,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# Enums
class UserRole(str, PyEnum):
    admin = "admin"
    content_manager = "content_manager"
    reviewer = "reviewer"
    analyst = "analyst"
    read_only = "read_only"
    compliance = "compliance"


class FileStatus(str, PyEnum):
    received = "received"
    validating = "validating"
    phi_blocked = "phi_blocked"
    quarantined = "quarantined"
    processing = "processing"
    processed = "processed"
    failed = "failed"
    duplicate = "duplicate"


class JobType(str, PyEnum):
    content_intelligence = "content_intelligence"
    social_media_generation = "social_media_generation"
    feedback_analysis = "feedback_analysis"
    analytics_report = "analytics_report"


class JobStatus(str, PyEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    dead_lettered = "dead_lettered"


class Platform(str, PyEnum):
    linkedin = "linkedin"
    instagram = "instagram"
    facebook = "facebook"
    twitter = "twitter"


class PostState(str, PyEnum):
    draft = "draft"
    pending_review = "pending_review"
    approved = "approved"
    scheduled = "scheduled"
    published = "published"
    archived = "archived"
    rejected = "rejected"
    revision_requested = "revision_requested"


class Sentiment(str, PyEnum):
    positive = "positive"
    neutral = "neutral"
    negative = "negative"
    critical = "critical"


# Models
class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    hospital_code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    drive_folder_id: Mapped[str] = mapped_column(String(255), nullable=True)
    monthly_cost_cap: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("100.00")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    users = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    files = relationship("File", back_populates="tenant", cascade="all, delete-orphan")
    jobs = relationship("Job", back_populates="tenant", cascade="all, delete-orphan")
    posts = relationship("Post", back_populates="tenant", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="tenant", cascade="all, delete-orphan")
    phi_events = relationship(
        "PHIEvent", back_populates="tenant", cascade="all, delete-orphan"
    )
    cost_tracking = relationship(
        "CostTracking", back_populates="tenant", cascade="all, delete-orphan"
    )
    audit_logs = relationship(
        "AuditLog", back_populates="tenant", cascade="all, delete-orphan"
    )
    ai_recommendations = relationship(
        "AIRecommendation", back_populates="tenant", cascade="all, delete-orphan"
    )
    integrations = relationship(
        "TenantIntegration", back_populates="tenant", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Tenant(id={self.id}, name={self.name}, hospital_code={self.hospital_code})>"


class TenantIntegration(Base):
    __tablename__ = "tenant_integrations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[Platform] = mapped_column(Enum(Platform), nullable=False)
    access_token: Mapped[str] = mapped_column(String(500), nullable=False)
    refresh_token: Mapped[str] = mapped_column(String(500), nullable=True)
    page_id: Mapped[str] = mapped_column(String(255), nullable=True)
    account_id: Mapped[str] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="integrations")

    __table_args__ = (
        Index("ix_tenant_integrations_tenant_id", "tenant_id"),
        Index("ix_tenant_integrations_tenant_platform", "tenant_id", "platform", unique=True),
    )

    def __repr__(self) -> str:
        return f"<TenantIntegration(id={self.id}, platform={self.platform}, is_active={self.is_active})>"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="users")
    post_state_transitions = relationship(
        "PostStateEvent", back_populates="transitioned_by_user", foreign_keys="PostStateEvent.transitioned_by"
    )
    resolved_feedback = relationship(
        "Feedback", back_populates="resolved_by_user", foreign_keys="Feedback.resolved_by"
    )

    __table_args__ = (
        Index("ix_users_tenant_id", "tenant_id"),
        Index("ix_users_tenant_email", "tenant_id", "email", unique=True),
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email}, role={self.role})>"


class File(Base):
    __tablename__ = "files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    drive_file_id: Mapped[str] = mapped_column(String(255), nullable=True)
    file_name: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    drive_path: Mapped[str] = mapped_column(Text, nullable=True)
    status: Mapped[FileStatus] = mapped_column(Enum(FileStatus), nullable=False)
    phi_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # Media metadata — populated at ingest time from Google Drive
    mime_type: Mapped[str] = mapped_column(String(255), nullable=True)
    drive_download_url: Mapped[str] = mapped_column(Text, nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="files")
    jobs = relationship("Job", back_populates="file", cascade="all, delete-orphan")
    posts = relationship("Post", back_populates="file", cascade="all, delete-orphan")
    phi_events = relationship(
        "PHIEvent", back_populates="file", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_files_tenant_id", "tenant_id"),
        Index("ix_files_tenant_sha256", "tenant_id", "sha256_hash", unique=True),
    )

    def __repr__(self) -> str:
        return f"<File(id={self.id}, file_name={self.file_name}, status={self.status})>"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="SET NULL"), nullable=True
    )
    job_type: Mapped[JobType] = mapped_column(Enum(JobType), nullable=False)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), nullable=False)
    trace_id: Mapped[str] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=True)
    result: Mapped[dict] = mapped_column(JSON, nullable=True)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="jobs")
    file = relationship("File", back_populates="jobs")
    cost_tracking = relationship(
        "CostTracking", back_populates="job", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_jobs_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<Job(id={self.id}, job_type={self.job_type}, status={self.status})>"


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="SET NULL"), nullable=True
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    platform: Mapped[Platform] = mapped_column(Enum(Platform), nullable=False)
    variant_number: Mapped[int] = mapped_column(Integer, default=1)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=True)
    suggested_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    platform_post_id: Mapped[str] = mapped_column(String(255), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    # Media publishing fields — populated after publish
    media_type: Mapped[str] = mapped_column(String(20), nullable=True, default="none")
    media_asset_id: Mapped[str] = mapped_column(Text, nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="posts")
    file = relationship("File", back_populates="posts")
    job = relationship("Job")
    post_states = relationship(
        "PostStateEvent", back_populates="post", cascade="all, delete-orphan"
    )
    engagement_metrics = relationship(
        "PostEngagement", back_populates="post", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_posts_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<Post(id={self.id}, platform={self.platform}, variant={self.variant_number})>"


class PostStateEvent(Base):
    """Tracks state transitions for posts (audit trail of state changes)."""
    __tablename__ = "post_states"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    from_state: Mapped[str] = mapped_column(String(50), nullable=True)
    to_state: Mapped[PostState] = mapped_column(Enum(PostState), nullable=False)
    transitioned_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str] = mapped_column(Text, nullable=True)
    transitioned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    post = relationship("Post", back_populates="post_states")
    tenant = relationship("Tenant")
    transitioned_by_user = relationship(
        "User", back_populates="post_state_transitions", foreign_keys="PostStateEvent.transitioned_by"
    )

    __table_args__ = (Index("ix_post_states_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<PostStateEvent(id={self.id}, to_state={self.to_state})>"


class PostEngagement(Base):
    __tablename__ = "post_engagement"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[Platform] = mapped_column(Enum(Platform), nullable=False)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    engagement_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    post = relationship("Post", back_populates="engagement_metrics")
    tenant = relationship("Tenant")

    __table_args__ = (Index("ix_post_engagement_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<PostEngagement(id={self.id}, platform={self.platform}, likes={self.likes})>"


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)

    @property
    def feedback_text(self) -> str:
        return self.original_text

    @feedback_text.setter
    def feedback_text(self, value: str):
        self.original_text = value
    sentiment: Mapped[Sentiment] = mapped_column(Enum(Sentiment), nullable=False)
    sentiment_score: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=True)
    severity_score: Mapped[int] = mapped_column(Integer, nullable=True)
    is_escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    action_items: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    tenant = relationship("Tenant", back_populates="feedback")
    resolved_by_user = relationship(
        "User", back_populates="resolved_feedback", foreign_keys=[resolved_by]
    )

    __table_args__ = (Index("ix_feedback_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<Feedback(id={self.id}, sentiment={self.sentiment}, is_resolved={self.is_resolved})>"


class PHIEvent(Base):
    __tablename__ = "phi_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="CASCADE"), nullable=False
    )
    detected_entities: Mapped[dict] = mapped_column(JSON, nullable=True)
    detection_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=True)
    action_taken: Mapped[str] = mapped_column(String(50), default="quarantined")
    notified_users: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="phi_events")
    file = relationship("File", back_populates="phi_events")

    __table_args__ = (Index("ix_phi_events_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<PHIEvent(id={self.id}, action_taken={self.action_taken})>"


class CostTracking(Base):
    __tablename__ = "cost_tracking"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_used: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), default=Decimal("0"))
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="cost_tracking")
    job = relationship("Job", back_populates="cost_tracking")

    __table_args__ = (Index("ix_cost_tracking_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<CostTracking(id={self.id}, agent={self.agent_name}, cost_usd={self.cost_usd})>"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(100), default="unknown", server_default="unknown", nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=True)
    old_value: Mapped[dict] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict] = mapped_column(JSON, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str] = mapped_column(String(45), nullable=True)
    trace_id: Mapped[str] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="audit_logs")
    user = relationship("User")

    __table_args__ = (Index("ix_audit_logs_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action}, resource_type={self.resource_type})>"


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_topics: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=True)
    recommended_formats: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=True)
    based_on_posts: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID), nullable=True)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="ai_recommendations")

    __table_args__ = (Index("ix_ai_recommendations_tenant_id", "tenant_id"),)

    def __repr__(self) -> str:
        return f"<AIRecommendation(id={self.id}, applied={self.applied})>"


class SocialAccount(Base):
    """Stores OAuth tokens for social platform accounts connected per tenant."""
    __tablename__ = "social_accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "linkedin"
    access_token: Mapped[str] = mapped_column(String(2048), nullable=False)
    refresh_token: Mapped[str] = mapped_column(String(2048), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    platform_user_id: Mapped[str] = mapped_column(String(255), nullable=True)
    platform_user_name: Mapped[str] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("ix_social_accounts_tenant_id", "tenant_id"),
        Index("ix_social_accounts_tenant_platform", "tenant_id", "platform", unique=True),
    )

    def __repr__(self) -> str:
        return f"<SocialAccount(id={self.id}, platform={self.platform}, tenant_id={self.tenant_id})>"

