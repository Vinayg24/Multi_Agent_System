"""
Migration: Add social_accounts table

This script is idempotent — it uses CREATE TABLE IF NOT EXISTS so it is
safe to run multiple times.  It targets the same database configured in
backend/.env / backend/.env.local and uses the same async engine pattern
as init_db.py.

Usage (from the backend/ directory):
    python scripts/migrate_add_social_accounts.py
"""
import asyncio
from sqlalchemy import text
from database.session import engine


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS social_accounts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL,
    platform        VARCHAR(50)  NOT NULL,
    access_token    VARCHAR(2048) NOT NULL,
    refresh_token   VARCHAR(2048),
    expires_at      TIMESTAMPTZ,
    platform_user_id   VARCHAR(255),
    platform_user_name VARCHAR(255),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_social_accounts_tenant_platform
    ON social_accounts (tenant_id, platform);

CREATE INDEX IF NOT EXISTS ix_social_accounts_tenant_id
    ON social_accounts (tenant_id);
"""


async def run_migration():
    print("Running migration: add social_accounts table...")
    async with engine.begin() as conn:
        for statement in CREATE_TABLE_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt:
                await conn.execute(text(stmt))
    print("Migration complete: social_accounts table is ready.")


if __name__ == "__main__":
    asyncio.run(run_migration())
