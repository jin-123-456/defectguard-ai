"""Development database module using SQLite (no Docker/PostgreSQL needed).

Drop-in replacement for app.core.database when running locally without Docker.
"""


from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

# SQLite for local development
DATABASE_URL = "sqlite+aiosqlite:///./defectguard.db"

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session (SQLite)."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all tables on first run."""
    from app.models.base import Base as ModelsBase
    from app.models import *  # noqa: F401, F403 - ensure all models are imported
    async with engine.begin() as conn:
        await conn.run_sync(ModelsBase.metadata.create_all)
