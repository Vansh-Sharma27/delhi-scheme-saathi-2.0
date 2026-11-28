"""One-shot private Lambda runner for PostgreSQL schema and seed initialization."""

import asyncio
from pathlib import Path
from typing import Any

import asyncpg

from scripts.seed_data import seed_catalogue
from src.dss.infrastructure.database.connection import rds_connection_kwargs
from src.dss.settings import Settings


async def initialize() -> dict[str, int | bool]:
    settings = Settings()
    schema = (Path(__file__).parent / "init-db" / "01-schema.sql").read_text(encoding="utf-8")
    conn = await asyncpg.connect(
        **rds_connection_kwargs(settings, region=settings.aws_region), command_timeout=60,
    )
    try:
        async with conn.transaction():
            if not await conn.fetchval("SELECT to_regclass('public.schemes') IS NOT NULL"):
                await conn.execute(schema)
            counts = await seed_catalogue(conn)
            tls = await conn.fetchval("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
            if tls is not True:
                raise RuntimeError("Seeder connection did not use TLS")
        return {**counts, "tls": tls}
    finally:
        await conn.close()


def handler(event: Any, context: Any) -> dict[str, int | str | bool]:
    del event, context
    return {"status": "seeded", **asyncio.run(initialize())}
