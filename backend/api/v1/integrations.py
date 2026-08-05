from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import uuid
from datetime import datetime

from database.session import get_db
from database.models import Post, PostStateEvent, SocialAccount
from api.dependencies import get_current_user
from integrations.linkedin import oauth, publisher

router = APIRouter(prefix="/integrations/linkedin", tags=["integrations"])


@router.get("/connect")
async def linkedin_connect(current_user: dict = Depends(get_current_user)):
    """
    Return the LinkedIn OAuth 2.0 authorization URL.

    The caller should redirect the user's browser to the returned URL.
    The tenant_id is passed as `state` so the callback can identify the
    tenant without requiring a separate session store.
    """
    state = current_user.get("tenant_id")
    url = oauth.get_authorization_url(state=state)
    return {"authorization_url": url}


@router.get("/callback")
async def linkedin_callback(
    code: str = Query(..., description="Authorization code returned by LinkedIn"),
    state: str = Query(..., description="Tenant UUID passed as OAuth state"),
    db: AsyncSession = Depends(get_db),
):
    """
    LinkedIn OAuth callback.

    Exchanges the authorization code for an access token, fetches the
    user's profile, and upserts a SocialAccount row for the tenant.
    Redirects to the frontend settings page on success.
    """
    token_data = await oauth.exchange_code_for_token(code)
    access_token = token_data["access_token"]

    user_info = await oauth.get_user_info(access_token)

    tenant_uuid = uuid.UUID(state)

    # Upsert: replace any existing LinkedIn account for this tenant
    result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.tenant_id == tenant_uuid,
            SocialAccount.platform == "linkedin",
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.access_token = access_token
        existing.platform_user_id = user_info.get("sub")
        existing.platform_user_name = user_info.get("name")
        existing.updated_at = datetime.utcnow()
    else:
        db.add(
            SocialAccount(
                id=uuid.uuid4(),
                tenant_id=tenant_uuid,
                platform="linkedin",
                access_token=access_token,
                platform_user_id=user_info.get("sub"),
                platform_user_name=user_info.get("name"),
                created_at=datetime.utcnow(),
            )
        )

    await db.commit()

    return RedirectResponse(url="http://localhost:3000/settings?linkedin=connected")


@router.get("/status")
async def linkedin_status(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Return whether the current tenant has a connected LinkedIn account.
    """
    tenant_id = current_user.get("tenant_id")
    result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.tenant_id == uuid.UUID(tenant_id),
            SocialAccount.platform == "linkedin",
        )
    )
    account = result.scalar_one_or_none()
    return {
        "connected": account is not None,
        "account_name": account.platform_user_name if account else None,
    }


@router.post("/publish/{post_id}")
async def linkedin_publish(
    post_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Publish a generated post directly to LinkedIn.

    NOTE: Post.status does not exist as a column — state is managed via
    PostStateEvent rows.  On success this endpoint:
      • Adds a PostStateEvent (to_state="published")
      • Sets post.published_at to the current UTC time
      • Stores the LinkedIn post URN in post.platform_post_id
    """
    tenant_id = current_user.get("tenant_id")

    # Verify the tenant has a connected LinkedIn account
    account_result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.tenant_id == uuid.UUID(tenant_id),
            SocialAccount.platform == "linkedin",
        )
    )
    account = account_result.scalar_one_or_none()
    if not account:
        return {"success": False, "error": "LinkedIn not connected"}

    # Load the post (tenant-scoped)
    post_result = await db.execute(
        select(Post).where(
            Post.id == uuid.UUID(post_id),
            Post.tenant_id == uuid.UUID(tenant_id),
        )
    )
    post = post_result.scalar_one_or_none()
    if not post:
        return {"success": False, "error": "Post not found"}

    try:
        linkedin_response = await publisher.publish_post(
            access_token=account.access_token,
            author_urn=account.platform_user_id,
            content=post.content,
        )

        # Record the published state transition
        db.add(
            PostStateEvent(
                id=uuid.uuid4(),
                post_id=post.id,
                tenant_id=post.tenant_id,
                from_state="approved",
                to_state="published",
                note="Published to LinkedIn via OAuth",
                transitioned_at=datetime.utcnow(),
            )
        )

        # Mark the post as published
        post.published_at = datetime.utcnow()
        # Store the LinkedIn UGC post URN if returned
        post.platform_post_id = linkedin_response.get("id", "")

        await db.commit()
        return {"success": True, "linkedin_response": linkedin_response}

    except Exception as exc:
        return {"success": False, "error": str(exc)}

