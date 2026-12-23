"""Composite Fund Scorecard (0-100) combining CAGR, Sharpe, Alpha, Expense Ratio, and Drawdown."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SCORECARD_WEIGHTS: dict[str, float] = {
    "CAGR Score": 0.30,
    "Sharpe Score": 0.25,
    "Alpha Score": 0.20,
    "Expense Ratio Score": 0.15,
    "Drawdown Score": 0.10,
}


def normalize_rank_score(series: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Convert numeric values to normalized 0-100 rank scores where rank 1 = 100.0.

    Missing values remain ``NaN`` (never silently replaced with zero).
    """
    result = pd.Series(np.nan, index=series.index, dtype="float64")
    valid = series.dropna()
    n = len(valid)
    if n == 0:
        return result
    if n == 1:
        result.loc[valid.index] = 100.0
        return result

    ranks = valid.rank(ascending=not higher_is_better, method="min")
    scores = 100.0 * (n - ranks) / (n - 1)
    result.loc[valid.index] = scores.clip(0.0, 100.0)
    return result


def build_fund_scorecard(
    fund_master_df: pd.DataFrame,
    cagr_df: pd.DataFrame,
    risk_df: pd.DataFrame,
    alpha_beta_df: pd.DataFrame,
    drawdown_df: pd.DataFrame,
    output_path: Path | None = None,
) -> pd.DataFrame:
    """Merge performance metrics, compute normalized component scores and 0-100 Composite Score."""
    base = fund_master_df[["amfi_code", "scheme_name", "expense_ratio_pct"]].rename(
        columns={
            "amfi_code": "Scheme Code",
            "scheme_name": "Fund Name",
            "expense_ratio_pct": "Expense Ratio",
        }
    ).copy()
    base["Scheme Code"] = base["Scheme Code"].astype("int64")

    merged = (
        base.merge(cagr_df[["Scheme Code", "1Y CAGR", "3Y CAGR", "5Y CAGR"]], on="Scheme Code", how="left")
        .merge(risk_df[["Scheme Code", "Sharpe Ratio", "Sortino Ratio"]], on="Scheme Code", how="left")
        .merge(alpha_beta_df[["Scheme Code", "Annualized Alpha", "Beta"]], on="Scheme Code", how="left")
        .merge(drawdown_df[["Scheme Code", "Maximum Drawdown"]], on="Scheme Code", how="left")
    )

    merged["CAGR Score"] = normalize_rank_score(merged["3Y CAGR"], higher_is_better=True)
    merged["Sharpe Score"] = normalize_rank_score(merged["Sharpe Ratio"], higher_is_better=True)
    merged["Alpha Score"] = normalize_rank_score(merged["Annualized Alpha"], higher_is_better=True)
    merged["Expense Ratio Score"] = normalize_rank_score(merged["Expense Ratio"], higher_is_better=False)
    merged["Drawdown Score"] = normalize_rank_score(merged["Maximum Drawdown"], higher_is_better=True)

    score_cols = list(SCORECARD_WEIGHTS.keys())
    complete_mask = merged[score_cols].notna().all(axis=1)
    merged["Composite Score"] = np.nan
    merged.loc[complete_mask, "Composite Score"] = sum(
        merged.loc[complete_mask, col] * weight for col, weight in SCORECARD_WEIGHTS.items()
    ).clip(0.0, 100.0)

    merged = merged.sort_values(
        ["Composite Score", "3Y CAGR", "Sharpe Ratio"],
        ascending=[False, False, False],
        na_position="last",
    ).reset_index(drop=True)

    merged["Rank"] = merged["Composite Score"].rank(ascending=False, method="min").astype("Int64")

    required_order = [
        "Rank",
        "Scheme Code",
        "Fund Name",
        "1Y CAGR",
        "3Y CAGR",
        "5Y CAGR",
        "Sharpe Ratio",
        "Sortino Ratio",
        "Annualized Alpha",
        "Beta",
        "Maximum Drawdown",
        "Expense Ratio",
        "CAGR Score",
        "Sharpe Score",
        "Alpha Score",
        "Expense Ratio Score",
        "Drawdown Score",
        "Composite Score",
    ]
    scorecard = merged[required_order].copy()

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        scorecard.to_csv(output_path, index=False)

    return scorecard
