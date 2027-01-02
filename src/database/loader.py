"""Load cleaned datasets into the SQLite star schema via SQLAlchemy."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

from src.config.database_config import CHUNK_SIZE
from src.config.settings import SCHEMA_PATH
from src.database.connection import execute_sql_script, get_engine
from src.utils.logger import get_logger


def _build_dim_fund_houses(cleaned_data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    houses: set[str] = set()
    if "fund_master" in cleaned_data:
        houses.update(cleaned_data["fund_master"]["fund_house"].dropna().unique())
    if "aum_by_fund_house" in cleaned_data:
        houses.update(cleaned_data["aum_by_fund_house"]["fund_house"].dropna().unique())
    return pd.DataFrame({"fund_house": sorted(houses)})


def _build_dim_investors(transactions_df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "investor_id",
        "state",
        "city",
        "city_tier",
        "age_group",
        "gender",
        "annual_income_lakh",
    ]
    return (
        transactions_df[cols]
        .drop_duplicates(subset=["investor_id"], keep="first")
        .sort_values("investor_id")
        .reset_index(drop=True)
    )


def _build_dim_date(cleaned_data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    dates: set[str] = set()
    date_sources = [
        ("nav_history", "date"),
        ("aum_by_fund_house", "date"),
        ("investor_transactions", "transaction_date"),
        ("portfolio_holdings", "portfolio_date"),
        ("benchmark_indices", "date"),
    ]
    for key, col in date_sources:
        if key in cleaned_data and col in cleaned_data[key].columns:
            dates.update(cleaned_data[key][col].dropna().astype(str).unique())

    sorted_dates = sorted(dates)
    dt = pd.to_datetime(sorted_dates, format="%Y-%m-%d")
    return pd.DataFrame(
        {
            "date": sorted_dates,
            "year": dt.year.astype("int64"),
            "month": dt.month.astype("int64"),
            "day": dt.day.astype("int64"),
            "quarter": dt.quarter.astype("int64"),
            "month_key": dt.strftime("%Y-%m"),
            "day_of_week": dt.day_name(),
            "is_weekend": (dt.dayofweek >= 5).astype("int64"),
        }
    )


def _build_dim_months(cleaned_data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    months: set[str] = set()
    for key in ("monthly_sip_inflows", "category_inflows", "industry_folio_count"):
        if key in cleaned_data and "month" in cleaned_data[key].columns:
            months.update(cleaned_data[key]["month"].dropna().astype(str).unique())

    sorted_months = sorted(months)
    dt = pd.to_datetime(sorted_months, format="%Y-%m")
    indian_fys = [
        f"FY{y}-{(y + 1) % 100:02d}" if m >= 4 else f"FY{y - 1}-{y % 100:02d}"
        for y, m in zip(dt.year, dt.month)
    ]
    return pd.DataFrame(
        {
            "month": sorted_months,
            "year": dt.year.astype("int64"),
            "month_num": dt.month.astype("int64"),
            "quarter": [f"Q{q}" for q in dt.quarter],
            "indian_fy": indian_fys,
        }
    )


def load_star_schema(
    cleaned_data: dict[str, pd.DataFrame],
    engine: Engine | None = None,
    schema_path: Path = SCHEMA_PATH,
    views_dir: Path | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, int]:
    """Create schema, load all dimension and fact tables, and create analytical views."""
    log = logger or get_logger("src.database.loader")
    db_engine = engine or get_engine()

    # Step 1: Execute DDL schema
    execute_sql_script(db_engine, schema_path, logger=log)

    # Step 2: Prepare normalized dimension and fact frames
    dim_fund_houses = _build_dim_fund_houses(cleaned_data)
    dim_funds = cleaned_data["fund_master"].copy()
    dim_investors = _build_dim_investors(cleaned_data["investor_transactions"])
    dim_date = _build_dim_date(cleaned_data)
    dim_months = _build_dim_months(cleaned_data)

    fact_nav = cleaned_data["nav_history"][["amfi_code", "date", "nav"]].copy()
    fact_aum = cleaned_data["aum_by_fund_house"][
        ["date", "fund_house", "aum_lakh_crore", "aum_crore", "num_schemes"]
    ].copy()
    fact_sip = cleaned_data["monthly_sip_inflows"][
        [
            "month",
            "sip_inflow_crore",
            "active_sip_accounts_crore",
            "new_sip_accounts_lakh",
            "sip_aum_lakh_crore",
            "yoy_growth_pct",
        ]
    ].copy()
    fact_cat = cleaned_data["category_inflows"][
        ["month", "category", "net_inflow_crore"]
    ].copy()
    fact_folio = cleaned_data["industry_folio_count"][
        [
            "month",
            "total_folios_crore",
            "equity_folios_crore",
            "debt_folios_crore",
            "hybrid_folios_crore",
            "others_folios_crore",
        ]
    ].copy()

    fact_perf = cleaned_data["scheme_performance"].rename(
        columns={"category": "sub_category"}
    )[
        [
            "amfi_code",
            "sub_category",
            "return_1yr_pct",
            "return_3yr_pct",
            "return_5yr_pct",
            "benchmark_3yr_pct",
            "alpha",
            "beta",
            "sharpe_ratio",
            "sortino_ratio",
            "std_dev_ann_pct",
            "max_drawdown_pct",
            "aum_crore",
            "expense_ratio_pct",
            "morningstar_rating",
            "risk_grade",
        ]
    ].copy()

    fact_tx = cleaned_data["investor_transactions"][
        [
            "investor_id",
            "transaction_date",
            "amfi_code",
            "transaction_type",
            "amount_inr",
            "payment_mode",
            "kyc_status",
        ]
    ].copy()

    fact_holdings = cleaned_data["portfolio_holdings"][
        [
            "amfi_code",
            "stock_symbol",
            "stock_name",
            "sector",
            "weight_pct",
            "market_value_cr",
            "current_price_inr",
            "portfolio_date",
        ]
    ].copy()

    fact_benchmarks = cleaned_data["benchmark_indices"][
        ["date", "index_name", "close_value"]
    ].copy()

    load_plan: list[tuple[str, pd.DataFrame]] = [
        ("dim_fund_houses", dim_fund_houses),
        ("dim_funds", dim_funds),
        ("dim_investors", dim_investors),
        ("dim_date", dim_date),
        ("dim_months", dim_months),
        ("fact_nav_history", fact_nav),
        ("fact_aum_by_fund_house", fact_aum),
        ("fact_monthly_sip_inflows", fact_sip),
        ("fact_category_inflows", fact_cat),
        ("fact_industry_folio_count", fact_folio),
        ("fact_scheme_performance", fact_perf),
        ("fact_investor_transactions", fact_tx),
        ("fact_portfolio_holdings", fact_holdings),
        ("fact_benchmark_indices", fact_benchmarks),
    ]

    row_counts: dict[str, int] = {}
    with db_engine.begin() as conn:
        for table_name, df in load_plan:
            df.to_sql(
                table_name,
                con=conn,
                if_exists="append",
                index=False,
                chunksize=CHUNK_SIZE,
            )
            row_counts[table_name] = int(len(df))
            log.info("Inserted %-28s : %d rows", table_name, len(df))

    # Step 3: Optionally execute supplemental SQL view files if provided
    if views_dir is not None and views_dir.exists():
        for view_sql in sorted(views_dir.glob("*.sql")):
            execute_sql_script(db_engine, view_sql, logger=log)

    return row_counts
