import hashlib
import hmac
import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import get_settings
from database.models import Feedback, File, FileStatus, Job, JobStatus, JobType
from database.session import get_db
from ingestion.file_validator import FileValidator
from queues.celery_app import celery_app

settings = get_settings()
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

redis_client = Redis.from_url(settings.redis_nodes_list[0], decode_responses=True)
file_validator = FileValidator()


class DriveUploadWebhook(BaseModel):
    file_id: str
    file_name: str
    file_type: str
    file_size_bytes: int
    drive_path: str
    tenant_id: str
    mime_type: str


class FeedbackWebhook(BaseModel):
    source: str
    text: str
    tenant_id: str


def verify_n8n_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify HMAC-SHA256 signature from n8n webhook."""
    expected_signature = hmac.new(
        secret.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature, expected_signature)


@router.post("/drive-upload")
async def drive_upload_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Handle Google Drive upload webhook from n8n."""
    signature = request.headers.get("X-N8N-Signature")
    if not signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing signature header",
        )

    payload = await request.body()
    # Skip signature verification in development mode for demo
    if settings.APP_ENV != "development":
        if not verify_n8n_signature(payload, signature, settings.N8N_WEBHOOK_SECRET):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid signature",
            )
    else:
        # In development, accept any signature for demo purposes
        pass

    try:
        webhook_data = DriveUploadWebhook(**json.loads(payload))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid webhook payload: {exc}",
        )

    validation = file_validator.validate(
        file_name=webhook_data.file_name,
        file_type=webhook_data.file_type,
        file_size_bytes=webhook_data.file_size_bytes,
        mime_type=webhook_data.mime_type,
    )
    if not validation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": validation.error_code,
                "error_message": validation.error_message,
            },
        )

    idempotency_key = hashlib.sha256(
        f"{webhook_data.file_id}{webhook_data.tenant_id}".encode()
    ).hexdigest()

    redis_key = f"tenant:{webhook_data.tenant_id}:job:{idempotency_key}"
    existing_job = await redis_client.get(redis_key)
    if existing_job:
        return {"status": "already_processed", "idempotency_key": idempotency_key}

    await redis_client.setex(redis_key, 604800, "1")

    file_record = File(
        tenant_id=uuid.UUID(webhook_data.tenant_id),
        drive_file_id=webhook_data.file_id,
        file_name=webhook_data.file_name,
        file_type=validation.normalized_type,
        file_size_bytes=webhook_data.file_size_bytes,
        sha256_hash=idempotency_key,
        drive_path=webhook_data.drive_path,
        status=FileStatus.received,
        phi_detected=False,
        idempotency_key=idempotency_key,
        uploaded_at=datetime.utcnow(),
    )
    db.add(file_record)
    await db.flush()
    await db.refresh(file_record)

    trace_id = str(uuid.uuid4())

    job_record = Job(
        tenant_id=uuid.UUID(webhook_data.tenant_id),
        file_id=file_record.id,
        job_type=JobType.content_intelligence,
        status=JobStatus.queued,
        trace_id=trace_id,
        idempotency_key=idempotency_key,
        retry_count=0,
        payload={
            "file_id": str(file_record.id),
            "file_name": webhook_data.file_name,
            "file_type": validation.normalized_type,
            "file_size_bytes": webhook_data.file_size_bytes,
            "drive_path": webhook_data.drive_path,
            "mime_type": webhook_data.mime_type,
            "drive_file_id": webhook_data.file_id,
        },
        queued_at=datetime.utcnow(),
    )
    db.add(job_record)
    await db.flush()
    await db.refresh(job_record)

    await db.commit()

    job_message = {
        "job_id": str(job_record.id),
        "file_id": str(file_record.id),
        "tenant_id": webhook_data.tenant_id,
        "trace_id": trace_id,
        "drive_file_id": webhook_data.file_id,
        "file_name": webhook_data.file_name,
        "file_type": validation.normalized_type,
        "file_size_bytes": webhook_data.file_size_bytes,
        "drive_path": webhook_data.drive_path,
        "mime_type": webhook_data.mime_type,
    }

    celery_app.send_task(
        "content_intelligence.process_file",
        args=[job_message],
        queue="content_intelligence_jobs",
    )

    return {
        "status": "accepted",
        "job_id": str(job_record.id),
        "file_id": str(file_record.id),
        "trace_id": trace_id,
    }


@router.post("/feedback")
async def feedback_webhook(
    webhook_data: FeedbackWebhook,
    db: AsyncSession = Depends(get_db),
):
    """Handle feedback webhook from external sources."""
    feedback_record = Feedback(
        tenant_id=uuid.UUID(webhook_data.tenant_id),
        source=webhook_data.source,
        original_text=webhook_data.text,
        sentiment="neutral",
        received_at=datetime.utcnow(),
    )
    db.add(feedback_record)
    await db.flush()
    await db.refresh(feedback_record)

    await db.commit()

    celery_app.send_task(
        "agents.feedback_agent.tasks.analyze_feedback",
        args=[
            str(feedback_record.id),
            webhook_data.tenant_id,
            webhook_data.source,
            webhook_data.text,
        ],
        queue="feedback_jobs",
    )

    return {"status": "accepted", "feedback_id": str(feedback_record.id)}
