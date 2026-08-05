"""
Settings router — platform connection status and Google Drive configuration.

Endpoints
---------
GET  /api/v1/settings/integrations      Returns per-platform configured/connected state.
POST /api/v1/settings/platforms/test/{platform}  Live connectivity test for one platform.
POST /api/v1/settings/google-drive      Persist folder ID to .env and Tenant.drive_folder_id.
PATCH /api/v1/settings/google-drive     Alias for the POST (frontend uses PATCH).
"""

import os
import re
import uuid
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from config.settings import get_settings
from database.models import SocialAccount, Tenant, File, FileStatus, Job, JobStatus, JobType
from database.session import get_db
from queues.celery_app import celery_app

router = APIRouter(prefix="/settings", tags=["settings"])
settings = get_settings()


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _extract_folder_id(url_or_id: str) -> str:
    """Extract the raw folder ID from a Google Drive URL or return as-is."""
    patterns = [
        r"/folders/([a-zA-Z0-9_-]+)",
        r"id=([a-zA-Z0-9_-]+)",
        r"^([a-zA-Z0-9_-]+)$",
    ]
    for pattern in patterns:
        m = re.search(pattern, url_or_id)
        if m:
            return m.group(1)
    return url_or_id.strip()


def _update_env_file(key: str, value: str) -> bool:
    """
    Find the nearest .env file (current dir → parent dir) and update/add a key.
    Returns True if the file was written successfully.
    """
    candidates = [".env", "../.env", "../../.env"]
    env_path: Optional[str] = None
    for c in candidates:
        if os.path.exists(c):
            env_path = c
            break

    if env_path is None:
        return False

    with open(env_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    updated = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}\n")
            updated = True
        else:
            new_lines.append(line)

    if not updated:
        new_lines.append(f"\n{key}={value}\n")

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    return True


async def _check_linkedin(token: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                "https://api.linkedin.com/v2/userinfo",
                headers={"Authorization": f"Bearer {token}"},
            )
        if r.status_code == 200:
            return {"configured": True, "connected": True, "message": "LinkedIn connected"}
        if r.status_code == 401:
            return {"configured": True, "connected": False, "message": "LinkedIn token expired or invalid"}
        return {"configured": True, "connected": False, "message": f"LinkedIn API error ({r.status_code})"}
    except Exception as e:
        return {"configured": True, "connected": False, "message": f"LinkedIn unreachable: {str(e)[:80]}"}


async def _check_instagram(user_id: str, token: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                f"https://graph.facebook.com/v19.0/{user_id}",
                params={"access_token": token, "fields": "id,name"},
            )
        if r.status_code == 200:
            return {"configured": True, "connected": True, "message": "Instagram connected"}
        return {"configured": True, "connected": False, "message": f"Instagram API error ({r.status_code})"}
    except Exception as e:
        return {"configured": True, "connected": False, "message": f"Instagram unreachable: {str(e)[:80]}"}


async def _check_facebook(page_id: str, token: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                f"https://graph.facebook.com/v19.0/{page_id}",
                params={"access_token": token, "fields": "id,name"},
            )
        if r.status_code == 200:
            return {"configured": True, "connected": True, "message": "Facebook connected"}
        return {"configured": True, "connected": False, "message": f"Facebook API error ({r.status_code})"}
    except Exception as e:
        return {"configured": True, "connected": False, "message": f"Facebook unreachable: {str(e)[:80]}"}


