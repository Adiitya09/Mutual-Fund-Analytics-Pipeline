"""Daily return calculation, validation, and multi-horizon CAGR analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def compute_daily_returns(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Calculate per-scheme daily percentage returns without forward-filling missing NAVs.

    Args:
        nav_df: DataFrame with at least ``amfi_code``, ``date``, and ``nav``.
        fund_master_df: Optional fund metadata to attach ``scheme_name`` and ``category``.

    Returns:
        Tuple of ``(returns_df, metadata_dict)``.
    """
    required_cols = {"amfi_code", "date", "nav"}
    missing_cols = required_cols - set(nav_df.columns)
    if missing_cols:
        raise ValueError(f"NAV DataFrame missing required columns: {sorted(missing_cols)}")

    work = nav_df[["amfi_code", "date", "nav"]].copy()
    work["amfi_code"] = pd.to_numeric(work["amfi_code"], errors="coerce")
    work["date_dt"] = pd.to_datetime(work["date"], errors="coerce")
    work["nav"] = pd.to_numeric(work["nav"], errors="coerce")

    invalid_nav_count = int((work["nav"].isna() | (work["nav"] <= 0)).sum())
    invalid_date_count = int(work["date_dt"].isna().sum())

    # Preserve input unmodified; inspect duplicate (amfi_code, date) pairs before return math.
    valid = work.loc[
        work["amfi_code"].notna()
        & work["date_dt"].notna()
        & work["nav"].notna()
        & (work["nav"] > 0)
    ].copy()
    valid["amfi_code"] = valid["amfi_code"].astype("int64")
    valid = valid.sort_values(["amfi_code", "date_dt"]).reset_index(drop=True)

    duplicate_key_count = int(valid.duplicated(subset=["amfi_code", "date_dt"]).sum())
    if duplicate_key_count > 0:
        valid = valid.drop_duplicates(subset=["amfi_code", "date_dt"], keep="first").reset_index(drop=True)

    # Calculate returns strictly within each scheme using previous valid NAV (no ffill).
    valid["daily_return"] = valid.groupby("amfi_code", sort=False)["nav"].pct_change()
    valid["date"] = valid["date_dt"].dt.strftime("%Y-%m-%d")

    if fund_master_df is not None and not fund_master_df.empty:
        meta_cols = [c for c in ("amfi_code", "scheme_name", "fund_house", "category", "sub_category", "plan") if c in fund_master_df.columns]
        meta = fund_master_df[meta_cols].drop_duplicates(subset=["amfi_code"]).copy()
        meta["amfi_code"] = meta["amfi_code"].astype("int64")
        valid = valid.merge(meta, on="amfi_code", how="left")

    meta_info = {
        "input_rows": int(len(nav_df)),
        "valid_nav_rows": int(len(valid)),
        "invalid_nav_rows_excluded": invalid_nav_count,
        "invalid_date_rows_excluded": invalid_date_count,
        "duplicate_scheme_date_rows": duplicate_key_count,
        "schemes_count": int(valid["amfi_code"].nunique()),
        "valid_return_rows": int(valid["daily_return"].notna().sum()),
    }
    return valid, meta_info


def validate_daily_returns(
    returns_df: pd.DataFrame,
    outlier_threshold: float = 0.05,
) -> dict[str, Any]:
    """Validate daily returns and compute distribution summary statistics."""
    ret_all = returns_df["daily_return"]
    is_numeric = bool(pd.api.types.is_numeric_dtype(ret_all))
    inf_count = int(np.isinf(ret_all.dropna()).sum()) if is_numeric else 0
    nan_count = int(ret_all.isna().sum())

    valid_ret = ret_all.replace([np.inf, -np.inf], np.nan).dropna()
    outliers_df = returns_df.loc[returns_df["daily_return"].abs() > outlier_threshold].copy()

    stats = {
        "is_numeric": is_numeric,
        "total_rows": int(len(returns_df)),
        "valid_return_count": int(len(valid_ret)),
        "nan_count": nan_count,
        "inf_count": inf_count,
        "extreme_move_count": int(len(outliers_df)),
        "outlier_threshold": float(outlier_threshold),
        "mean": float(valid_ret.mean()) if not valid_ret.empty else np.nan,
        "median": float(valid_ret.median()) if not valid_ret.empty else np.nan,
        "std": float(valid_ret.std(ddof=1)) if len(valid_ret) > 1 else np.nan,
        "min": float(valid_ret.min()) if not valid_ret.empty else np.nan,
        "max": float(valid_ret.max()) if not valid_ret.empty else np.nan,
        "p01": float(valid_ret.quantile(0.01)) if not valid_ret.empty else np.nan,
        "p99": float(valid_ret.quantile(0.99)) if not valid_ret.empty else np.nan,
    }
    return {"stats": stats, "outliers": outliers_df}


