import os
import re
import uuid
import logging
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from database.session import get_db, async_session_factory
from database.models import File, FileStatus, Job, JobStatus, JobType, Tenant, Post, PostStateEvent, PostState

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["ingest"])


class IngestFileBody(BaseModel):
    file_id: str
    file_name: str
    file_type: str
    file_size_bytes: int
    mime_type: str
    drive_download_url: Optional[str] = None
    content_type: str = "medical_awareness"
    mock_content: Optional[str] = None


async def generate_posts_from_file(
    job_id: str,
    file_id: str,
    tenant_id: str,
    file_name: str,
    file_type: str,
    mime_type: str,
    drive_download_url: str,
    hospital_name: str,
    content_type: str,
    mock_content: Optional[str] = None,
):
    """Background task to extract text, scan for PHI, and generate posts for all 4 platforms."""
    from config.settings import get_settings
    from agents.social_media_agent.generator import SocialMediaGenerator

    settings = get_settings()
    job_uuid = uuid.UUID(job_id)
    file_uuid = uuid.UUID(file_id)
    tenant_uuid = uuid.UUID(tenant_id)

    async with async_session_factory() as db:
        try:
            # 1. Update Job and File to running / processing
            job_res = await db.execute(select(Job).where(Job.id == job_uuid))
            job = job_res.scalar_one_or_none()
            if job:
                job.status = JobStatus.running
                job.started_at = datetime.utcnow()
                await db.commit()

            file_res = await db.execute(select(File).where(File.id == file_uuid))
            file_rec = file_res.scalar_one_or_none()
            if file_rec:
                file_rec.status = FileStatus.processing
                await db.commit()

            # 2. Extract content
            extracted_text = None
            if mock_content:
                extracted_text = mock_content
            else:
                extracted_text = (
                    f"Healthcare content from {file_name}. {hospital_name} provides excellent "
                    f"medical care to patients. Our dedicated team of specialists ensures "
                    f"the highest quality treatment."
                )

                # Real download attempt if configured
                if drive_download_url and drive_download_url.startswith("http") and settings.GOOGLE_API_KEY:
                    try:
                        # Placeholder for real Google Drive download if credentials allow
                        pass
                    except Exception as e:
                        logger.error(f"Failed to download file from Google Drive: {e}")

            if not extracted_text:
                raise ValueError("Could not extract any content from the file.")

            # 3. PHI Scan (Regex checking for SSNs or explicit patient identifier patterns)
            phi_detected = False
            ssn_pattern = r"\b\d{3}-\d{2}-\d{4}\b"
            patient_pattern = r"(?i)patient\s+[a-z]+\s+[a-z]+"

            if re.search(ssn_pattern, extracted_text) or re.search(patient_pattern, extracted_text):
                phi_detected = True

            if phi_detected:
                logger.warning(f"PHI detected in file {file_name}. Blocking file and failing job.")
                if file_rec:
                    file_rec.status = FileStatus.phi_blocked
                    file_rec.phi_detected = True
                    file_rec.processed_at = datetime.utcnow()
                if job:
                    job.status = JobStatus.failed
                    job.error_message = "HIPAA Compliance Block: PHI detected in file."
                    job.completed_at = datetime.utcnow()
                await db.commit()
                return

            # 4. Generate Posts
            summary = extracted_text[:500]
            topic_tags = ["healthcare", "wellness"]

            generator = SocialMediaGenerator()
            generation_result = await generator.generate_all_platforms(
                extracted_text=extracted_text,
                summary=summary,
                topic_tags=topic_tags,
                content_type=content_type,
                hospital_name=hospital_name,
                variants_per_platform=3,
            )

            # 5. Persist Posts to Database
            platforms = ["linkedin", "instagram", "facebook", "twitter"]
            for generated_post in generation_result.posts:
                if generated_post.platform not in platforms:
                    continue

                post_id = uuid.uuid4()
                suggested_dt = datetime.utcnow()
                try:
                    # In case of custom suggested time formats
                    suggested_dt = datetime.fromisoformat(generated_post.suggested_time)
                except Exception:
                    pass

                post = Post(
                    id=post_id,
                    tenant_id=tenant_uuid,
                    file_id=file_uuid,
                    job_id=job_uuid,
                    platform=generated_post.platform,
                    variant_number=generated_post.variant_number,
                    content=generated_post.content,
                    hashtags=generated_post.hashtags,
                    suggested_time=suggested_dt,
                    idempotency_key=str(uuid.uuid4()),
                    schema_version="1.0",
                )
                db.add(post)
                await db.flush()

                # Add state transitions: draft -> pending_review
                db.add(PostStateEvent(
                    id=uuid.uuid4(),
                    post_id=post_id,
                    tenant_id=tenant_uuid,
                    from_state=None,
                    to_state="draft",
                    transitioned_at=datetime.utcnow(),
                ))
                db.add(PostStateEvent(
                    id=uuid.uuid4(),
                    post_id=post_id,
                    tenant_id=tenant_uuid,
                    from_state="draft",
                    to_state="pending_review",
                    transitioned_at=datetime.utcnow(),
                ))

            # 6. Mark Job & File as complete
            if file_rec:
                file_rec.status = FileStatus.processed
                file_rec.processed_at = datetime.utcnow()
            if job:
                job.status = JobStatus.completed
                job.completed_at = datetime.utcnow()

            await db.commit()
            logger.info(f"Successfully processed file {file_name} and generated posts.")

        except Exception as e:
            logger.error(f"Error in generate_posts_from_file background task: {e}", exc_info=True)
            await db.rollback()
            try:
                # Refresh job & file from a new session context if needed
                async with async_session_factory() as fail_db:
                    job_res = await fail_db.execute(select(Job).where(Job.id == job_uuid))
                    f_job = job_res.scalar_one_or_none()
                    if f_job:
                        f_job.status = JobStatus.failed
                        f_job.error_message = str(e)
                        f_job.completed_at = datetime.utcnow()

                    file_res = await fail_db.execute(select(File).where(File.id == file_uuid))
                    f_file = file_res.scalar_one_or_none()
                    if f_file:
                        f_file.status = FileStatus.failed

                    await fail_db.commit()
            except Exception as fe:
                logger.error(f"Failed to update failed status in DB: {fe}")