async def _check_twitter(bearer: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(
                "https://api.twitter.com/2/users/me",
                headers={"Authorization": f"Bearer {bearer}"},
            )
        if r.status_code == 200:
            return {"configured": True, "connected": True, "message": "Twitter/X connected"}
        if r.status_code == 401:
            return {"configured": True, "connected": False, "message": "Twitter/X bearer token invalid"}
        return {"configured": True, "connected": False, "message": f"Twitter API error ({r.status_code})"}
    except Exception as e:
        return {"configured": True, "connected": False, "message": f"Twitter unreachable: {str(e)[:80]}"}


# ──────────────────────────────────────────────────────────────────────────────
# Per-platform status builder (sync — checks env only, no HTTP)
# ──────────────────────────────────────────────────────────────────────────────

def _is_real_token(token: Optional[str]) -> bool:
    if not token:
        return False
    t_str = str(token).strip().lower()
    return t_str != "" and "mock" not in t_str and t_str != "none"

def _platform_status_from_env() -> dict:
    """
    Build a lightweight status object from env credentials only.
    'connected' here means credentials are present (not live-tested).
    Live tests are done via POST /platforms/test/{platform}.
    """
    linkedin_ok = bool(settings.LINKEDIN_CLIENT_ID and _is_real_token(settings.LINKEDIN_ACCESS_TOKEN))
    instagram_ok = bool(settings.INSTAGRAM_USER_ID and _is_real_token(settings.INSTAGRAM_ACCESS_TOKEN))
    facebook_ok = bool(settings.FACEBOOK_PAGE_ID and (_is_real_token(settings.FACEBOOK_PAGE_ACCESS_TOKEN) or _is_real_token(settings.FACEBOOK_ACCESS_TOKEN)))
    twitter_ok = bool(settings.TWITTER_API_KEY and _is_real_token(settings.TWITTER_ACCESS_TOKEN))
    gdrive_ok = bool(settings.GOOGLE_DRIVE_FOLDER_ID and "mock" not in str(settings.GOOGLE_DRIVE_FOLDER_ID).lower())

    return {
        "linkedin": {
            "configured": linkedin_ok,
            "connected": linkedin_ok,
            "message": "Credentials present" if linkedin_ok else "Not configured",
        },
        "instagram": {
            "configured": instagram_ok,
            "connected": instagram_ok,
            "message": "Credentials present" if instagram_ok else "Not configured",
        },
        "facebook": {
            "configured": facebook_ok,
            "connected": facebook_ok,
            "message": "Credentials present" if facebook_ok else "Not configured",
        },
        "twitter": {
            "configured": twitter_ok,
            "connected": twitter_ok,
            "message": "Credentials present" if twitter_ok else "Not configured",
        },
        "google_drive": {
            "configured": gdrive_ok,
            "connected": gdrive_ok,
            "folder_id": settings.GOOGLE_DRIVE_FOLDER_ID or "",
            "folder_url": (
                f"https://drive.google.com/drive/folders/{settings.GOOGLE_DRIVE_FOLDER_ID}"
                if settings.GOOGLE_DRIVE_FOLDER_ID
                else ""
            ),
            "message": "Folder configured" if gdrive_ok else "Not configured",
        },
    }


# ──────────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/integrations")
@router.get("/platforms")
async def get_integrations_status(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Returns credential presence + LinkedIn OAuth database state.
    Used by the frontend settings page on load.
    """
    status = _platform_status_from_env()

    # Overlay real OAuth state for LinkedIn from SocialAccount table
    tenant_id = current_user.get("tenant_id")
    if tenant_id:
        try:
            t_uuid = uuid.UUID(str(tenant_id))
            result = await db.execute(
                select(SocialAccount).where(
                    SocialAccount.tenant_id == t_uuid,
                    SocialAccount.platform == "linkedin",
                )
            )
            account = result.scalar_one_or_none()
            if account and _is_real_token(account.access_token):
                status["linkedin"]["connected"] = True
                status["linkedin"]["account_name"] = account.platform_user_name
                status["linkedin"]["message"] = (
                    f"OAuth connected as {account.platform_user_name}"
                    if account.platform_user_name
                    else "OAuth connected"
                )
        except Exception:
            pass

    return status


@router.post("/platforms/test/{platform}")
async def test_platform_live(
    platform: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Perform a live API call to verify the platform credentials actually work.
    Returns { configured, connected, message }.
    """
    valid = ["linkedin", "instagram", "facebook", "twitter", "google_drive"]
    if platform not in valid:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {platform}")

    if platform == "linkedin":
        if not settings.LINKEDIN_ACCESS_TOKEN:
            return {"platform": platform, "configured": False, "connected": False, "message": "LinkedIn token not configured"}
        return {"platform": platform, **(await _check_linkedin(settings.LINKEDIN_ACCESS_TOKEN))}

    if platform == "instagram":
        if not settings.INSTAGRAM_USER_ID or not settings.INSTAGRAM_ACCESS_TOKEN:
            return {"platform": platform, "configured": False, "connected": False, "message": "Instagram credentials not configured"}
        return {"platform": platform, **(await _check_instagram(settings.INSTAGRAM_USER_ID, settings.INSTAGRAM_ACCESS_TOKEN))}

    if platform == "facebook":
        from integrations.facebook import facebook_publisher
        res = await facebook_publisher.test_connection()
        return {"platform": platform, **res}

    if platform == "twitter":
        from integrations.twitter import twitter_publisher
        res = await twitter_publisher.test_connection()
        return {"platform": platform, **res}

    if platform == "google_drive":
        if not settings.GOOGLE_DRIVE_FOLDER_ID:
            return {"platform": platform, "configured": False, "connected": False, "message": "Google Drive folder not configured"}
        return {
            "platform": platform,
            "configured": True,
            "connected": True,
            "folder_id": settings.GOOGLE_DRIVE_FOLDER_ID,
            "message": "Google Drive folder configured",
        }


# ──────────────────────────────────────────────────────────────────────────────
# Google Drive save endpoint (POST + PATCH both accepted)
# ──────────────────────────────────────────────────────────────────────────────

class GoogleDriveBody(BaseModel):
    folder_id: str = ""
    folder_url: str = ""


async def _save_drive(body: GoogleDriveBody, db: AsyncSession, current_user: dict) -> dict:
    """Shared logic used by both POST and PATCH."""
    # Determine the folder ID — prefer explicit folder_id, else extract from URL
    raw = body.folder_id.strip() or body.folder_url.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="folder_id or folder_url is required")

    folder_id = _extract_folder_id(raw)
    if not folder_id:
        raise HTTPException(status_code=400, detail="Could not extract a valid folder ID")

    # Persist to .env on disk
    env_written = False
    try:
        env_written = _update_env_file("GOOGLE_DRIVE_FOLDER_ID", folder_id)
    except Exception as e:
        # Don't fail the request if we can't write .env — DB save is still useful
        pass

    # Update the in-memory settings object so the running process sees the new value
    settings.GOOGLE_DRIVE_FOLDER_ID = folder_id

    # Persist to Tenant.drive_folder_id in the database
    tenant_id = current_user.get("tenant_id")
    if tenant_id:
        try:
            t_uuid = uuid.UUID(str(tenant_id))
            result = await db.execute(select(Tenant).where(Tenant.id == t_uuid))
            tenant = result.scalar_one_or_none()
            if tenant:
                tenant.drive_folder_id = folder_id
                await db.commit()
        except Exception:
            pass  # Non-fatal — env is the source of truth

    return {
        "success": True,
        "folder_id": folder_id,
        "folder_url": f"https://drive.google.com/drive/folders/{folder_id}",
        "env_updated": env_written,
        "message": (
            "Google Drive folder saved successfully. Restart the server to fully reload env."
            if env_written
            else "Google Drive folder saved to database. Could not update .env file."
        ),
    }


@router.post("/google-drive")
async def save_google_drive_post(
    body: GoogleDriveBody,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Save Google Drive folder (POST)."""
    return await _save_drive(body, db, current_user)


@router.patch("/google-drive")
async def save_google_drive_patch(
    body: GoogleDriveBody,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Save Google Drive folder (PATCH — used by existing frontend)."""
    return await _save_drive(body, db, current_user)


# ──────────────────────────────────────────────────────────────────────────────
# Google Drive Content Ingestion & Listing Endpoints
# ──────────────────────────────────────────────────────────────────────────────

MOCK_DRIVE_FILES = [
    {
        "id": "mock_file_recovery_tips_01",
        "name": "patient_recovery_tips.pdf",
        "mime_type": "application/pdf",
        "size_bytes": 102400,
        "modified_time": "2026-06-10T12:00:00Z",
        "description": "Educational tips for patient post-surgery recovery.",
        "content": "Patient post-surgery recovery tips: 1. Drink plenty of water. 2. Walk gently for 10 minutes a day. 3. Avoid lifting heavy objects. Follow doctors instructions for pain management."
    },
    {
        "id": "mock_file_compliance_02",
        "name": "hospital_compliance_audit_2026.docx",
        "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "size_bytes": 204800,
        "modified_time": "2026-06-12T15:30:00Z",
        "description": "General hospital compliance rules and policy updates.",
        "content": "Hospital compliance guidelines for 2026. All medical staff must complete quarterly ethics training. Patient files must be handled securely according to national data privacy standards."
    },
    {
        "id": "mock_file_phi_warning_03",
        "name": "emergency_contact_sheet.pdf",
        "mime_type": "application/pdf",
        "size_bytes": 75000,
        "modified_time": "2026-06-15T09:15:00Z",
        "description": "Emergency contact sheet with patient names and social security numbers (triggers PHI blocker!).",
        "content": "Emergency contact and patient roster: Patient John Doe, SSN: 000-12-3456, Phone: 555-0192, Diagnosis: Hypertension. Contact Relative Jane Doe at 555-0193."
    },
    {
        "id": "mock_file_newsletter_04",
        "name": "summer_newsletter.pdf",
        "mime_type": "application/pdf",
        "size_bytes": 150000,
        "modified_time": "2026-06-16T17:45:00Z",
        "description": "Summer health awareness campaign and hospital newsletter.",
        "content": "HelloHospital Summer Health Campaign! Protecting your skin from sunlight is crucial. Wear SPF 30+ sunscreen, drink electrolytes, and stay cool during peak hours. Free checkups this Friday."
    }
]


@router.get("/google-drive/files")
async def list_google_drive_files(
    current_user: dict = Depends(get_current_user)
):
    """
    List files from the real Google Drive folder using the service account.
    Falls back to mock files if credentials are not configured, so the UI
    remains functional during local development.

    Supports all file types: PDF, DOCX, XLSX, CSV, images, audio, and video.
    Google Workspace files (Docs, Sheets, Slides) are flagged for auto-export.
    """
    folder_id = settings.GOOGLE_DRIVE_FOLDER_ID

    if settings.GOOGLE_DRIVE_CREDENTIALS and folder_id:
        try:
            from integrations.google_drive import list_drive_files
            real_files = list_drive_files(folder_id)
            return {
                "folder_id": folder_id,
                "files": real_files,
                "source": "google_drive",
            }
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                f"Failed to list real Drive files, falling back to mock: {exc}"
            )

    return {
        "folder_id": folder_id or "Not Configured",
        "files": MOCK_DRIVE_FILES,
        "source": "mock",
    }


@router.post("/google-drive/files/{file_id}/ingest")
async def ingest_google_drive_file(
    file_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Trigger the content intelligence pipeline for a specific Google Drive file.

    Supports real Drive files (PDF, DOCX, XLSX, CSV, images, audio, video,
    Google Docs/Sheets/Slides) as well as the built-in mock files.
    Real files are downloaded (or exported) inside the Celery worker task.
    """
    import hashlib
    from integrations.google_drive import list_drive_files

    tenant_id = current_user.get("tenant_id")
    user_id = current_user.get("user_id") or current_user.get("sub")

    # ── 1. Resolve file metadata ────────────────────────────────────────────
    selected_file: dict | None = None
    is_real_drive_file = False

    # Check mock catalogue first
    for f in MOCK_DRIVE_FILES:
        if f["id"] == file_id:
            selected_file = f
            break

    # If not found in mock, try real Google Drive
    if not selected_file and settings.GOOGLE_DRIVE_CREDENTIALS:
        try:
            real_files = list_drive_files(settings.GOOGLE_DRIVE_FOLDER_ID)
            for f in real_files:
                if f["id"] == file_id:
                    selected_file = {
                        "id": f["id"],
                        "name": f["name"],
                        "mime_type": f["mime_type"],
                        "size_bytes": f["size_bytes"],
                        "content": None,  # will be downloaded by Celery worker
                    }
                    is_real_drive_file = True
                    break
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(f"Could not list Drive files: {exc}")

    if not selected_file:
        raise HTTPException(
            status_code=404,
            detail="File not found in Google Drive or mock catalogue."
        )

    # ── 2. Determine file type ──────────────────────────────────────────────
    from integrations.google_drive import _get_effective_extension
    file_name = selected_file["name"]
    mime_type = selected_file["mime_type"]
    # Determine the effective extension (accounting for Workspace exports)
    effective_ext = _get_effective_extension(mime_type, file_name)
    size_bytes = selected_file.get("size_bytes", 0)
    mock_content = selected_file.get("content")  # None for real files

    # ── 3. Idempotency key ─────────────────────────────────────────────────
    idempotency_key = hashlib.sha256(
        f"{file_id}{tenant_id}{datetime.utcnow().timestamp()}".encode()
    ).hexdigest()

    # ── 4. Persist File record ─────────────────────────────────────────────
    drive_download_url_val = ""
    if is_real_drive_file and not mime_type.startswith("application/vnd.google-apps."):
        drive_download_url_val = (
            f"https://drive.google.com/uc?export=download&id={file_id}"
        )
    file_record = File(
        tenant_id=uuid.UUID(str(tenant_id)),
        drive_file_id=file_id,
        file_name=file_name,
        file_type=effective_ext,
        file_size_bytes=size_bytes,
        sha256_hash=idempotency_key[:64],
        drive_path=f"Google Drive/{file_name}",
        status=FileStatus.received,
        phi_detected=False,
        idempotency_key=idempotency_key,
        uploaded_at=datetime.utcnow(),
        # Media metadata for the publish pipeline
        mime_type=mime_type or None,
        drive_download_url=drive_download_url_val or None,
    )
    db.add(file_record)
    await db.flush()
    await db.refresh(file_record)

    # ── 5. Persist Job record ──────────────────────────────────────────────
    trace_id = str(uuid.uuid4())
    job_record = Job(
        tenant_id=uuid.UUID(str(tenant_id)),
        file_id=file_record.id,
        job_type=JobType.content_intelligence,
        status=JobStatus.queued,
        trace_id=trace_id,
        idempotency_key=idempotency_key,
        retry_count=0,
        payload={
            "file_id": str(file_record.id),
            "file_name": file_name,
            "file_type": effective_ext,
            "file_size_bytes": size_bytes,
            "drive_path": f"Google Drive/{file_name}",
            "mime_type": mime_type,
            "drive_file_id": file_id,
            "is_real_drive_file": is_real_drive_file,
            "mock_content": mock_content,
        },
        queued_at=datetime.utcnow(),
    )
    db.add(job_record)
    await db.flush()
    await db.refresh(job_record)
    await db.commit()

    # ── 6. Enqueue background task ─────────────────────────────────────────
    tenant_uuid = uuid.UUID(str(tenant_id))
    tenant_res = await db.execute(select(Tenant).where(Tenant.id == tenant_uuid))
    tenant = tenant_res.scalar_one_or_none()
    hospital_name = tenant.name if tenant else "Our Hospital"

    from api.v1.ingest import generate_posts_from_file
    background_tasks.add_task(
        generate_posts_from_file,
        job_id=str(job_record.id),
        file_id=str(file_record.id),
        tenant_id=str(tenant_id),
        file_name=file_name,
        file_type=effective_ext,
        mime_type=mime_type,
        drive_download_url="",  # Local/mock files don't need real download URLs
        hospital_name=hospital_name,
        content_type="medical_awareness",
        mock_content=mock_content,
    )

    return {
        "success": True,
        "status": "queued",
        "file_id": str(file_record.id),
        "job_id": str(job_record.id),
        "file_name": file_name,
        "file_type": effective_ext,
        "source": "google_drive" if is_real_drive_file else "mock",
        "message": (
            f"File '{file_name}' queued for processing. "
            "It will be scanned for PHI and posts will appear in Approvals if clean."
        ),
    }


@router.get("/google-drive/ingested")
async def list_ingested_files(
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    List all previously ingested Google Drive files for the current tenant.
    """
    tenant_id = current_user.get("tenant_id")
    result = await db.execute(
        select(File)
        .where(File.tenant_id == uuid.UUID(str(tenant_id)))
        .order_by(File.uploaded_at.desc())
    )
    files = result.scalars().all()

    ingested_list = []
    for f in files:
        # Load related job to get status/error
        job_result = await db.execute(
            select(Job)
            .where(Job.file_id == f.id)
            .order_by(Job.queued_at.desc())
            .limit(1)
        )
        job = job_result.scalar_one_or_none()

        ingested_list.append({
            "id": str(f.id),
            "file_name": f.file_name,
            "drive_file_id": f.drive_file_id,
            "file_type": f.file_type,
            "status": f.status.value if hasattr(f.status, "value") else str(f.status),
            "phi_detected": f.phi_detected,
            "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else None,
            "processed_at": f.processed_at.isoformat() if f.processed_at else None,
            "job_status": job.status.value if job and hasattr(job.status, "value") else (job.status if job else "unknown"),
            "job_error": job.error_message if job else None,
            "posts_created": job.result.get("posts_created") if job and job.result else None
        })

    return ingested_list

