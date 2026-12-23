"""Maximum drawdown, peak date, trough date, and recovery date analysis."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def compute_drawdowns(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate running peak, daily drawdown, max drawdown, peak, trough, and recovery dates."""
    work = nav_df[["amfi_code", "date", "nav"]].copy()
    work["amfi_code"] = pd.to_numeric(work["amfi_code"], errors="coerce")
    work["date_dt"] = pd.to_datetime(work["date"], errors="coerce")
    work["nav"] = pd.to_numeric(work["nav"], errors="coerce")
    work = work.loc[
        work["amfi_code"].notna()
        & work["date_dt"].notna()
        & work["nav"].notna()
        & (work["nav"] > 0)
    ].copy()
    work["amfi_code"] = work["amfi_code"].astype("int64")
    work = work.sort_values(["amfi_code", "date_dt"]).drop_duplicates(
        subset=["amfi_code", "date_dt"], keep="first"
    )
    work["date"] = work["date_dt"].dt.strftime("%Y-%m-%d")

    grouped = {code: grp.reset_index(drop=True) for code, grp in work.groupby("amfi_code", sort=False)}
    summary_rows: list[dict[str, Any]] = []
    series_parts: list[pd.DataFrame] = []

    for _, fm_row in fund_master_df.sort_values("amfi_code").iterrows():
        code = int(fm_row["amfi_code"])
        name = str(fm_row["scheme_name"])
        category = str(fm_row["category"]) if "category" in fm_row else ""

        s_df = grouped.get(code)
        if s_df is None or s_df.empty:
            summary_rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": name,
                    "Category": category,
                    "Maximum Drawdown": np.nan,
                    "Peak Date": None,
                    "Trough Date": None,
                    "Recovery Date": None,
                }
            )
            continue

        s_df = s_df.copy()
        s_df["running_max"] = s_df["nav"].cummax()
        s_df["drawdown"] = (s_df["nav"] / s_df["running_max"]) - 1.0
        series_parts.append(s_df[["amfi_code", "date", "nav", "running_max", "drawdown"]])

        trough_pos = int(s_df["drawdown"].to_numpy().argmin())
        max_dd = float(s_df["drawdown"].iloc[trough_pos])
        trough_date = str(s_df["date"].iloc[trough_pos])
        peak_val = float(s_df["running_max"].iloc[trough_pos])

        # Peak date: earliest date on or before trough where NAV reached that running peak
        pre_trough = s_df.iloc[: trough_pos + 1]
        peak_candidates = pre_trough.loc[pre_trough["nav"] >= peak_val - 1e-12, "date"]
        peak_date = str(peak_candidates.iloc[0]) if not peak_candidates.empty else str(s_df["date"].iloc[0])

        # Recovery date: first date strictly after trough where NAV regains/exceeds the peak
        post_trough = s_df.iloc[trough_pos + 1 :]
        rec_candidates = post_trough.loc[post_trough["nav"] >= peak_val - 1e-12, "date"]
        recovery_date = str(rec_candidates.iloc[0]) if not rec_candidates.empty else None

        summary_rows.append(
            {
                "Scheme Code": code,
                "Fund Name": name,
                "Category": category,
                "Maximum Drawdown": max_dd,
                "Peak Date": peak_date,
                "Trough Date": trough_date,
                "Recovery Date": recovery_date,
            }
        )

    dd_summary = pd.DataFrame(summary_rows).sort_values("Maximum Drawdown", ascending=True, na_position="last").reset_index(drop=True)
    dd_series = pd.concat(series_parts, ignore_index=True) if series_parts else pd.DataFrame()
    return dd_summary, dd_series
