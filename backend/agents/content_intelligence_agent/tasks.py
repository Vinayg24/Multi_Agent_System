from celery import shared_task
import asyncio
import uuid
import logging
import tempfile
import os
import httpx
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select
from config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def run_async(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@shared_task(
    bind=True,
    name="content_intelligence.process_file",
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=500,
    time_limit=600,
    queue="content_intelligence_jobs"
)
def process_content_file(self, job_message: dict):
    logger.info(f"Starting content processing: {job_message.get('job_id')}")
    return run_async(_process_content_async(self, job_message))


async def _process_content_async(task, job_message: dict):
    from agents.content_intelligence_agent.processor import content_processor
    from agents.content_intelligence_agent.phi_scanner import PHIScanner, PHIDetectedError
    from agents.social_media_agent.generator import social_media_generator
    from database.models import File, Job, Post, PostStateEvent, Tenant

    engine = create_async_engine(settings.DATABASE_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    job_id = job_message.get("job_id")
    file_id = job_message.get("file_id")
    tenant_id = job_message.get("tenant_id")
    file_name = job_message.get("file_name", "unknown.pdf")
    file_type = job_message.get("file_type", "pdf")
    download_url = job_message.get("drive_download_url", "")
    drive_file_id = job_message.get("drive_file_id", "")
    is_real_drive_file = job_message.get("is_real_drive_file", False)
    mime_type = job_message.get("mime_type", "")

    temp_file_path = None

    try:
        async with Session() as db:
            result = await db.execute(
                select(Job).where(Job.id == uuid.UUID(job_id))
            )
            job = result.scalar_one_or_none()
            if job:
                job.status = "running"
                job.started_at = datetime.utcnow()
                await db.commit()

            tenant_result = await db.execute(
                select(Tenant).where(Tenant.id == uuid.UUID(tenant_id))
            )
            tenant = tenant_result.scalar_one_or_none()
            hospital_name = tenant.name if tenant else "Our Hospital"

        temp_dir = tempfile.gettempdir()
        temp_file_path = os.path.join(temp_dir, f"{job_id}_{file_name}")

        if is_real_drive_file and drive_file_id:
            # ── Download or export from real Google Drive ──────────────────
            logger.info(f"Downloading real Drive file: {file_name} (id={drive_file_id})")
            from integrations.google_drive import download_file_from_drive
            temp_file_path, file_type = await asyncio.to_thread(
                download_file_from_drive,
                drive_file_id,
                file_name,
                mime_type,
                tempfile.gettempdir(),
            )
            logger.info(f"Downloaded real Drive file to {temp_file_path} as {file_type}")
            raw_text = None  # will be extracted below
            extraction_error = None
        elif download_url and download_url.startswith("http"):
            # ── Legacy: download from explicit URL ─────────────────────────
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(download_url)
                with open(temp_file_path, "wb") as f:
                    f.write(response.content)
            raw_text = None
            extraction_error = None
        else:
            # ── Mock file: write text content to disk ──────────────────────
            mock_content = job_message.get("mock_content")
            with open(temp_file_path, "w", encoding="utf-8") as f:
                if mock_content:
                    f.write(mock_content)
                else:
                    f.write(f"Demo content for {file_name}")

        # Extract raw text
        if raw_text is None:
            if is_real_drive_file or (download_url and download_url.startswith("http")):
                try:
                    raw_text = await content_processor.extract_raw_text(
                        file_path=temp_file_path,
                        file_type=file_type,
                        file_name=file_name
                    )
                    extraction_error = None
                except Exception as e:
                    logger.warning(f"Text extraction warning: {str(e)}")
                    raw_text = ""
                    extraction_error = str(e)
            else:
                raw_text = job_message.get("mock_content") or f"Demo content for {file_name}"
                extraction_error = None

        # Run PHI Scanner on raw text BEFORE any LLM enrichment calls.
        # PHIScanner.scan() raises PHIDetectedError if PHI is found; returns
        # PHIScanResult (phi_detected=False) if the content is clean.
        try:
            phi_scanner = PHIScanner()
            phi_scanner.scan(
                raw_text or f"Healthcare content from {file_name}",
                tenant_id
            )
        except PHIDetectedError as phi_err:
            logger.warning(
                f"PHI detected in {file_name}: "
                f"{phi_err.phi_result.entities_found}"
            )
            async with Session() as db:
                file_result = await db.execute(
                    select(File).where(File.id == uuid.UUID(file_id))
                )
                file_obj = file_result.scalar_one_or_none()
                if file_obj:
                    file_obj.status = "phi_blocked"
                    file_obj.phi_detected = True

                job_result = await db.execute(
                    select(Job).where(Job.id == uuid.UUID(job_id))
                )
                job_obj = job_result.scalar_one_or_none()
                if job_obj:
                    job_obj.status = "failed"
                    job_obj.error_message = "PHI detected — content blocked"
                    job_obj.completed_at = datetime.utcnow()
                await db.commit()

            if temp_file_path and os.path.exists(temp_file_path):
                os.remove(temp_file_path)
            return {"status": "phi_blocked"}

        if extraction_error:
            raise ValueError(f"Could not extract meaningful text: {extraction_error}")

        # Now enrich the content using LLM calls (Groq/Gemini)
        summary, topic_tags, content_type = await content_processor.enrich_content(raw_text)

        from agents.content_intelligence_agent.processor import ProcessedContent
        processed = ProcessedContent(
            extracted_text=raw_text[:10000],
            summary=summary,
            topic_tags=topic_tags,
            content_type=content_type,
            word_count=len(raw_text.split()),
            file_type=file_type
        )

        text_to_use = processed.extracted_text or f"Healthcare update from {hospital_name}: {file_name}"
        summary_to_use = processed.summary or f"New healthcare content from {hospital_name}"
        tags_to_use = processed.topic_tags or ["healthcare", "hospital", "medical"]

        logger.info(f"Generating social media posts for {file_name}")
        generation_result = await social_media_generator.generate_all_platforms(
            extracted_text=text_to_use,
            summary=summary_to_use,
            topic_tags=tags_to_use,
            content_type=processed.content_type or "medical_awareness",
            hospital_name=hospital_name,
            variants_per_platform=3
        )

        async with Session() as db:
            posts_created = 0
            for generated_post in generation_result.posts:
                post_id = uuid.uuid4()

                post = Post(
                    id=post_id,
                    tenant_id=uuid.UUID(tenant_id),
                    file_id=uuid.UUID(file_id),
                    job_id=uuid.UUID(job_id),
                    platform=generated_post.platform,
                    variant_number=generated_post.variant_number,
                    content=generated_post.content,
                    hashtags=generated_post.hashtags,
                    suggested_time=datetime.fromisoformat(generated_post.suggested_time),
                    idempotency_key=str(uuid.uuid4()),
                    schema_version="1.0"
                )
                db.add(post)
                await db.flush()

                db.add(PostStateEvent(
                    id=uuid.uuid4(),
                    post_id=post_id,
                    tenant_id=uuid.UUID(tenant_id),
                    from_state=None,
                    to_state="draft",
                    transitioned_at=datetime.utcnow()
                ))
                db.add(PostStateEvent(
                    id=uuid.uuid4(),
                    post_id=post_id,
                    tenant_id=uuid.UUID(tenant_id),
                    from_state="draft",
                    to_state="pending_review",
                    transitioned_at=datetime.utcnow()
                ))

                posts_created += 1

            file_result = await db.execute(
                select(File).where(File.id == uuid.UUID(file_id))
            )
            file_obj = file_result.scalar_one_or_none()
            if file_obj:
                file_obj.status = "processed"
                file_obj.processed_at = datetime.utcnow()

            job_result = await db.execute(
                select(Job).where(Job.id == uuid.UUID(job_id))
            )
            job_obj = job_result.scalar_one_or_none()
            if job_obj:
                job_obj.status = "completed"
                job_obj.completed_at = datetime.utcnow()
                job_obj.result = {
                    "posts_created": posts_created,
                    "model_used": generation_result.model_used,
                    "tokens_used": generation_result.tokens_used
                }

            await db.commit()

            logger.info(
                f"Created {posts_created} posts for {file_name} "
                f"using {generation_result.model_used}"
            )

    except Exception as exc:
        logger.error(f"Task failed: {str(exc)}")
        try:
            async with Session() as db:
                job_result = await db.execute(
                    select(Job).where(Job.id == uuid.UUID(job_id))
                )
                job_obj = job_result.scalar_one_or_none()
                if job_obj:
                    job_obj.status = "failed"
                    job_obj.error_message = str(exc)
                    job_obj.completed_at = datetime.utcnow()
                await db.commit()
        except:
            pass

        raise task.retry(exc=exc, countdown=30 * (2 ** task.request.retries))

    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            os.remove(temp_file_path)
        await engine.dispose()

    return {
        "status": "completed",
        "job_id": job_id,
        "posts_created": generation_result.total_variants
    }
