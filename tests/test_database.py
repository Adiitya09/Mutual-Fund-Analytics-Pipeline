"""Integration tests for SQLite database connectivity, schema, and key integrity."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.config.settings import DB_PATH
from src.database.connection import get_engine
from src.database.connection import test_connection as verify_db_connection
from src.validation.db_checks import EXPECTED_TABLES, EXPECTED_VIEWS


@pytest.fixture(scope="module")
def db_engine():
    assert DB_PATH.exists(), f"Database file not found at {DB_PATH}. Run ETL pipeline first."
    engine = get_engine(DB_PATH)
    yield engine
    engine.dispose()


def test_database_connectivity_and_fk_pragma(db_engine) -> None:
    """Verify SQLite connection works and PRAGMA foreign_keys = ON."""
    assert verify_db_connection(db_engine) is True


def test_tables_and_views_exist(db_engine) -> None:
    """Verify all 14 star schema tables and 3 analytical views exist."""
    inspector = inspect(db_engine)
    tables = set(inspector.get_table_names())
    views = set(inspector.get_view_names())

    for tbl in EXPECTED_TABLES:
        assert tbl in tables, f"Missing expected table: {tbl}"
    for vw in EXPECTED_VIEWS:
        assert vw in views, f"Missing expected view: {vw}"


def test_expected_table_row_counts(db_engine) -> None:
    """Verify core dimension and fact tables hold expected source record counts."""
    expected = {
        "dim_fund_houses": 10,
        "dim_funds": 40,
        "dim_investors": 5000,
        "fact_nav_history": 46000,
        "fact_aum_by_fund_house": 90,
        "fact_monthly_sip_inflows": 48,
        "fact_category_inflows": 144,
        "fact_industry_folio_count": 21,
        "fact_scheme_performance": 40,
        "fact_investor_transactions": 32778,
        "fact_portfolio_holdings": 322,
        "fact_benchmark_indices": 8050,
    }
    with db_engine.connect() as conn:
        for tbl, exp_rows in expected.items():
            actual = conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one()
            assert actual == exp_rows, f"{tbl}: expected {exp_rows}, got {actual}"


def test_primary_and_foreign_key_integrity(db_engine) -> None:
    """Verify zero FK violations and confirm constraints reject invalid inserts."""
    with db_engine.connect() as conn:
        violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        assert len(violations) == 0

        dup_funds = conn.execute(
            text("SELECT COUNT(*) - COUNT(DISTINCT amfi_code) FROM dim_funds")
        ).scalar_one()
        assert dup_funds == 0

        # Confirm foreign key enforcement rejects an orphan AMFI code inside a rolled-back tx
        with db_engine.connect() as tx_conn:
            trans = tx_conn.begin()
            try:
                with pytest.raises(IntegrityError):
                    tx_conn.execute(
                        text(
                            "INSERT INTO fact_nav_history (amfi_code, date, nav) "
                            "VALUES (999999, '2022-01-03', 100.0)"
                        )
                    )
            finally:
                trans.rollback()
