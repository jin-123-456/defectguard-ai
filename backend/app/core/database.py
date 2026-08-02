"""SQLAlchemy database engine and session management.

Supports both PostgreSQL (production) and SQLite (development).
Set DATABASE_URL env var to override default PostgreSQL DSN.
"""


import os
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

settings = get_settings()

# Allow DATABASE_URL env var to override for dev (SQLite etc.)
DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL:
    _db_url = DATABASE_URL
    _is_sqlite = "sqlite" in _db_url
    _engine_kwargs = {"echo": settings.APP_DEBUG}
    if _is_sqlite:
        _engine_kwargs["connect_args"] = {"check_same_thread": False}
        _engine_kwargs["pool_size"] = 0  # SQLite doesn't support pooling
        # Enable WAL mode on first connect
        import sqlite3
        _db_path = _db_url.replace("sqlite+aiosqlite:///", "")
        conn = sqlite3.connect(_db_path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.close()
    else:
        _engine_kwargs.update(pool_size=20, max_overflow=10, pool_pre_ping=True)
else:
    _db_url = settings.postgres_dsn
    _engine_kwargs = {
        "echo": settings.APP_DEBUG,
        "pool_size": 20,
        "max_overflow": 10,
        "pool_pre_ping": True,
    }

# Async engine
engine = create_async_engine(_db_url, **_engine_kwargs)

# Session factory
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yield an async database session."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
