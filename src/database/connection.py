"""SQLAlchemy engine management and SQLite connection utilities."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine

from src.config.database_config import SQLALCHEMY_ECHO, SQLITE_PRAGMAS, get_sqlite_url
from src.config.settings import DB_PATH
from src.utils.logger import get_logger


def get_engine(db_path: Path | str | None = DB_PATH) -> Engine:
    """Create a SQLAlchemy Engine with SQLite foreign key enforcement enabled."""
    url = get_sqlite_url(db_path)
    engine = create_engine(url, echo=SQLALCHEMY_ECHO, future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection: sqlite3.Connection, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()
        for pragma, value in SQLITE_PRAGMAS.items():
            cursor.execute(f"PRAGMA {pragma} = {value};")
        cursor.close()

    return engine


def test_connection(engine: Engine) -> bool:
    """Verify database connectivity and foreign_keys pragma status."""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar()
        fk_status = conn.execute(text("PRAGMA foreign_keys")).scalar()
    return result == 1 and fk_status == 1


def execute_sql_script(
    engine: Engine,
    sql_path: Path,
    logger: logging.Logger | None = None,
) -> None:
    """Execute a multi-statement SQL script file against the SQLite database."""
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL script not found: {sql_path}")

    log = logger or get_logger("src.database.connection")
    sql_text = sql_path.read_text(encoding="utf-8")

    raw_conn = engine.raw_connection()
    try:
        raw_conn.executescript(sql_text)
        raw_conn.commit()
    finally:
        raw_conn.close()

    log.info("Executed SQL script: %s", sql_path.name)
