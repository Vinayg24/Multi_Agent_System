"""Check recent audit logs and errors."""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def check():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text
    from config.settings import get_settings
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as conn:
        print("=== RECENT AUDIT LOGS ===")
        res = await conn.execute(text("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 15"))
        for r in res.fetchall():
            print(dict(r._mapping))
            
    await engine.dispose()

asyncio.run(check())