def _select_horizon_cagr(
    scheme_df: pd.DataFrame,
    years: int,
    max_start_gap_days: int = 7,
    trading_days_per_year: int = 252,
) -> tuple[float, float, int | None, str | None]:
    """Compute both calendar-elapsed CAGR and 252-trading-day CAGR for a lookback horizon.

    Returns ``(calendar_cagr, trading_252_cagr, trading_day_count, start_date_str)``.
    Returns ``(np.nan, np.nan, None, None)`` when history is shorter than the required horizon.
    """
    if len(scheme_df) < 2:
        return np.nan, np.nan, None, None

    earliest_dt = scheme_df["date_dt"].iloc[0]
    end_pos = len(scheme_df) - 1
    end_dt = scheme_df["date_dt"].iloc[end_pos]
    nav_end = float(scheme_df["nav"].iloc[end_pos])
    target_start_dt = end_dt - pd.DateOffset(years=years)

    # Enforce sufficient historical span: never calculate N-year CAGR using < N years of data.
    # Allow up to 4 days slack only for weekend/holiday alignment around the exact N-year boundary.
    if earliest_dt > target_start_dt + pd.DateOffset(days=4):
        return np.nan, np.nan, None, None

    diffs = (scheme_df["date_dt"] - target_start_dt).abs()
    nearest_pos = int(diffs.to_numpy().argmin())
    nearest_gap = int(diffs.iloc[nearest_pos].days)
    if nearest_gap > max_start_gap_days:
        return np.nan, np.nan, None, None

    start_dt = scheme_df["date_dt"].iloc[nearest_pos]
    nav_start = float(scheme_df["nav"].iloc[nearest_pos])
    elapsed_days = int((end_dt - start_dt).days)
    trading_periods = int(end_pos - nearest_pos)
    if elapsed_days < (years * 365 - 4) or trading_periods <= 0 or nav_start <= 0 or nav_end <= 0:
        return np.nan, np.nan, None, None

    actual_years = elapsed_days / 365.25
    cal_cagr = (nav_end / nav_start) ** (1.0 / actual_years) - 1.0
    trading_cagr = (nav_end / nav_start) ** (float(trading_days_per_year) / float(trading_periods)) - 1.0
    return float(cal_cagr), float(trading_cagr), trading_periods, start_dt.strftime("%Y-%m-%d")


