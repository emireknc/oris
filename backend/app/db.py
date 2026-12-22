"""Database connection. SQLite by default, PostgreSQL through DATABASE_URL."""

import os
from pathlib import Path

from sqlalchemy import Engine, create_engine, event

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_URL = f"sqlite:///{(ROOT / 'data' / 'app.db').as_posix()}"


def make_engine(url: str | None = None) -> Engine:
    engine = create_engine(url or os.environ.get("DATABASE_URL", DEFAULT_URL))
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine
