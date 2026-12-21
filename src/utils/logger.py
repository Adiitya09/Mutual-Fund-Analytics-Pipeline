"""Reusable logging configuration for the Bluestock Mutual Fund ETL pipeline."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from src.config.settings import DEFAULT_LOG_PATH

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(
    name: str = "bluestock_etl",
    log_file: Path | None = DEFAULT_LOG_PATH,
    level: int = logging.INFO,
) -> logging.Logger:
    """Return a configured logger writing to stdout and optionally a log file."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=DATE_FORMAT)

    has_stream = any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in logger.handlers)
    if not has_stream:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    if log_file is not None:
        resolved_log = Path(log_file).resolve()
        has_file = any(
            isinstance(h, logging.FileHandler) and Path(h.baseFilename).resolve() == resolved_log
            for h in logger.handlers
        )
        if not has_file:
            resolved_log.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(resolved_log, mode="a", encoding="utf-8")
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

    return logger
