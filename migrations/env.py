"""Alembic environment: migrations run as the schema-owner role, never as the app role."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from core.config import get_settings
from core.db import OPERATIONAL_SCHEMA, Base, create_db_engine
from repositories import models  # noqa: F401  # registers every table on Base.metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _include_name(name: str | None, type_: str, _parent_names: object) -> bool:
    # Only the operational schema is managed here; `analytics` belongs to dbt.
    if type_ == "schema":
        return name == OPERATIONAL_SCHEMA
    return True


def _configure(**kwargs: object) -> None:
    context.configure(
        target_metadata=target_metadata,
        version_table_schema=OPERATIONAL_SCHEMA,
        include_schemas=True,
        include_name=_include_name,
        compare_type=True,
        compare_server_default=True,
        **kwargs,  # type: ignore[arg-type]
    )


def run_migrations_offline() -> None:
    """Emit SQL to stdout (``alembic upgrade head --sql``) without a live database."""
    _configure(
        url=get_settings().effective_migrations_url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply migrations against the database."""
    # With `public` as the default schema, Alembic always sees `negocio` by its explicit
    # name (instead of None), so `alembic check` compares like with like.
    engine = create_db_engine(get_settings().effective_migrations_url, search_path="public")
    with engine.connect() as connection:
        _run_with_connection(connection)
    engine.dispose()


def _run_with_connection(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
