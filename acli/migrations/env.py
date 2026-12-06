"""ACLI Alembic environment configuration.

Runs migrations online (connected to PostgreSQL) or offline (SQL generation).
The database URL is read from the DATABASE_URL environment variable, falling
back to alembic.ini.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, make_url, pool

# Alembic Config object providing access to alembic.ini values.
config = context.config

# Interpret alembic.ini for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override the SQLAlchemy URL from the environment when present.
import os  # noqa: E402
from pathlib import Path  # noqa: E402

from dotenv import load_dotenv  # noqa: E402

repo_root = Path(__file__).resolve().parents[1]
load_dotenv(repo_root / ".env")

import acli.db.models  # noqa: E402,F401
from acli.db.base import Base  # noqa: E402

database_url = os.environ.get("DATABASE_SYNC_URL") or os.environ.get("DATABASE_URL")
if database_url:
    url = make_url(database_url)
    if url.drivername == "postgresql+asyncpg":
        url = url.set(drivername="postgresql+psycopg2")
    # ConfigParser treats percent signs as interpolation markers; URLs can
    # contain percent-encoded credentials, so escape them before storing.
    config.set_main_option(
        "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
    )

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (no DB connection, SQL output only)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connected to PostgreSQL)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
