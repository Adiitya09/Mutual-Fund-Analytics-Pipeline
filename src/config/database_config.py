"""Database connection configuration without exposing sensitive credentials."""

from __future__ import annotations

import os
from pathlib import Path

from src.config.settings import DB_PATH

SQLALCHEMY_ECHO: bool = os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true"
CHUNK_SIZE: int = 2000

SQLITE_PRAGMAS: dict[str, str] = {
    "foreign_keys": "ON",
    "journal_mode": "WAL",
    "synchronous": "NORMAL",
}


def get_sqlite_url(db_path: Path | str | None = None) -> str:
    """Return a SQLAlchemy SQLite connection URL for the configured database path."""
    if db_path is None:
        env_url = os.getenv("BLUESTOCK_DB_URL")
        if env_url:
            return env_url
        target = DB_PATH
    else:
        target = Path(db_path)
    return f"sqlite:///{target.resolve().as_posix()}"


DATABASE_URL: str = get_sqlite_url()
