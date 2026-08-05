import asyncio
from decimal import Decimal
import bcrypt

from database.models import Tenant, User, UserRole
from database.session import AsyncSessionLocal


async def seed_database():
    """Seed the database with initial test data."""
    # Create tables if they don't exist
    from database.models import Base
    from database.session import engine
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    print("Database tables created successfully")
    
    async with AsyncSessionLocal() as session:
        # Check if tenant already exists
        from sqlalchemy import select

        result = await session.execute(
            select(Tenant).where(Tenant.hospital_code == "TEST001")
        )
        existing_tenant = result.scalar_one_or_none()

        if existing_tenant:
            print("Test tenant already exists. Skipping seed.")
            return

        # Create test tenant
        tenant = Tenant(
            name="Test Hospital",
            hospital_code="TEST001",
            monthly_cost_cap=Decimal("100.00"),
            is_active=True,
        )
        session.add(tenant)
        await session.flush()
        await session.refresh(tenant)

        print(f"Created tenant: {tenant.name} (ID: {tenant.id})")

        # Hash the password
        hashed_password = bcrypt.hashpw("Admin@123456".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

        # Create admin user (default test account)
        admin_user = User(
            tenant_id=tenant.id,
            email="admin@test.com",
            hashed_password=hashed_password,
            role=UserRole.admin,
            is_active=True,
        )
        session.add(admin_user)

        # Create hellohospital admin user (primary account)
        hashed_password_hh = bcrypt.hashpw("Admin@123456".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        hh_admin_user = User(
            tenant_id=tenant.id,
            email="admin@hellohospital.com",
            hashed_password=hashed_password_hh,
            role=UserRole.admin,
            is_active=True,
        )
        session.add(hh_admin_user)
        await session.flush()
        await session.refresh(admin_user)
        await session.refresh(hh_admin_user)

        print(f"Created admin user: {admin_user.email} (ID: {admin_user.id})")
        print(f"Created admin user: {hh_admin_user.email} (ID: {hh_admin_user.id})")

        # Commit the transaction
        await session.commit()

        print("Database seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed_database())
