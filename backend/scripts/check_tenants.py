"""Find admin user tenant and posts."""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def check():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text
    from config.settings import get_settings
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as conn:
        print("=== USER INFO ===")
        res = await conn.execute(text("SELECT id, email, tenant_id FROM users"))
        for r in res.fetchall():
            print(dict(r._mapping))
            
        print("\n=== POSTS FOR EACH TENANT ===")
        res = await conn.execute(text("SELECT tenant_id, COUNT(*) FROM posts GROUP BY tenant_id"))
        for r in res.fetchall():
            print(dict(r._mapping))
            
    await engine.dispose()

asyncio.run(check())
