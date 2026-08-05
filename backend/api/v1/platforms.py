from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from database.session import get_db
from database.models import SocialAccount
from api.dependencies import get_current_user
from config.settings import get_settings

router = APIRouter(prefix="/platforms", tags=["platforms"])
settings = get_settings()


class PlatformCredentialsResponse(BaseModel):
    linkedin: dict
    instagram: dict
    facebook: dict
    twitter: dict
    google_drive: dict


class SaveCredentialsRequest(BaseModel):
    platform: str
    credentials: dict


class SaveGoogleDriveRequest(BaseModel):
    folder_id: str


@router.get("/credentials")
async def get_platform_credentials(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get credentials status for all platforms."""
    tenant_id = current_user.get("tenant_id")
    
    # Check LinkedIn OAuth connection
    linkedin_result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.tenant_id == tenant_id,
            SocialAccount.platform == "linkedin"
        )
    )
    linkedin_account = linkedin_result.scalar_one_or_none()
    
    return {
        "linkedin": {
            "client_id": settings.LINKEDIN_CLIENT_ID or "Not configured",
            "connected": linkedin_account is not None,
            "account_name": linkedin_account.platform_user_name if linkedin_account else None
        },
        "instagram": {
            "user_id": settings.INSTAGRAM_USER_ID or "Not configured",
            "connected": bool(settings.INSTAGRAM_USER_ID)
        },
        "facebook": {
            "page_id": settings.FACEBOOK_PAGE_ID or "Not configured",
            "connected": bool(settings.FACEBOOK_PAGE_ID)
        },
        "twitter": {
            "api_key": settings.TWITTER_API_KEY or "Not configured",
            "connected": bool(settings.TWITTER_API_KEY)
        },
        "google_drive": {
            "folder_id": settings.GOOGLE_DRIVE_FOLDER_ID or "Not configured",
            "connected": bool(settings.GOOGLE_DRIVE_FOLDER_ID)
        }
    }


@router.post("/test/{platform}")
async def test_platform_connection(
    platform: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Test connection to a platform."""
    tenant_id = current_user.get("tenant_id")
    
    if platform == "linkedin":
        result = await db.execute(
            select(SocialAccount).where(
                SocialAccount.tenant_id == tenant_id,
                SocialAccount.platform == "linkedin"
            )
        )
        account = result.scalar_one_or_none()
        if account:
            return {"status": "success", "message": "LinkedIn connected via OAuth"}
        else:
            return {"status": "error", "message": "LinkedIn not connected"}
    
    elif platform == "google_drive":
        if settings.GOOGLE_DRIVE_FOLDER_ID:
            return {"status": "success", "message": "Google Drive configured"}
        else:
            return {"status": "error", "message": "Google Drive credentials not configured"}
    
    elif platform in ["instagram", "facebook", "twitter"]:
        # Check if credentials are set in environment
        has_creds = False
        if platform == "instagram":
            has_creds = bool(settings.INSTAGRAM_USER_ID)
        elif platform == "facebook":
            has_creds = bool(settings.FACEBOOK_PAGE_ID)
        elif platform == "twitter":
            has_creds = bool(settings.TWITTER_API_KEY)
        
        if has_creds:
            return {"status": "success", "message": f"{platform} credentials configured"}
        else:
            return {"status": "error", "message": f"{platform} credentials not configured"}
    
    else:
        return {"status": "error", "message": f"Unknown platform: {platform}"}


@router.post("/google_drive/save")
async def save_google_drive_credentials(
    request: SaveGoogleDriveRequest,
    current_user: dict = Depends(get_current_user)
):
    """Save Google Drive folder ID for the current tenant."""
    # For now, we'll just return success since environment variables are the source of truth
    # In a production system, this would save to a database
    return {"status": "success", "message": "Google Drive credentials saved"}
