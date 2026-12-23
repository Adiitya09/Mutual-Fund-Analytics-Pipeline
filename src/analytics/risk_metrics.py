"""Annualized Sharpe Ratio and Sortino Ratio analytics."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.config.settings import DEFAULT_RISK_FREE_RATE_ANNUAL, TRADING_DAYS_PER_YEAR


def daily_risk_free_rate(
    annual_rf: float = DEFAULT_RISK_FREE_RATE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """Convert an annual risk-free rate into an equivalent daily compounded rate."""
    return float((1.0 + annual_rf) ** (1.0 / trading_days) - 1.0)


def compute_risk_metrics(
    returns_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    annual_rf: float = DEFAULT_RISK_FREE_RATE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = 30,
    min_downside_obs: int = 2,
) -> pd.DataFrame:
    """Compute annualized Sharpe and Sortino ratios for all funds.

    Downside Deviation uses MAR = 0 on daily excess returns:
    ``DD = sqrt((1 / N) * sum(min(0, excess_return)^2))``.
    Only negative daily excess returns contribute to the downside squared sum.
    """
    rf_daily = daily_risk_free_rate(annual_rf=annual_rf, trading_days=trading_days)
    valid = returns_df.dropna(subset=["daily_return"]).copy()
    valid["amfi_code"] = valid["amfi_code"].astype("int64")
    grouped = {code: grp for code, grp in valid.groupby("amfi_code", sort=False)}

    rows: list[dict[str, Any]] = []
    for _, fm_row in fund_master_df.sort_values("amfi_code").iterrows():
        code = int(fm_row["amfi_code"])
        name = str(fm_row["scheme_name"])
        category = str(fm_row["category"]) if "category" in fm_row else ""
        sub_category = str(fm_row["sub_category"]) if "sub_category" in fm_row else ""
        plan = str(fm_row["plan"]) if "plan" in fm_row else ""

        s_df = grouped.get(code)
        if s_df is None or len(s_df) < min_obs:
            rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": name,
                    "Category": category,
                    "Sub-Category": sub_category,
                    "Plan": plan,
                    "Observation Count": 0 if s_df is None else int(len(s_df)),
                    "Mean Daily Return": np.nan,
                    "Mean Daily Excess Return": np.nan,
                    "Annualized Volatility": np.nan,
                    "Downside Deviation": np.nan,
                    "Downside Obs Count": 0,
                    "Sharpe Ratio": np.nan,
                    "Sortino Ratio": np.nan,
                }
            )
            continue

        daily_ret = s_df["daily_return"].to_numpy(dtype=float)
        excess = daily_ret - rf_daily
        mean_ret = float(np.mean(daily_ret))
        mean_excess = float(np.mean(excess))
        std_daily = float(np.std(daily_ret, ddof=1))
        ann_vol = float(std_daily * np.sqrt(trading_days))

        sharpe = float((mean_excess / std_daily) * np.sqrt(trading_days)) if std_daily > 0 else np.nan

        neg_excess = excess[excess < 0.0]
        downside_count = int(len(neg_excess))
        if downside_count < min_downside_obs:
            downside_dev = np.nan
            sortino = np.nan
        else:
            # MAR = 0 for daily excess returns; sum negative excess squares over N observations
            downside_dev = float(np.sqrt(np.sum(np.square(neg_excess)) / len(excess)))
            sortino = float((mean_excess / downside_dev) * np.sqrt(trading_days)) if downside_dev > 0 else np.nan

        rows.append(
            {
                "Scheme Code": code,
                "Fund Name": name,
                "Category": category,
                "Sub-Category": sub_category,
                "Plan": plan,
                "Observation Count": int(len(daily_ret)),
                "Mean Daily Return": mean_ret,
                "Mean Daily Excess Return": mean_excess,
                "Annualized Volatility": ann_vol,
                "Downside Deviation": downside_dev,
                "Downside Obs Count": downside_count,
                "Sharpe Ratio": sharpe,
                "Sortino Ratio": sortino,
            }
        )

    risk_df = pd.DataFrame(rows)
    risk_df["Sharpe Rank"] = risk_df["Sharpe Ratio"].rank(ascending=False, method="min").astype("Int64")
    risk_df["Sortino Rank"] = risk_df["Sortino Ratio"].rank(ascending=False, method="min").astype("Int64")
    return risk_df.sort_values(["Sharpe Rank", "Scheme Code"], na_position="last").reset_index(drop=True)
