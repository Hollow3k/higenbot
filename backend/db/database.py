"""
db/database.py
--------------
Async SQLAlchemy engine and FastAPI dependency helpers.
"""

from collections.abc import AsyncGenerator
from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from core.config import settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def _async_database_url(database_url: str) -> str:
    """Use the asyncpg driver for PostgreSQL URLs in every deployment format."""
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql+asyncpg://" + database_url[len(prefix):]
    return database_url


# Supabase's transaction-mode pooler (port 6543) hands each transaction to a
# different server connection, so asyncpg's server-side prepared statements are
# invalid on reuse and queries fail with errors such as
# "prepared statement __asyncpg_stmt_1__ already exists". The session-mode pooler
# (5432) does not have this problem; on 6543 the statement cache has to be off.
TRANSACTION_POOLER_PORT = 6543


def _is_transaction_pooler(database_url: str) -> bool:
    """True for a connection URL that cannot keep asyncpg prepared statements."""
    if "pgbouncer=true" in database_url.lower():
        return True
    try:
        return urlparse(database_url).port == TRANSACTION_POOLER_PORT
    except ValueError:
        return False


def _engine_options(database_url: str) -> dict:
    """Extra engine settings a connection URL needs to work at all."""
    if not _is_transaction_pooler(database_url):
        return {}
    return {
        # No statement cache, and no long-lived connections held against a
        # pooler that is already pooling for us.
        "connect_args": {"statement_cache_size": 0},
        "poolclass": NullPool,
    }


def get_engine() -> AsyncEngine:
    global _engine

    if _engine is None:
        if not settings.DATABASE_URL:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="DATABASE_URL is not configured",
            )

        url = _async_database_url(settings.DATABASE_URL)
        _engine = create_async_engine(
            url,
            echo=settings.APP_ENV == "development",
            pool_pre_ping=True,
            **_engine_options(url),
        )

    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker

    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(bind=get_engine(), expire_on_commit=False)

    return _sessionmaker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        yield session