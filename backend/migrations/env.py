"""Alembic migration environment reading `MIGRATIONS_DATABASE_URL` from `core.config`."""

from __future__ import annotations

from collections.abc import MutableMapping
from logging.config import fileConfig
from typing import Literal

from alembic import context
from sqlalchemy import create_engine, pool

from core.config import get_settings
from core.db import BUSINESS_SCHEMA, Base

# Register module ORM models here as modules are added so Alembic
# autogenerate discovers all tables attached to `Base.metadata`.
from modules.auth import models as _auth_models  # noqa: F401
from modules.budgets import models as _budgets_models  # noqa: F401
from modules.categories import models as _categories_models  # noqa: F401
from modules.fixed_expenses import models as _fixed_expenses_models  # noqa: F401
from modules.installments import models as _installments_models  # noqa: F401
from modules.movements import models as _movements_models  # noqa: F401
from modules.payment_methods import models as _payment_methods_models  # noqa: F401
from modules.rates import models as _rates_models  # noqa: F401
from modules.settings import models as _settings_models  # noqa: F401
from modules.trips import models as _trips_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_migrations_url() -> str:
    """Load the owner database URL directly (bypasses INI `%` interpolation bugs)."""
    url = get_settings().migrations_database_url
    if url is None:
        raise RuntimeError("MIGRATIONS_DATABASE_URL must be set to run Alembic migrations.")
    return url


def include_name(
    name: str | None,
    type_: Literal[
        "schema",
        "table",
        "column",
        "index",
        "unique_constraint",
        "foreign_key_constraint",
        "check_constraint",
    ],
    _parent_names: MutableMapping[
        Literal["schema_name", "table_name", "schema_qualified_table_name"], str | None
    ],
) -> bool:
    """Restrict Alembic inspection strictly to the `negocio` schema (ignore `public`/extensions)."""
    if type_ == "schema":
        return name == BUSINESS_SCHEMA
    return True


def run_migrations_offline() -> None:
    """Emit SQL migration scripts without opening a live database connection."""
    context.configure(
        url=get_migrations_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=BUSINESS_SCHEMA,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database using the owner role (`NullPool` for CLI hygiene)."""
    connectable = create_engine(get_migrations_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=BUSINESS_SCHEMA,
            include_schemas=True,
            include_name=include_name,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
