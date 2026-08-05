import asyncio
import sys
import uuid
import bcrypt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, '/app')

from config.settings import get_settings
from database.models import User, UserRole, Tenant
from database.session import AsyncSessionLocal

settings = get_settings()


async def create_admin_user():
    """Create admin user with email admin@hellohospital.com"""
    async with AsyncSessionLocal() as session:
        try:
            # Check if user already exists
            result = await session.execute(
                select(User).where(User.email == "admin@hellohospital.com")
            )
            existing_user = result.scalar_one_or_none()
            
            if existing_user:
                print("Already exists")
                return
            
            # Create a tenant first (required for user)
            tenant = Tenant(
                name="HelloHospital Admin",
                hospital_code="ADMIN001",
                is_active=True
            )
            session.add(tenant)
            await session.flush()
            await session.refresh(tenant)
            
            # Create admin user
            hashed_password = bcrypt.hashpw("Admin@123456".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            admin_user = User(
                tenant_id=tenant.id,
                email="admin@hellohospital.com",
                hashed_password=hashed_password,
                role=UserRole.admin,
                is_active=True
            )
            session.add(admin_user)
            await session.commit()
            
            print("SUCCESS: admin@hellohospital.com created")
            
        except Exception as e:
            await session.rollback()
            print(f"ERROR: {str(e)}")
            raise


if __name__ == "__main__":
    asyncio.run(create_admin_user())
