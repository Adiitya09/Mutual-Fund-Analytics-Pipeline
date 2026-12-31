"""OLS regression for fund Alpha, Beta, and R-Squared against Nifty 100."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import linregress

from src.analytics.risk_metrics import daily_risk_free_rate
from src.config.settings import DEFAULT_RISK_FREE_RATE_ANNUAL, TRADING_DAYS_PER_YEAR


def compute_benchmark_daily_returns(
    benchmark_df: pd.DataFrame,
    index_name: str = "NIFTY100",
) -> pd.DataFrame:
    """Extract a single benchmark index and compute valid daily returns."""
    sub = benchmark_df.loc[benchmark_df["index_name"] == index_name, ["date", "close_value"]].copy()
    if sub.empty:
        raise ValueError(f"Benchmark index '{index_name}' not found in benchmark dataset.")

    sub["date_dt"] = pd.to_datetime(sub["date"], errors="coerce")
    sub["close_value"] = pd.to_numeric(sub["close_value"], errors="coerce")
    sub = sub.loc[sub["date_dt"].notna() & sub["close_value"].notna() & (sub["close_value"] > 0)].copy()
    sub = sub.sort_values("date_dt").drop_duplicates(subset=["date_dt"], keep="first").reset_index(drop=True)
    sub["benchmark_return"] = sub["close_value"].pct_change()
    sub["date"] = sub["date_dt"].dt.strftime("%Y-%m-%d")
    return sub.dropna(subset=["benchmark_return"]).reset_index(drop=True)


def compute_alpha_beta(
    returns_df: pd.DataFrame,
    benchmark_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    benchmark_name: str = "NIFTY100",
    min_obs: int = 252,
    annual_rf: float = DEFAULT_RISK_FREE_RATE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    output_path: Path | None = None,
) -> pd.DataFrame:
    """Run OLS regression for Beta, market-model Alpha, and CAPM Jensen's Alpha (Rf-adjusted)."""
    bmk_ret = compute_benchmark_daily_returns(benchmark_df, index_name=benchmark_name)[
        ["date", "benchmark_return"]
    ]
    fund_ret = returns_df.dropna(subset=["daily_return"])[["amfi_code", "date", "daily_return"]].copy()
    fund_ret["amfi_code"] = fund_ret["amfi_code"].astype("int64")
    grouped = {code: grp for code, grp in fund_ret.groupby("amfi_code", sort=False)}
    rf_daily = daily_risk_free_rate(annual_rf=annual_rf, trading_days=trading_days)

    rows: list[dict[str, Any]] = []
    for _, fm_row in fund_master_df.sort_values("amfi_code").iterrows():
        code = int(fm_row["amfi_code"])
        name = str(fm_row["scheme_name"])
        s_df = grouped.get(code)
        if s_df is None or s_df.empty:
            rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": name,
                    "Beta": np.nan,
                    "Daily Alpha": np.nan,
                    "Annualized Alpha": np.nan,
                    "CAPM Jensen Alpha (Annualized)": np.nan,
                    "R-Squared": np.nan,
                    "Observation Count": 0,
                }
            )
            continue

        paired = s_df.merge(bmk_ret, on="date", how="inner").dropna(subset=["daily_return", "benchmark_return"])
        obs_count = int(len(paired))

        if obs_count < min_obs or paired["benchmark_return"].nunique() < 2:
            rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": name,
                    "Beta": np.nan,
                    "Daily Alpha": np.nan,
                    "Annualized Alpha": np.nan,
                    "CAPM Jensen Alpha (Annualized)": np.nan,
                    "R-Squared": np.nan,
                    "Observation Count": obs_count,
                }
            )
            continue

        x_bmk = paired["benchmark_return"].to_numpy(dtype=float)
        y_fund = paired["daily_return"].to_numpy(dtype=float)
        reg = linregress(x=x_bmk, y=y_fund)
        beta = float(reg.slope)
        daily_alpha = float(reg.intercept)
        ann_alpha = float(daily_alpha * trading_days)
        jensen_reg = linregress(x=x_bmk - rf_daily, y=y_fund - rf_daily)
        capm_jensen_ann_alpha = float(jensen_reg.intercept * trading_days)
        r_squared = float(reg.rvalue ** 2)

        rows.append(
            {
                "Scheme Code": code,
                "Fund Name": name,
                "Beta": beta,
                "Daily Alpha": daily_alpha,
                "Annualized Alpha": ann_alpha,
                "CAPM Jensen Alpha (Annualized)": capm_jensen_ann_alpha,
                "R-Squared": r_squared,
                "Observation Count": obs_count,
            }
        )

    alpha_beta_df = pd.DataFrame(rows)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        alpha_beta_df.to_csv(output_path, index=False)

    return alpha_beta_df
