"""Rule-based Mutual Fund Recommender grounded in historical risk-grade and Sharpe metrics.

Disclaimer: This module is an educational, rule-based analytical demonstration and does
not constitute personalized financial or investment advice.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.analytics.advanced import compute_historical_var_cvar
from src.analytics.returns import compute_daily_returns
from src.config.settings import (
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    VAR_CVAR_REPORT_PATH,
)

# Exact 1:1 mapping derived from actual risk_grade values in 07_scheme_performance_clean.csv.
# Dataset also includes 'Moderately High' (4 schemes) and 'Very High' (6 schemes), which are
# kept distinct so Low/Moderate/High strictly return only schemes matching that exact grade.
RISK_APPETITE_MAPPING: dict[str, tuple[str, ...]] = {
    "low": ("Low",),
    "moderate": ("Moderate",),
    "high": ("High",),
}


def load_recommender_dataset(
    processed_dir: Path = PROCESSED_DATA_DIR,
    scorecard_path: Path = FUND_SCORECARD_PATH,
    var_cvar_path: Path = VAR_CVAR_REPORT_PATH,
) -> pd.DataFrame:
    """Assemble unified fund metadata, Sharpe, 3Y CAGR, and VaR/CVaR metrics."""
    fund_master = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["fund_master"])
    perf = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["scheme_performance"])

    base = fund_master[["amfi_code", "scheme_name", "category", "sub_category", "risk_category"]].merge(
        perf[["amfi_code", "risk_grade"]],
        on="amfi_code",
        how="left",
    )
    base["risk_grade"] = base["risk_grade"].fillna(base["risk_category"])

    if scorecard_path.exists():
        sc = pd.read_csv(scorecard_path)[["Scheme Code", "Sharpe Ratio", "3Y CAGR"]].rename(
            columns={"Scheme Code": "amfi_code"}
        )
        base = base.merge(sc, on="amfi_code", how="left")
    else:
        base["Sharpe Ratio"] = pd.NA
        base["3Y CAGR"] = pd.NA

    if var_cvar_path.exists():
        vc = pd.read_csv(var_cvar_path)[["AMFI Code", "VaR 95% (Daily Return)", "CVaR 95% (Daily Return)"]].rename(
            columns={"AMFI Code": "amfi_code"}
        )
    else:
        nav_history = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["nav_history"])
        returns_df, _ = compute_daily_returns(nav_history, fund_master_df=fund_master)
        vc = compute_historical_var_cvar(returns_df, fund_master, perf_df=perf)[
            ["AMFI Code", "VaR 95% (Daily Return)", "CVaR 95% (Daily Return)"]
        ].rename(columns={"AMFI Code": "amfi_code"})

    return base.merge(vc, on="amfi_code", how="left")


def recommend_funds(
    risk_appetite: str,
    top_n: int = 3,
    metrics_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Recommend top mutual funds matching ``risk_appetite`` ('Low', 'Moderate', or 'High').

    Args:
        risk_appetite: User risk profile (``'Low'``, ``'Moderate'``, or ``'High'``).
        top_n: Maximum number of funds to return (default ``3``).
        metrics_df: Optional preloaded fund metrics DataFrame for reuse or unit testing.

    Returns:
        DataFrame with exact columns: ``Rank``, ``Scheme name``, ``AMFI code``, ``Category``,
        ``Risk grade``, ``Sharpe ratio``, ``3-year CAGR``, ``Historical VaR (95%)``,
        and ``Historical CVaR (95%)``.
    """
    if not isinstance(risk_appetite, str) or not risk_appetite.strip():
        raise ValueError("risk_appetite must be a non-empty string ('Low', 'Moderate', or 'High').")

    normalized_key = risk_appetite.strip().lower()
    if normalized_key not in RISK_APPETITE_MAPPING:
        raise ValueError(
            f"Unsupported risk_appetite={risk_appetite!r}. Expected one of: Low, Moderate, High."
        )
    if top_n <= 0:
        raise ValueError("top_n must be a positive integer.")

    allowed_grades = RISK_APPETITE_MAPPING[normalized_key]
    df = load_recommender_dataset() if metrics_df is None else metrics_df.copy()

    filtered = df.loc[df["risk_grade"].isin(allowed_grades)].copy()
    filtered["Sharpe Ratio"] = pd.to_numeric(filtered["Sharpe Ratio"], errors="coerce")
    eligible = filtered.dropna(subset=["Sharpe Ratio"]).sort_values(
        ["Sharpe Ratio", "amfi_code"],
        ascending=[False, True],
    ).head(top_n).reset_index(drop=True)

    output_cols = [
        "Rank",
        "Scheme name",
        "AMFI code",
        "Category",
        "Risk grade",
        "Sharpe ratio",
        "3-year CAGR",
        "Historical VaR (95%)",
        "Historical CVaR (95%)",
    ]
    if eligible.empty:
        return pd.DataFrame(columns=output_cols)

    result = pd.DataFrame(
        {
            "Rank": range(1, len(eligible) + 1),
            "Scheme name": eligible["scheme_name"].astype(str),
            "AMFI code": eligible["amfi_code"].astype("int64"),
            "Category": eligible["category"].astype(str),
            "Risk grade": eligible["risk_grade"].astype(str),
            "Sharpe ratio": eligible["Sharpe Ratio"].astype("float64"),
            "3-year CAGR": pd.to_numeric(eligible["3Y CAGR"], errors="coerce"),
            "Historical VaR (95%)": pd.to_numeric(eligible["VaR 95% (Daily Return)"], errors="coerce"),
            "Historical CVaR (95%)": pd.to_numeric(eligible["CVaR 95% (Daily Return)"], errors="coerce"),
        }
    )
    return result[output_cols]
