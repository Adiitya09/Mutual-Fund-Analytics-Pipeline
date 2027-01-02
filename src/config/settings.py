"""Centralized project path and dataset configuration using pathlib."""

from __future__ import annotations

from pathlib import Path

# Resolve repository root dynamically regardless of the current working directory.
PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
REJECTED_DATA_DIR: Path = DATA_DIR / "rejected"

REPORTS_DIR: Path = PROJECT_ROOT / "reports"
REPORTS_OUTPUT_DIR: Path = REPORTS_DIR / "outputs"
NOTEBOOKS_DIR: Path = PROJECT_ROOT / "notebooks"
SQL_DIR: Path = PROJECT_ROOT / "sql"
TESTS_DIR: Path = PROJECT_ROOT / "tests"

SCHEMA_PATH: Path = SQL_DIR / "schema.sql"
QUERIES_PATH: Path = SQL_DIR / "queries.sql"
DB_DIR: Path = DATA_DIR / "db"
DB_PATH: Path = DB_DIR / "bluestock_mf.db"
DATA_DICTIONARY_PATH: Path = PROJECT_ROOT / "data_dictionary.md"
DEFAULT_LOG_PATH: Path = PROJECT_ROOT / "etl_pipeline.log"

# Day 3 Performance Analytics outputs and constants
FUND_SCORECARD_PATH: Path = REPORTS_OUTPUT_DIR / "fund_scorecard.csv"
ALPHA_BETA_PATH: Path = REPORTS_OUTPUT_DIR / "alpha_beta.csv"
CAGR_COMPARISON_PATH: Path = REPORTS_OUTPUT_DIR / "cagr_comparison.csv"
BENCHMARK_COMPARISON_PNG_PATH: Path = REPORTS_OUTPUT_DIR / "benchmark_comparison.png"
DEFAULT_RISK_FREE_RATE_ANNUAL: float = 0.065  # RBI repo-rate proxy assumption for Day 3 analytics
TRADING_DAYS_PER_YEAR: int = 252

# Day 3 EDA outputs
EDA_CHARTS_DIR: Path = REPORTS_OUTPUT_DIR / "eda_charts"
EDA_FINDINGS_PATH: Path = REPORTS_OUTPUT_DIR / "EDA_findings.md"
EDA_SUMMARY_PATH: Path = REPORTS_OUTPUT_DIR / "EDA_summary.txt"

# Advanced Analytics outputs and thresholds
VAR_CVAR_REPORT_PATH: Path = REPORTS_OUTPUT_DIR / "var_cvar_report.csv"
SIP_CONTINUITY_REPORT_PATH: Path = REPORTS_OUTPUT_DIR / "sip_continuity_report.csv"
ROLLING_SHARPE_CHART_PATH: Path = REPORTS_OUTPUT_DIR / "rolling_sharpe_chart.png"
ADVANCED_ANALYTICS_SUMMARY_PATH: Path = REPORTS_OUTPUT_DIR / "advanced_analytics_summary.md"
ROLLING_SHARPE_WINDOW: int = 90
MIN_SIP_CONTINUITY_TX: int = 6
SIP_AT_RISK_GAP_DAYS: float = 35.0

# Canonical 10 core raw datasets mapped by logical key.
CORE_DATASET_FILES: dict[str, str] = {
    "fund_master": "01_fund_master.csv",
    "nav_history": "02_nav_history.csv",
    "aum_by_fund_house": "03_aum_by_fund_house.csv",
    "monthly_sip_inflows": "04_monthly_sip_inflows.csv",
    "category_inflows": "05_category_inflows.csv",
    "industry_folio_count": "06_industry_folio_count.csv",
    "scheme_performance": "07_scheme_performance.csv",
    "investor_transactions": "08_investor_transactions.csv",
    "portfolio_holdings": "09_portfolio_holdings.csv",
    "benchmark_indices": "10_benchmark_indices.csv",
}

PROCESSED_DATASET_FILES: dict[str, str] = {
    "fund_master": "01_fund_master_clean.csv",
    "nav_history": "02_nav_history_clean.csv",
    "aum_by_fund_house": "03_aum_by_fund_house_clean.csv",
    "monthly_sip_inflows": "04_monthly_sip_inflows_clean.csv",
    "category_inflows": "05_category_inflows_clean.csv",
    "industry_folio_count": "06_industry_folio_count_clean.csv",
    "scheme_performance": "07_scheme_performance_clean.csv",
    "investor_transactions": "08_investor_transactions_clean.csv",
    "portfolio_holdings": "09_portfolio_holdings_clean.csv",
    "benchmark_indices": "10_benchmark_indices_clean.csv",
}


def ensure_directories() -> None:
    """Create standard project output directories if they do not exist."""
    for directory in (
        DATA_DIR,
        RAW_DATA_DIR,
        PROCESSED_DATA_DIR,
        REJECTED_DATA_DIR,
        DB_DIR,
        REPORTS_DIR,
        REPORTS_OUTPUT_DIR,
        SQL_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
