import asyncio
import bcrypt
from sqlalchemy import select
from database.models import User
from database.session import AsyncSessionLocal

async def test_login():
    """Test login logic directly."""
    async with AsyncSessionLocal() as session:
        try:
            # Query user by email
            result = await session.execute(select(User).where(User.email == "admin@test.com"))
            user = result.scalar_one_or_none()
            
            if not user:
                print("User not found")
                return
            
            print(f"User found: {user.email}, ID: {user.id}")
            print(f"Hashed password: {user.hashed_password[:20]}...")
            print(f"Is active: {user.is_active}")
            
            # Test password verification using bcrypt directly
            is_valid = bcrypt.checkpw("Admin@123456".encode('utf-8'), user.hashed_password.encode('utf-8'))
            print(f"Password valid: {is_valid}")
            
            # Update last login
            user.last_login = datetime.utcnow()
            await session.commit()
            print("Last login updated successfully")
            
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    from datetime import datetime
    asyncio.run(test_login())
