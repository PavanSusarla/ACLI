"""Database session management.

Creates the async SQLAlchemy engine and session factory. Every async session
sets the PostgreSQL `acli.tenant_id` session variable so row-level security
policies can filter queries automatically. The application runs through a
non-owner role so RLS cannot be bypassed by ordinary connections.
"""

from collections.abc import AsyncGenerator
from typing import Optional

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from acli.core.config import get_settings
from acli.core.logging import get_logger
from acli.core.tenancy import clear_tenant, get_tenant

logger = get_logger("acli.db")

_engine = None
_session_factory = None


async def _set_rls_tenant(db_session: AsyncSession) -> None:
    """Set the PostgreSQL tenant variable for the current session."""
    tenant_id = get_tenant()
    if tenant_id is None:
        # No tenant context: block all tenant-owned reads/writes by setting a
        # value that matches nothing. This is a safety net for pooled sessions.
        tenant_id = ""
    await db_session.execute(
        text("SELECT set_config('acli.tenant_id', :tenant_id, true)"),
        {"tenant_id": tenant_id},
    )


def create_engine_and_factory(database_url: Optional[str] = None):
    """Create (or reuse) the async engine and session factory."""
    global _engine, _session_factory

    if _engine is not None and _session_factory is not None:
        return _engine, _session_factory

    settings = get_settings()
    url = database_url or settings.database_url

    _engine = create_async_engine(
        url,
        echo=settings.sql_echo,
        pool_pre_ping=True,
    )

    @event.listens_for(_engine.sync_engine, "connect")
    def _set_tenant_on_connect(dbapi_connection, connection_record):
        """Set tenant on each new DBAPI connection (defensive, per-txn is authoritative)."""
        try:
            with dbapi_connection.cursor() as cur:
                cur.execute("SET acli.tenant_id = ''")
        except Exception:
            # The RLS role/variables may not exist until migrations run; that is
            # fine during bootstrap. The per-transaction SET LOCAL is authoritative.
            pass

    _session_factory = async_sessionmaker(
        bind=_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    return _engine, _session_factory


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session with tenant context applied.

    Intended as a FastAPI dependency. Tenant context must be set via
    `core.tenancy.set_tenant(...)` before the session is used.
    """
    _, session_factory = create_engine_and_factory()
    async with session_factory() as session:
        # Apply tenant context per transaction (SET LOCAL rolls back at end).
        await _set_rls_tenant(session)
        try:
            yield session
        finally:
            await session.close()
            clear_tenant()


async def init_db() -> None:
    """Verify connectivity and confirm the runtime role cannot bypass RLS.

    Does not create tables; Alembic manages schema.
    """
    _, session_factory = create_engine_and_factory()
    async with session_factory() as session:
        result = await session.execute(
            text(
                """
                SELECT role.rolsuper,
                       role.rolbypassrls,
                       EXISTS (
                           SELECT 1
                           FROM pg_class AS relation
                           JOIN pg_namespace AS namespace
                             ON namespace.oid = relation.relnamespace
                           WHERE namespace.nspname = 'public'
                             AND relation.relkind = 'r'
                             AND relation.relrowsecurity
                             AND relation.relowner = role.oid
                       ) AS owns_rls_table
                FROM pg_roles AS role
                WHERE role.rolname = current_user
                """
            )
        )
        role_security = result.one_or_none()
        if role_security is None or any(role_security):
            raise RuntimeError("database runtime role must be non-owner and restricted by RLS")
        logger.info("database_connectivity_ok")


async def dispose_engine() -> None:
    """Dispose the engine (useful in tests and shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None
