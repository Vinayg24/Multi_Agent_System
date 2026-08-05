"""Check a single post state transitions and audit logs."""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def check():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text
    from config.settings import get_settings
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as conn:
        post_id = 'ec07b140-85bc-4482-86ed-154a02b3a26f'
        print("=== POST DETAILS ===")
        res = await conn.execute(text(f"SELECT * FROM posts WHERE id = '{post_id}'"))
        post = res.fetchone()
        if post:
            print(dict(post._mapping))
        
        print("\n=== STATE TRANSITIONS ===")
        res = await conn.execute(text(f"SELECT * FROM post_states WHERE post_id = '{post_id}' ORDER BY transitioned_at ASC"))
        for r in res.fetchall():
            print(dict(r._mapping))
            
        print("\n=== AUDIT LOGS ===")
        res = await conn.execute(text(f"SELECT * FROM audit_logs WHERE resource_id = '{post_id}' OR resource_id IS NULL ORDER BY created_at DESC LIMIT 5"))
        for r in res.fetchall():
            print(dict(r._mapping))
            
    await engine.dispose()

asyncio.run(check())
