"""Prepare Star-Schema and Analytical CSV datasets for Power BI Desktop import."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics.advanced import (  # noqa: E402
    compute_investor_cohorts,
    compute_rolling_sharpe,
    compute_sector_hhi,
    select_representative_funds_for_rolling,
)
from src.analytics.returns import compute_daily_returns  # noqa: E402
from src.config.settings import (  # noqa: E402
    ALPHA_BETA_PATH,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    REPORTS_DIR,
    SIP_CONTINUITY_REPORT_PATH,
    VAR_CVAR_REPORT_PATH,
)
from src.database.connection import get_engine  # noqa: E402
from src.utils.logger import get_logger  # noqa: E402


def build_powerbi_prepared_datasets(
    output_dir: Path | None = None,
) -> dict[str, int]:
    """Export clean dimension, fact, and analytics tables into `dashboard/prepared_data/`."""
    target_dir = output_dir or (PROJECT_ROOT / "dashboard" / "prepared_data")
    target_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}

    # 1. Export all 14 normalized star-schema tables directly from SQLite (guarantees FK consistency)
    engine = get_engine()
    star_tables = (
        "dim_fund_houses",
        "dim_funds",
        "dim_investors",
        "dim_date",
        "dim_months",
        "fact_nav_history",
        "fact_aum_by_fund_house",
        "fact_monthly_sip_inflows",
        "fact_category_inflows",
        "fact_industry_folio_count",
        "fact_scheme_performance",
        "fact_investor_transactions",
        "fact_portfolio_holdings",
        "fact_benchmark_indices",
    )
    with engine.connect() as conn:
        for tbl in star_tables:
            df = pd.read_sql_table(tbl, conn)
            df.to_csv(target_dir / f"{tbl}.csv", index=False)
            counts[f"{tbl}.csv"] = int(len(df))

    # 2. Merged Fund Scorecard + CAPM Alpha/Beta + VaR/CVaR + Trading CAGR summary
    scorecard = pd.read_csv(FUND_SCORECARD_PATH)
    alpha_beta = pd.read_csv(ALPHA_BETA_PATH)[
        ["Scheme Code", "R-Squared", "CAPM Jensen Alpha (Annualized)", "Observation Count"]
    ]
    cagr = pd.read_csv(REPORTS_DIR / "cagr_comparison.csv")[
        ["Scheme Code", "1Y CAGR (Trading 252d)", "3Y CAGR (Trading 252d)"]
    ]
    var_cvar = pd.read_csv(VAR_CVAR_REPORT_PATH)[
        [
            "AMFI Code",
            "Risk Grade",
            "VaR 95% (Daily Return)",
            "CVaR 95% (Daily Return)",
            "VaR 95% (Positive Loss)",
            "CVaR 95% (Positive Loss)",
        ]
    ].rename(columns={"AMFI Code": "Scheme Code"})

    agg_risk = (
        scorecard.merge(cagr, on="Scheme Code", how="left")
        .merge(alpha_beta, on="Scheme Code", how="left")
        .merge(var_cvar, on="Scheme Code", how="left")
    )
    agg_risk.to_csv(target_dir / "agg_fund_scorecard_risk.csv", index=False)
    counts["agg_fund_scorecard_risk.csv"] = int(len(agg_risk))

    # 3. Cohorts, SIP Continuity, Rolling 90-Day Sharpe Series, and Sector HHI
    fm = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["nav_history"])
    perf = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["scheme_performance"])
    tx = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["investor_transactions"])
    holdings = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["portfolio_holdings"])

    cohort_df = compute_investor_cohorts(tx, fm)["cohort_summary"]
    cohort_df.to_csv(target_dir / "agg_investor_cohorts.csv", index=False)
    counts["agg_investor_cohorts.csv"] = int(len(cohort_df))

    sip_cont = pd.read_csv(SIP_CONTINUITY_REPORT_PATH)
    sip_cont.to_csv(target_dir / "agg_sip_continuity.csv", index=False)
    counts["agg_sip_continuity.csv"] = int(len(sip_cont))

    hhi_df = compute_sector_hhi(holdings, fm)
    hhi_df.to_csv(target_dir / "agg_sector_hhi.csv", index=False)
    counts["agg_sector_hhi.csv"] = int(len(hhi_df))

    returns_df, _ = compute_daily_returns(nav, fund_master_df=fm)
    rep_funds = select_representative_funds_for_rolling(fm, perf)
    rolling_series, _ = compute_rolling_sharpe(returns_df, rep_funds)
    rolling_series.to_csv(target_dir / "rolling_sharpe_series.csv", index=False)
    counts["rolling_sharpe_series.csv"] = int(len(rolling_series))

    manifest = {
        "status": "Prepared datasets ready for Power BI Desktop import (no headless PBIX binary created)",
        "tables": counts,
    }
    (target_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return counts


def main() -> int:
    """CLI entry point to export star-schema and aggregate CSVs for Power BI Desktop."""
    logger = get_logger("dashboard.prepare_powerbi_data")
    counts = build_powerbi_prepared_datasets()
    logger.info(
        "Prepared %d Power BI CSV datasets in dashboard/prepared_data/ (%d rows total)",
        len(counts),
        sum(counts.values()),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
