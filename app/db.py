from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings


class Base(DeclarativeBase):
    pass


_url = get_settings().database_url
# SQLite is a local file, so pooling buys nothing; PostgreSQL gets a normal pool.
engine = (
    create_async_engine(_url, poolclass=NullPool)
    if _url.startswith("sqlite")
    else create_async_engine(_url, pool_pre_ping=True, pool_size=5, max_overflow=5)
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Create tables. A real deployment would use Alembic migrations instead."""
    from app import models  # noqa: F401  (registers the tables)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
