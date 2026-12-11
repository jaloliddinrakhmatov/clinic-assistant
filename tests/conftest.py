import os
import tempfile
from pathlib import Path

# Configure before the app is imported: the database engine is created at import time.
_db_file = Path(tempfile.mkdtemp()) / "test.db"
os.environ.update(
    ENV_FILE="",  # never read the developer's real .env (tokens, API keys) in tests
    DATABASE_URL=f"sqlite+aiosqlite:///{_db_file}",
    DEV_ALLOW_BROWSER="true",
    TELEGRAM_BOT_TOKEN="",
    LLM_BASE_URL="",
    ANTHROPIC_API_KEY="",
    META_PIXEL_ID="",
    META_ACCESS_TOKEN="",
    ODOO_URL="",
    AUTOMATION_WEBHOOK_URL="",
    ADMIN_PASSWORD="test-pass",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def client():
    """A fresh database with demo data for every test."""
    import asyncio

    async def reset():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    asyncio.run(reset())
    with TestClient(app) as test_client:
        yield test_client
