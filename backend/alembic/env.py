"""Alembic environment configuration for NorthLedger.

Supports async SQLAlchemy via asyncio run_sync pattern.
All models are imported here so autogenerate detects schema changes.
"""
import asyncio
import os
import sys
from pathlib import Path
from logging.config import fileConfig

# Ensure the project root (/app) is on sys.path so `app.*` imports resolve
# correctly when alembic loads this file via importlib (bypasses PYTHONPATH).
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

# ── Import Base and all models so Alembic can detect them ─────────────────────
from app.core.db.session import Base  # noqa: F401
from app.core.config import settings

# Models — import each module so their ORM classes register on Base.metadata
import app.modules.invoicing.models  # noqa: F401
import app.modules.treasury.models   # noqa: F401
import app.modules.budget.models     # noqa: F401
import app.modules.consolidation.models  # noqa: F401

# ── Alembic Config object ─────────────────────────────────────────────────────
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for autogenerate
target_metadata = Base.metadata


def get_url() -> str:
    """Return the async database URL from application settings."""
    return str(settings.DATABASE_URL)


# ── Offline mode (generates SQL without connecting) ───────────────────────────
def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL and not an Engine.
    Calls to context.execute() emit the given string to the script output.
    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online mode (uses live async engine) ──────────────────────────────────────
def do_run_migrations(connection: Connection) -> None:
    """Run migrations using the provided sync connection wrapper."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and run migrations inside run_sync."""
    connectable = create_async_engine(
        get_url(),
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode via asyncio."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
