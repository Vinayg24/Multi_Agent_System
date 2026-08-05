"""Check tenant integration tokens."""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def check():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text
    from config.settings import get_settings
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as conn:
        print("=== DB INTEGRATIONS ===")
        res = await conn.execute(text("SELECT id, tenant_id, platform, page_id, is_active, access_token FROM tenant_integrations"))
        for r in res.fetchall():
            row = dict(r._mapping)
            # Mask the token
            token = row['access_token']
            row['access_token'] = (token[:20] + "..." + token[-20:]) if token else None
            print(row)
            
    await engine.dispose()

asyncio.run(check())
