"""
Development launcher for DefectGuard AI.
Starts FastAPI with SQLite (no Docker/PostgreSQL needed).

Usage: python run_dev.py
"""

import sys
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

# Set dev mode env vars BEFORE any app imports
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./defectguard.db"
os.environ["JWT_SECRET_KEY"] = "defectguard-dev-secret-key-not-for-production"
os.environ["APP_ENV"] = "development"
os.environ["APP_DEBUG"] = "true"
os.environ["LLM_PROVIDER"] = "deepseek"
os.environ["DEEPSEEK_API_KEY"] = "sk-2cd32949cf2144ef836f759570819d92"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["OPENAI_EMBEDDING_MODEL"] = "local"
os.environ["HTTP_PROXY"] = "http://127.0.0.1:7890"
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7890"

# Pre-register local storage as app.core.storage BEFORE any imports
from app.core import storage_local
sys.modules["app.core.storage"] = storage_local
# Also fix the get_storage function reference
storage_local.get_storage = storage_local.get_local_storage

# Mock celery and task modules (not needed for dev)
import unittest.mock
_mock_celery_mod = unittest.mock.MagicMock()
_mock_celery_mod.celery_app = unittest.mock.MagicMock()
sys.modules["app.core.celery_app"] = _mock_celery_mod
sys.modules["app.tasks.inference_tasks"] = unittest.mock.MagicMock()
sys.modules["app.tasks.report_tasks"] = unittest.mock.MagicMock()
sys.modules["app.tasks.maintenance_tasks"] = unittest.mock.MagicMock()

# Now safe to import the app
import asyncio
import uvicorn
from app.core.database import engine, Base
from app.models import *  # noqa: F401, F403 - register all models


async def startup():
    """Initialize database tables."""
    print("=" * 50)
    print("  DefectGuard AI - Development Mode")
    print("  SQLite | Mock Storage | No Docker")
    print("=" * 50)
    print("")
    print("Initializing database...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("  Database ready!")
    print("")
    print("  Server: http://localhost:8000")
    print("  API Docs: http://localhost:8000/docs")
    print("")


if __name__ == "__main__":
    asyncio.run(startup())
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
