"""
Alembic env.py — PostGIS-Setup und Migration-Umgebung.

Hinweis: Alembic autogenerate braucht eine Live-DB (PostGIS).
Ohne DB koennen die SQL-Dateien in migrations/versions/ manuell ausgefuehrt werden.
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool, text
from alembic import context

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ORM-Modelle fuer autogenerate (wenn DB vorhanden)
from app.models.source import Base  # noqa: E402

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Migrationen im Offline-Modus (SQL-Skripte ohne DB-Connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Migrationen im Online-Modus (mit Live-DB)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # PostGIS-Extension aktivieren
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
