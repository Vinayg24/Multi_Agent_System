"""Check posts status where file_id is not null."""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def check():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import text
    from config.settings import get_settings
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.connect() as conn:
        q = """
        SELECT p.id, p.platform, p.media_type, p.media_asset_id, p.file_id,
               (SELECT to_state FROM post_states WHERE post_id = p.id ORDER BY transitioned_at DESC, id DESC LIMIT 1) as current_state
        FROM posts p
        WHERE p.file_id IS NOT NULL
        ORDER BY p.updated_at DESC
        LIMIT 10
        """
        res = await conn.execute(text(q))
        for r in res.fetchall():
            print(dict(r._mapping))
    await engine.dispose()

asyncio.run(check())
