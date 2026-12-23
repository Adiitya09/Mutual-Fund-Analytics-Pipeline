"""Mutual Fund Performance Analytics subpackage (Day 3)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from src.analytics.benchmark_analysis import (
    align_top_funds_and_benchmarks,
    compute_tracking_error,
    plot_benchmark_comparison,
)
from src.analytics.drawdown import compute_drawdowns
from src.analytics.fund_scoring import build_fund_scorecard
from src.analytics.regression import compute_alpha_beta
from src.analytics.returns import (
    compute_cagr_table,
    compute_daily_returns,
    validate_daily_returns,
)
from src.analytics.risk_metrics import compute_risk_metrics
from src.config.settings import (
    ALPHA_BETA_PATH,
    BENCHMARK_COMPARISON_PNG_PATH,
    CAGR_COMPARISON_PATH,
    DEFAULT_RISK_FREE_RATE_ANNUAL,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    TRADING_DAYS_PER_YEAR,
)
from src.utils.logger import get_logger


def run_performance_analytics(
    processed_dir: Path = PROCESSED_DATA_DIR,
    cagr_output_path: Path = CAGR_COMPARISON_PATH,
    alpha_beta_output_path: Path = ALPHA_BETA_PATH,
    scorecard_output_path: Path = FUND_SCORECARD_PATH,
    benchmark_png_path: Path = BENCHMARK_COMPARISON_PNG_PATH,
    annual_rf: float = DEFAULT_RISK_FREE_RATE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Execute the complete Day 3 mutual fund performance analytics workflow."""
    log = logger or get_logger("src.analytics")

    fund_master = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["fund_master"])
    nav_history = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["nav_history"])
    benchmark_indices = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["benchmark_indices"])

    returns_df, returns_meta = compute_daily_returns(nav_history, fund_master_df=fund_master)
    returns_validation = validate_daily_returns(returns_df)
    cagr_df, cagr_summary = compute_cagr_table(nav_history, fund_master, output_path=cagr_output_path)
    risk_df = compute_risk_metrics(
        returns_df,
        fund_master,
        annual_rf=annual_rf,
        trading_days=trading_days,
    )
    alpha_beta_df = compute_alpha_beta(
        returns_df,
        benchmark_indices,
        fund_master,
        benchmark_name="NIFTY100",
        trading_days=trading_days,
        output_path=alpha_beta_output_path,
    )
    drawdown_df, drawdown_series = compute_drawdowns(nav_history, fund_master)
    scorecard_df = build_fund_scorecard(
        fund_master,
        cagr_df,
        risk_df,
        alpha_beta_df,
        drawdown_df,
        output_path=scorecard_output_path,
    )
    aligned_levels, normalized_growth, top5_map = align_top_funds_and_benchmarks(
        scorecard_df,
        nav_history,
        benchmark_indices,
        top_n=5,
        years=3,
    )
    plot_benchmark_comparison(normalized_growth, top5_map, output_path=benchmark_png_path)
    tracking_error_df = compute_tracking_error(aligned_levels, top5_map, trading_days=trading_days)

    log.info(
        "Day 3 analytics complete: %d schemes | %d valid daily returns | scorecard=%s | chart=%s",
        len(fund_master),
        returns_meta["valid_return_rows"],
        scorecard_output_path.name,
        benchmark_png_path.name,
    )

    return {
        "fund_master": fund_master,
        "returns_df": returns_df,
        "returns_meta": returns_meta,
        "returns_validation": returns_validation,
        "cagr_df": cagr_df,
        "cagr_summary": cagr_summary,
        "risk_df": risk_df,
        "alpha_beta_df": alpha_beta_df,
        "drawdown_df": drawdown_df,
        "drawdown_series": drawdown_series,
        "scorecard_df": scorecard_df,
        "aligned_levels": aligned_levels,
        "normalized_growth": normalized_growth,
        "top5_map": top5_map,
        "tracking_error_df": tracking_error_df,
    }


__all__ = [
    "align_top_funds_and_benchmarks",
    "build_fund_scorecard",
    "compute_alpha_beta",
    "compute_cagr_table",
    "compute_daily_returns",
    "compute_drawdowns",
    "compute_risk_metrics",
    "compute_tracking_error",
    "plot_benchmark_comparison",
    "run_performance_analytics",
    "validate_daily_returns",
]
