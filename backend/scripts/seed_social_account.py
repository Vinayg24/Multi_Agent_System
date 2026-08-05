import asyncio
import uuid
from datetime import datetime
from sqlalchemy import select
from database.session import AsyncSessionLocal
from database.models import Tenant, SocialAccount
from config.settings import get_settings

settings = get_settings()

async def seed_social():
    print("Seeding SocialAccount with LinkedIn credentials...")
    async with AsyncSessionLocal() as session:
        # Get the test tenant
        result = await session.execute(
            select(Tenant).where(Tenant.hospital_code == "TEST001")
        )
        tenant = result.scalar_one_or_none()
        
        if not tenant:
            print("ERROR: Test tenant TEST001 not found. Please run seed.py first.")
            return

        # Check if already exists
        result = await session.execute(
            select(SocialAccount).where(
                SocialAccount.tenant_id == tenant.id,
                SocialAccount.platform == "linkedin"
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            print(f"LinkedIn account already exists for tenant {tenant.id}. Updating...")
            existing.access_token = settings.LINKEDIN_ACCESS_TOKEN
            existing.platform_user_id = settings.LINKEDIN_ORGANIZATION_ID
            existing.platform_user_name = "HelloHospital Test Org"
            existing.updated_at = datetime.utcnow()
        else:
            print(f"Creating new LinkedIn account for tenant {tenant.id}...")
            new_acc = SocialAccount(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                platform="linkedin",
                access_token=settings.LINKEDIN_ACCESS_TOKEN,
                platform_user_id=settings.LINKEDIN_ORGANIZATION_ID,
                platform_user_name="HelloHospital Test Org",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            session.add(new_acc)

        await session.commit()
        print("Successfully seeded/updated LinkedIn SocialAccount!")

if __name__ == "__main__":
    asyncio.run(seed_social())