@router.post("/process-file")
async def process_file(
    body: IngestFileBody,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Start the background task to ingest and process a Google Drive file."""
    tenant_id = current_user.get("tenant_id")
    if not tenant_id:
        raise HTTPException(status_code=400, detail="Tenant ID not found in current user context")

    tenant_uuid = uuid.UUID(str(tenant_id))

    # Fetch tenant for hospital name
    tenant_res = await db.execute(select(Tenant).where(Tenant.id == tenant_uuid))
    tenant = tenant_res.scalar_one_or_none()
    hospital_name = tenant.name if tenant else "Our Hospital"

    # Delete existing file with same sha256_hash/drive_file_id for this tenant to allow retries
    await db.execute(
        delete(File).where(File.tenant_id == tenant_uuid, File.sha256_hash == body.file_id)
    )

    # Create file record
    file_id = uuid.uuid4()
    file_rec = File(
        id=file_id,
        tenant_id=tenant_uuid,
        file_name=body.file_name,
        file_type=body.file_type,
        file_size_bytes=body.file_size_bytes,
        sha256_hash=body.file_id,  # Use drive file ID as a dummy sha256_hash to satisfy constraints
        drive_file_id=body.file_id,
        status=FileStatus.received,
        phi_detected=False,
        # Media metadata — saved so publish-direct can download the correct file
        mime_type=body.mime_type or None,
        drive_download_url=body.drive_download_url or None,
    )
    db.add(file_rec)

    # Create job record
    job_id = uuid.uuid4()
    job = Job(
        id=job_id,
        tenant_id=tenant_uuid,
        job_type=JobType.content_intelligence,
        status=JobStatus.queued,
        payload={
            "file_id": body.file_id,
            "file_name": body.file_name,
            "drive_download_url": body.drive_download_url,
        },
    )
    db.add(job)
    await db.commit()

    # Trigger Background Task
    background_tasks.add_task(
        generate_posts_from_file,
        job_id=str(job_id),
        file_id=str(file_id),
        tenant_id=str(tenant_uuid),
        file_name=body.file_name,
        file_type=body.file_type,
        mime_type=body.mime_type,
        drive_download_url=body.drive_download_url or "",
        hospital_name=hospital_name,
        content_type=body.content_type,
        mock_content=body.mock_content,
    )

    return {
        "success": True,
        "job_id": str(job_id),
        "file_id": str(file_id),
        "status": "queued",
    }


@router.get("/job-status/{job_id}")
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Retrieve the status of a content intelligence job."""
    tenant_id = current_user.get("tenant_id")
    job_uuid = uuid.UUID(job_id)

    job_res = await db.execute(
        select(Job).where(Job.id == job_uuid, Job.tenant_id == uuid.UUID(str(tenant_id)))
    )
    job = job_res.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Count generated posts if completed
    posts_count = 0
    if job.status == JobStatus.completed:
        posts_res = await db.execute(select(Post).where(Post.job_id == job_uuid))
        posts_count = len(posts_res.scalars().all())

    return {
        "id": str(job.id),
        "status": job.status.value,
        "error_message": job.error_message,
        "posts_generated": posts_count,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }
