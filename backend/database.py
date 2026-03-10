"""
Database connection configuration for async SQLAlchemy 2.0.

Uses asyncpg driver. Set DATABASE_URL in environment or .env file.
Default: postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db

Two connection pools are maintained:
  - ``engine`` / ``async_session_maker``  -- for web request handlers (FastAPI)
  - ``job_engine`` / ``job_session_maker`` -- for background scheduler jobs

Separate pools prevent long-running jobs from starving web requests of
database connections.
"""

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    pass

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db",
)

# -- Web request pool (FastAPI handlers) ------------------------------------
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=3600,
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# -- Background job pool (scheduler jobs) -----------------------------------
job_engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_size=3,
    max_overflow=5,
    pool_pre_ping=True,
    pool_recycle=3600,
)

job_session_maker = async_sessionmaker(
    job_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