def compute_cagr_table(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    output_path: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compute 1Y, 3Y, and 5Y CAGR for all schemes and summarize coverage and extremes."""
    clean_nav = nav_df[["amfi_code", "date", "nav"]].copy()
    clean_nav["amfi_code"] = pd.to_numeric(clean_nav["amfi_code"], errors="coerce")
    clean_nav["date_dt"] = pd.to_datetime(clean_nav["date"], errors="coerce")
    clean_nav["nav"] = pd.to_numeric(clean_nav["nav"], errors="coerce")
    clean_nav = clean_nav.loc[
        clean_nav["amfi_code"].notna()
        & clean_nav["date_dt"].notna()
        & clean_nav["nav"].notna()
        & (clean_nav["nav"] > 0)
    ].copy()
    clean_nav["amfi_code"] = clean_nav["amfi_code"].astype("int64")
    clean_nav = clean_nav.sort_values(["amfi_code", "date_dt"]).drop_duplicates(
        subset=["amfi_code", "date_dt"], keep="first"
    )

    grouped = {code: grp.reset_index(drop=True) for code, grp in clean_nav.groupby("amfi_code", sort=False)}
    rows: list[dict[str, Any]] = []

    for _, fm_row in fund_master_df.sort_values("amfi_code").iterrows():
        code = int(fm_row["amfi_code"])
        scheme_name = str(fm_row["scheme_name"])
        category = str(fm_row["category"]) if "category" in fm_row else ""
        sub_category = str(fm_row["sub_category"]) if "sub_category" in fm_row else ""
        plan = str(fm_row["plan"]) if "plan" in fm_row else ""

        s_df = grouped.get(code)
        if s_df is None or s_df.empty:
            rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": scheme_name,
                    "Category": category,
                    "Sub-Category": sub_category,
                    "Plan": plan,
                    "1Y CAGR": np.nan,
                    "3Y CAGR": np.nan,
                    "5Y CAGR": np.nan,
                    "1Y CAGR (Trading 252d)": np.nan,
                    "3Y CAGR (Trading 252d)": np.nan,
                    "5Y CAGR (Trading 252d)": np.nan,
                    "Trading Days (1Y)": np.nan,
                    "Trading Days (3Y)": np.nan,
                    "Trading Days (5Y)": np.nan,
                    "History Start": None,
                    "History End": None,
                    "History Years": 0.0,
                }
            )
            continue

        cagr_1y, tcagr_1y, td_1y, _ = _select_horizon_cagr(s_df, 1)
        cagr_3y, tcagr_3y, td_3y, _ = _select_horizon_cagr(s_df, 3)
        cagr_5y, tcagr_5y, td_5y, _ = _select_horizon_cagr(s_df, 5)
        start_dt = s_df["date_dt"].iloc[0]
        end_dt = s_df["date_dt"].iloc[-1]

        rows.append(
            {
                "Scheme Code": code,
                "Fund Name": scheme_name,
                "Category": category,
                "Sub-Category": sub_category,
                "Plan": plan,
                "1Y CAGR": cagr_1y,
                "3Y CAGR": cagr_3y,
                "5Y CAGR": cagr_5y,
                "1Y CAGR (Trading 252d)": tcagr_1y,
                "3Y CAGR (Trading 252d)": tcagr_3y,
                "5Y CAGR (Trading 252d)": tcagr_5y,
                "Trading Days (1Y)": td_1y if td_1y is not None else np.nan,
                "Trading Days (3Y)": td_3y if td_3y is not None else np.nan,
                "Trading Days (5Y)": td_5y if td_5y is not None else np.nan,
                "History Start": start_dt.strftime("%Y-%m-%d"),
                "History End": end_dt.strftime("%Y-%m-%d"),
                "History Years": round(float((end_dt - start_dt).days / 365.25), 3),
            }
        )

    cagr_df = pd.DataFrame(rows)

    summary: dict[str, Any] = {"horizons": {}, "category_summary": pd.DataFrame()}
    for col in ("1Y CAGR", "3Y CAGR", "5Y CAGR"):
        valid = cagr_df.dropna(subset=[col])
        if valid.empty:
            summary["horizons"][col] = {
                "available_count": 0,
                "missing_count": int(len(cagr_df)),
                "best_fund": None,
                "best_cagr": np.nan,
                "worst_fund": None,
                "worst_cagr": np.nan,
                "mean": np.nan,
                "median": np.nan,
            }
        else:
            best_row = valid.loc[valid[col].idxmax()]
            worst_row = valid.loc[valid[col].idxmin()]
            summary["horizons"][col] = {
                "available_count": int(len(valid)),
                "missing_count": int(len(cagr_df) - len(valid)),
                "best_fund": str(best_row["Fund Name"]),
                "best_code": int(best_row["Scheme Code"]),
                "best_cagr": float(best_row[col]),
                "worst_fund": str(worst_row["Fund Name"]),
                "worst_code": int(worst_row["Scheme Code"]),
                "worst_cagr": float(worst_row[col]),
                "mean": float(valid[col].mean()),
                "median": float(valid[col].median()),
            }

    if "Category" in cagr_df.columns and cagr_df["Category"].astype(str).str.len().gt(0).any():
        summary["category_summary"] = (
            cagr_df.groupby("Category")[["1Y CAGR", "3Y CAGR", "5Y CAGR"]]
            .agg(["count", "mean", "median"])
        )

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cagr_df.to_csv(output_path, index=False)

    return cagr_df, summary
