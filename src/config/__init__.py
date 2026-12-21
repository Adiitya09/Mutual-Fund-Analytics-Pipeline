"""Configuration package for paths, datasets, and database settings."""

from src.config.database_config import (
    CHUNK_SIZE,
    DATABASE_URL,
    SQLALCHEMY_ECHO,
    SQLITE_PRAGMAS,
    get_sqlite_url,
)
from src.config.settings import (
    CORE_DATASET_FILES,
    DATA_DIR,
    DB_PATH,
    DEFAULT_LOG_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    PROJECT_ROOT,
    QUERIES_PATH,
    RAW_DATA_DIR,
    REJECTED_DATA_DIR,
    REPORTS_DIR,
    SCHEMA_PATH,
    SQL_DIR,
    SQL_VIEWS_DIR,
    ensure_directories,
)

__all__ = [
    "CHUNK_SIZE",
    "CORE_DATASET_FILES",
    "DATA_DIR",
    "DATABASE_URL",
    "DB_PATH",
    "DEFAULT_LOG_PATH",
    "PROCESSED_DATA_DIR",
    "PROCESSED_DATASET_FILES",
    "PROJECT_ROOT",
    "QUERIES_PATH",
    "RAW_DATA_DIR",
    "REJECTED_DATA_DIR",
    "REPORTS_DIR",
    "SCHEMA_PATH",
    "SQL_DIR",
    "SQL_VIEWS_DIR",
    "SQLALCHEMY_ECHO",
    "SQLITE_PRAGMAS",
    "ensure_directories",
    "get_sqlite_url",
]
