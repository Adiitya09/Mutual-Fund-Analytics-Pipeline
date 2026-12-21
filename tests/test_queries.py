"""Tests verifying execution of all 10 analytical SQL queries in `sql/queries.sql`."""

from __future__ import annotations

import pandas as pd
import pytest
from sqlalchemy import text

from src.config.settings import DB_PATH, QUERIES_PATH
from src.database.connection import get_engine
from src.validation.db_checks import parse_sql_queries


@pytest.fixture(scope="module")
def db_engine():
    assert DB_PATH.exists(), f"Database file not found at {DB_PATH}."
    engine = get_engine(DB_PATH)
    yield engine
    engine.dispose()


def test_queries_file_has_ten_queries() -> None:
    """Verify `sql/queries.sql` parses into exactly 10 analytical queries."""
    queries = parse_sql_queries(QUERIES_PATH)
    assert len(queries) == 10


def test_all_ten_analytical_queries_execute_and_return_rows(db_engine) -> None:
    """Execute each of the 10 analytical SQL queries and assert non-empty valid results."""
    queries = parse_sql_queries(QUERIES_PATH)
    with db_engine.connect() as conn:
        for item in queries:
            df = pd.read_sql_query(text(item["sql"]), conn)
            assert not df.empty, f"{item['title']} returned 0 rows"
            assert len(df.columns) >= 3, f"{item['title']} returned too few columns"
