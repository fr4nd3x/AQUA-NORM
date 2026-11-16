from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columnas agregadas después de la primera versión del esquema. SQLAlchemy
# `create_all` no modifica tablas existentes, por eso las bases SQLite ya
# creadas reciben un ALTER TABLE idempotente al iniciar la aplicación.
_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "analyses": [
        ("total_applicable", "INTEGER NOT NULL DEFAULT 0"),
        ("found", "INTEGER NOT NULL DEFAULT 0"),
        ("not_found", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "analysis_results": [
        ("norm_parameter_name", "VARCHAR(255)"),
    ],
    "ai_extractions": [
        ("batch_id", "VARCHAR(40)"),
        ("batch_index", "INTEGER"),
        ("batch_total", "INTEGER"),
    ],
}


def run_schema_migrations() -> None:
    """Agrega columnas nuevas a bases existentes sin destruir información."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table, columns in _MIGRATIONS.items():
            if table not in existing_tables:
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns:
                if name not in existing_columns:
                    connection.execute(
                        text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {ddl}')
                    )
        if "ai_extractions" in existing_tables:
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_ai_extractions_batch_id "
                    "ON ai_extractions (batch_id)"
                )
            )
