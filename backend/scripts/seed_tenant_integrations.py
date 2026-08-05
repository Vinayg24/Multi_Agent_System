import asyncio
import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from database.session import AsyncSessionLocal
from database.models import Tenant, TenantIntegration, Platform
from config.settings import get_settings

settings = get_settings()

async def seed_integrations():
    print("Seeding TenantIntegration records...")
    async with AsyncSessionLocal() as session:
        # Get the test tenant
        result = await session.execute(
            select(Tenant).where(Tenant.hospital_code == "TEST001")
        )
        tenant = result.scalar_one_or_none()
        
        if not tenant:
            print("ERROR: Test tenant TEST001 not found. Please run seed.py first.")
            return

        platforms_data = {
            Platform.linkedin: {
                "access_token": settings.LINKEDIN_ACCESS_TOKEN,
                "page_id": settings.LINKEDIN_ORGANIZATION_ID,
                "account_id": settings.LINKEDIN_CLIENT_ID
            },
            Platform.facebook: {
                "access_token": settings.FACEBOOK_ACCESS_TOKEN,
                "page_id": settings.FACEBOOK_PAGE_ID,
                "account_id": settings.FACEBOOK_APP_ID
            },
            Platform.instagram: {
                "access_token": settings.INSTAGRAM_ACCESS_TOKEN,
                "page_id": settings.INSTAGRAM_BUSINESS_ACCOUNT_ID,
                "account_id": settings.INSTAGRAM_USER_ID
            },
            Platform.twitter: {
                "access_token": settings.TWITTER_ACCESS_TOKEN,
                "page_id": settings.TWITTER_BEARER_TOKEN,
                "account_id": settings.TWITTER_API_KEY
            }
        }

        for platform, data in platforms_data.items():
            result = await session.execute(
                select(TenantIntegration).where(
                    TenantIntegration.tenant_id == tenant.id,
                    TenantIntegration.platform == platform
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                print(f"Integration for {platform.value} already exists. Updating...")
                existing.access_token = data["access_token"]
                existing.page_id = data["page_id"]
                existing.account_id = data["account_id"]
                existing.is_active = True
                existing.updated_at = datetime.now(timezone.utc)
            else:
                print(f"Creating new integration for {platform.value}...")
                new_integration = TenantIntegration(
                    id=uuid.uuid4(),
                    tenant_id=tenant.id,
                    platform=platform,
                    access_token=data["access_token"],
                    page_id=data["page_id"],
                    account_id=data["account_id"],
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                session.add(new_integration)

        # Update Tenant's drive_folder_id
        tenant.drive_folder_id = settings.GOOGLE_DRIVE_FOLDER_ID
        print(f"Updated tenant's Google Drive Folder ID to {settings.GOOGLE_DRIVE_FOLDER_ID}")

        await session.commit()
        print("Successfully seeded all TenantIntegration records!")

if __name__ == "__main__":
    asyncio.run(seed_integrations())
