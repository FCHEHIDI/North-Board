"""
conftest.py — pytest configuration for NorthLedger backend tests.

Sets required environment variables at module level (before any app
imports) so that `Settings()` can be instantiated without a real .env file.
All values are fake/test-only — never used against real infrastructure.
"""
import os

# ── Minimal environment for Settings() ────────────────────────────────────────
# Must be set BEFORE any app module is imported (collection phase).

os.environ.setdefault(
    "SECRET_KEY",
    "test-secret-key-that-is-at-least-32-characters-long-for-tests",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://test:test@localhost:5432/test",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("LOG_LEVEL", "WARNING")  # silence logs during tests
