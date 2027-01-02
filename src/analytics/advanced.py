"""Advanced Mutual Fund Analytics: VaR/CVaR, Rolling Sharpe, Cohorts, SIP Continuity, and HHI."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.analytics.returns import compute_daily_returns
from src.config.settings import (
    ADVANCED_ANALYTICS_SUMMARY_PATH,
    MIN_SIP_CONTINUITY_TX,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    ROLLING_SHARPE_CHART_PATH,
    ROLLING_SHARPE_WINDOW,
    SIP_AT_RISK_GAP_DAYS,
    SIP_CONTINUITY_REPORT_PATH,
    TRADING_DAYS_PER_YEAR,
    VAR_CVAR_REPORT_PATH,
)
from src.utils.logger import get_logger


# ---------------------------------------------------------------------------
# 1. Historical Value at Risk (VaR 95%) and Conditional VaR (CVaR 95%)
# ---------------------------------------------------------------------------

def compute_historical_var_cvar(
    returns_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    perf_df: pd.DataFrame | None = None,
    confidence_level: float = 0.95,
    min_obs: int = 30,
    output_path: Path | None = None,
) -> pd.DataFrame:
    """Compute historical daily 95% VaR and CVaR independently for every scheme.

    Both return-space (negative tail values) and positive-loss-space
    (``-1 * return_metric``) conventions are returned and explicitly labeled.
    """
    alpha_pct = (1.0 - confidence_level) * 100.0
    valid = returns_df.dropna(subset=["daily_return"]).copy()
    valid["amfi_code"] = pd.to_numeric(valid["amfi_code"], errors="coerce").astype("int64")
    grouped = {int(code): grp["daily_return"].to_numpy(dtype=float) for code, grp in valid.groupby("amfi_code")}

    meta = fund_master_df[["amfi_code", "scheme_name", "category", "sub_category", "risk_category"]].copy()
    meta["amfi_code"] = meta["amfi_code"].astype("int64")
    if perf_df is not None and "risk_grade" in perf_df.columns:
        rg = perf_df[["amfi_code", "risk_grade"]].drop_duplicates("amfi_code").copy()
        rg["amfi_code"] = rg["amfi_code"].astype("int64")
        meta = meta.merge(rg, on="amfi_code", how="left")
        meta["risk_grade"] = meta["risk_grade"].fillna(meta["risk_category"])
    else:
        meta["risk_grade"] = meta["risk_category"]

    rows: list[dict[str, Any]] = []
    for _, r in meta.sort_values("amfi_code").iterrows():
        code = int(r["amfi_code"])
        arr = grouped.get(code, np.array([], dtype=float))
        arr = arr[np.isfinite(arr)]
        n_obs = int(len(arr))

        if n_obs < min_obs:
            var_ret = np.nan
            cvar_ret = np.nan
            var_loss = np.nan
            cvar_loss = np.nan
        else:
            var_ret = float(np.percentile(arr, alpha_pct))
            tail = arr[arr <= var_ret]
            cvar_ret = float(np.mean(tail)) if len(tail) > 0 else var_ret
            var_loss = float(-var_ret)
            cvar_loss = float(-cvar_ret)

        rows.append(
            {
                "AMFI Code": code,
                "Scheme Name": str(r["scheme_name"]),
                "Category": str(r["category"]),
                "Sub-Category": str(r["sub_category"]),
                "Risk Grade": str(r["risk_grade"]),
                "Observation Count": n_obs,
                "VaR 95% (Daily Return)": var_ret,
                "CVaR 95% (Daily Return)": cvar_ret,
                "VaR 95% (Positive Loss)": var_loss,
                "CVaR 95% (Positive Loss)": cvar_loss,
            }
        )

    out_df = (
        pd.DataFrame(rows)
        .sort_values(["CVaR 95% (Positive Loss)", "VaR 95% (Positive Loss)"], ascending=[False, False], na_position="last")
        .reset_index(drop=True)
    )
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        out_df.to_csv(output_path, index=False)
    return out_df


# ---------------------------------------------------------------------------
# 2. Rolling 90-Day Sharpe Ratio (Simplified without risk-free rate)
# ---------------------------------------------------------------------------

def select_representative_funds_for_rolling(
    fund_master_df: pd.DataFrame,
    perf_df: pd.DataFrame,
) -> pd.DataFrame:
    """Select 5 representative schemes across the 5 distinct risk_grade levels by highest AUM."""
    merged = fund_master_df[["amfi_code", "scheme_name", "category", "sub_category"]].merge(
        perf_df[["amfi_code", "risk_grade", "aum_crore"]],
        on="amfi_code",
        how="inner",
    )
    grade_order = ["Low", "Moderate", "Moderately High", "High", "Very High"]
    selected_parts = []
    for grade in grade_order:
        sub = merged.loc[merged["risk_grade"] == grade].sort_values(["aum_crore", "amfi_code"], ascending=[False, True])
        if not sub.empty:
            selected_parts.append(sub.iloc[[0]])
    selected = pd.concat(selected_parts, ignore_index=True) if selected_parts else merged.head(5)
    return selected.head(5).reset_index(drop=True)


def compute_rolling_sharpe(
    returns_df: pd.DataFrame,
    selected_funds_df: pd.DataFrame,
    window: int = ROLLING_SHARPE_WINDOW,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute simplified rolling 90-day Sharpe = (RollingMean(90) / RollingStd(90)) * sqrt(252)."""
    codes = selected_funds_df["amfi_code"].astype("int64").tolist()
    sub = returns_df.loc[returns_df["amfi_code"].isin(codes)].dropna(subset=["daily_return"]).copy()
    sub["amfi_code"] = sub["amfi_code"].astype("int64")
    sub["date_dt"] = pd.to_datetime(sub["date"])
    sub = sub.sort_values(["amfi_code", "date_dt"])

    series_parts: list[pd.DataFrame] = []
    summary_rows: list[dict[str, Any]] = []
    sqrt_ann = float(np.sqrt(trading_days))

    for _, fund_row in selected_funds_df.iterrows():
        code = int(fund_row["amfi_code"])
        name = str(fund_row["scheme_name"])
        grade = str(fund_row["risk_grade"])
        cat = str(fund_row["category"])
        subcat = str(fund_row["sub_category"])

        f_df = sub.loc[sub["amfi_code"] == code].copy().reset_index(drop=True)
        if f_df.empty:
            continue

        roll_mean = f_df["daily_return"].rolling(window=window, min_periods=window).mean()
        roll_std = f_df["daily_return"].rolling(window=window, min_periods=window).std(ddof=1)
        # Guard against zero standard deviation safely
        safe_std = roll_std.where(roll_std > 0.0, np.nan)
        f_df["rolling_sharpe"] = (roll_mean / safe_std) * sqrt_ann
        f_df["scheme_name"] = name
        f_df["risk_grade"] = grade
        series_parts.append(f_df[["amfi_code", "scheme_name", "risk_grade", "date", "date_dt", "rolling_sharpe"]])

        valid_rs = f_df["rolling_sharpe"].dropna()
        summary_rows.append(
            {
                "AMFI Code": code,
                "Scheme Name": name,
                "Category": cat,
                "Sub-Category": subcat,
                "Risk Grade": grade,
                "Valid Rolling Windows": int(len(valid_rs)),
                "Mean Rolling Sharpe": float(valid_rs.mean()) if not valid_rs.empty else np.nan,
                "Min Rolling Sharpe": float(valid_rs.min()) if not valid_rs.empty else np.nan,
                "Max Rolling Sharpe": float(valid_rs.max()) if not valid_rs.empty else np.nan,
                "Latest Rolling Sharpe": float(valid_rs.iloc[-1]) if not valid_rs.empty else np.nan,
            }
        )

    series_df = pd.concat(series_parts, ignore_index=True) if series_parts else pd.DataFrame()
    summary_df = pd.DataFrame(summary_rows)
    return series_df, summary_df


def plot_rolling_sharpe_chart(
    rolling_series_df: pd.DataFrame,
    output_path: Path = ROLLING_SHARPE_CHART_PATH,
) -> Path:
    """Plot 90-day rolling Sharpe ratios for the 5 representative funds and export PNG."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plot_df = rolling_series_df.dropna(subset=["rolling_sharpe"]).copy()

    fig, ax = plt.subplots(figsize=(13.5, 7), dpi=300)
    palette = ["#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#d62728"]

    for idx, (code, grp) in enumerate(plot_df.groupby("amfi_code", sort=False)):
        name = str(grp["scheme_name"].iloc[0])
        grade = str(grp["risk_grade"].iloc[0])
        short = name.split(" - ")[0]
        ax.plot(
            grp["date_dt"],
            grp["rolling_sharpe"],
            label=f"{short} ({code} | {grade})",
            linewidth=1.8,
            color=palette[idx % len(palette)],
        )

    ax.axhline(0.0, color="black", linestyle="--", linewidth=0.9, alpha=0.7)
    ax.set_title(
        "Rolling 90-Day Sharpe Ratio Across 5 Representative Mutual Funds (2022–2026)\n"
        "Simplified Formula: (RollingMean(90) / RollingStd(90)) × √252 (min_periods = 90; Rf = 0)",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Date", fontsize=11)
    ax.set_ylabel("Annualized 90-Day Rolling Sharpe Ratio", fontsize=11)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.11),
        ncol=2,
        fontsize=9,
        frameon=True,
    )
    fig.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return output_path


# ---------------------------------------------------------------------------
# 3. Investor Cohort Analysis
# ---------------------------------------------------------------------------

def compute_investor_cohorts(
    transactions_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
) -> dict[str, Any]:
    """Group unique investors by acquisition cohort year and summarize SIP/purchase behavior."""
    tx = transactions_df.copy()
    tx["date_dt"] = pd.to_datetime(tx["transaction_date"], errors="coerce")
    tx["amount_inr"] = pd.to_numeric(tx["amount_inr"], errors="coerce")
    tx = tx.dropna(subset=["investor_id", "date_dt", "amfi_code", "transaction_type", "amount_inr"])
    tx = tx.loc[tx["amount_inr"] > 0].copy()
    tx["amfi_code"] = tx["amfi_code"].astype("int64")

    scheme_lookup = (
        fund_master_df[["amfi_code", "scheme_name"]]
        .drop_duplicates("amfi_code")
        .assign(amfi_code=lambda d: d["amfi_code"].astype("int64"))
        .set_index("amfi_code")["scheme_name"]
        .to_dict()
    )

    first_tx = (
        tx.groupby("investor_id", as_index=False)["date_dt"]
        .min()
        .assign(cohort_year=lambda d: d["date_dt"].dt.year)[["investor_id", "cohort_year"]]
    )
    tx_cohort = tx.merge(first_tx, on="investor_id", how="left")

    cohort_rows: list[dict[str, Any]] = []
    top_schemes_by_cohort: dict[int, pd.DataFrame] = {}

    for cohort_yr, grp in tx_cohort.groupby("cohort_year", sort=True):
        unique_inv = int(grp["investor_id"].nunique())
        sip_grp = grp.loc[grp["transaction_type"] == "SIP"]
        sip_investors = int(sip_grp["investor_id"].nunique())
        no_sip_investors = unique_inv - sip_investors

        # Distinguish purchases (SIP + Lumpsum) from redemptions
        purchases = grp.loc[grp["transaction_type"].isin(["SIP", "Lumpsum"])]
        redemptions = grp.loc[grp["transaction_type"] == "Redemption"]

        avg_sip_inr = float(sip_grp["amount_inr"].mean()) if not sip_grp.empty else np.nan
        total_invested_inr = float(purchases["amount_inr"].sum())
        total_redemption_inr = float(redemptions["amount_inr"].sum())
        avg_inv_per_investor = total_invested_inr / unique_inv if unique_inv > 0 else np.nan

        # Determine scheme preference by transaction frequency across cohort investors
        pref_counts = (
            grp.groupby("amfi_code", as_index=False)
            .agg(tx_count=("investor_id", "count"), unique_investors=("investor_id", "nunique"))
            .sort_values(["tx_count", "unique_investors", "amfi_code"], ascending=[False, False, True])
            .reset_index(drop=True)
        )
        pref_counts["scheme_name"] = pref_counts["amfi_code"].map(scheme_lookup).fillna(pref_counts["amfi_code"].astype(str))
        top_schemes_by_cohort[int(cohort_yr)] = pref_counts.head(3).copy()

        most_pref = f"{pref_counts.iloc[0]['scheme_name']} ({int(pref_counts.iloc[0]['tx_count'])} tx)" if not pref_counts.empty else "N/A"
        top3_str = "; ".join(
            f"{r['scheme_name']} ({int(r['tx_count'])})" for _, r in pref_counts.head(3).iterrows()
        )

        cohort_rows.append(
            {
                "Cohort Year": int(cohort_yr),
                "Unique Investors": unique_inv,
                "SIP Investors": sip_investors,
                "Non-SIP Investors": no_sip_investors,
                "SIP Transactions": int(len(sip_grp)),
                "Average SIP Amount (INR)": avg_sip_inr,
                "Total Invested Amount (INR)": total_invested_inr,
                "Total Invested (INR Crore)": total_invested_inr / 1e7,
                "Total Redemption Amount (INR)": total_redemption_inr,
                "Avg Investment per Investor (INR)": avg_inv_per_investor,
                "Most Preferred Scheme": most_pref,
                "Top 3 Preferred Schemes": top3_str,
            }
        )

    return {
        "cohort_summary": pd.DataFrame(cohort_rows),
        "top_schemes_by_cohort": top_schemes_by_cohort,
    }


# ---------------------------------------------------------------------------
# 4. SIP Continuity and At-Risk Investor Analysis
# ---------------------------------------------------------------------------

def compute_sip_continuity(
    transactions_df: pd.DataFrame,
    min_sip_tx: int = MIN_SIP_CONTINUITY_TX,
    at_risk_gap_days: float = SIP_AT_RISK_GAP_DAYS,
    output_path: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Evaluate SIP transaction cadence for investors with >= 6 SIPs and flag avg gap > 35 days."""
    tx = transactions_df.copy()
    tx["date_dt"] = pd.to_datetime(tx["transaction_date"], errors="coerce")
    tx["amount_inr"] = pd.to_numeric(tx["amount_inr"], errors="coerce")
    sip = tx.loc[
        (tx["transaction_type"] == "SIP")
        & tx["investor_id"].notna()
        & tx["date_dt"].notna()
        & (tx["amount_inr"] > 0)
    ].copy()
    sip = sip.sort_values(["investor_id", "date_dt"]).reset_index(drop=True)
    sip["gap_days"] = sip.groupby("investor_id", sort=False)["date_dt"].diff().dt.days

    total_sip_investors = int(sip["investor_id"].nunique())
    grouped = sip.groupby("investor_id", sort=True)
    agg = grouped.agg(
        sip_count=("date_dt", "count"),
        first_sip_dt=("date_dt", "min"),
        latest_sip_dt=("date_dt", "max"),
        avg_gap=("gap_days", "mean"),
        max_gap=("gap_days", "max"),
    ).reset_index()

    eligible = agg.loc[agg["sip_count"] >= min_sip_tx].copy()
    ineligible_count = total_sip_investors - int(len(eligible))

    eligible["Continuity Status"] = np.where(
        eligible["avg_gap"] > at_risk_gap_days,
        "At-Risk",
        "Regular",
    )

    report_df = pd.DataFrame(
        {
            "Investor ID": eligible["investor_id"],
            "Number of SIP Transactions": eligible["sip_count"].astype("int64"),
            "First SIP Date": eligible["first_sip_dt"].dt.strftime("%Y-%m-%d"),
            "Latest SIP Date": eligible["latest_sip_dt"].dt.strftime("%Y-%m-%d"),
            "Average SIP Gap (Days)": eligible["avg_gap"].round(2),
            "Maximum SIP Gap (Days)": eligible["max_gap"].round(2),
            "Continuity Status": eligible["Continuity Status"],
        }
    ).sort_values(["Average SIP Gap (Days)", "Investor ID"], ascending=[False, True]).reset_index(drop=True)

    eligible_cnt = int(len(report_df))
    regular_cnt = int((report_df["Continuity Status"] == "Regular").sum())
    at_risk_cnt = int((report_df["Continuity Status"] == "At-Risk").sum())
    continuity_rate = (regular_cnt / eligible_cnt * 100.0) if eligible_cnt > 0 else np.nan
    at_risk_pct = (at_risk_cnt / eligible_cnt * 100.0) if eligible_cnt > 0 else np.nan
    mean_gap = float(report_df["Average SIP Gap (Days)"].mean()) if eligible_cnt > 0 else np.nan

    summary = {
        "total_sip_investors": total_sip_investors,
        "ineligible_lt_min_sip": ineligible_count,
        "eligible_investors": eligible_cnt,
        "regular_investors": regular_cnt,
        "at_risk_investors": at_risk_cnt,
        "continuity_rate_pct": continuity_rate,
        "at_risk_pct": at_risk_pct,
        "mean_avg_gap_days": mean_gap,
        "min_sip_tx_rule": min_sip_tx,
        "at_risk_gap_threshold_days": at_risk_gap_days,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        report_df.to_csv(output_path, index=False)

    return report_df, summary


# ---------------------------------------------------------------------------
# 5. Sector Concentration Analysis - HHI
# ---------------------------------------------------------------------------

def classify_hhi_concentration(hhi_10000: float) -> str:
    """Assign analytical HHI concentration labels (not regulatory thresholds)."""
    if pd.isna(hhi_10000):
        return "Unavailable"
    if hhi_10000 < 1500.0:
        return "Low Concentration"
    if hhi_10000 < 2500.0:
        return "Moderate Concentration"
    return "High Concentration"


def compute_sector_hhi(
    holdings_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compute Herfindahl-Hirschman Index (HHI) across sectors for every equity scheme."""
    clean = holdings_df.copy()
    clean["amfi_code"] = pd.to_numeric(clean["amfi_code"], errors="coerce")
    clean["weight_pct"] = pd.to_numeric(clean["weight_pct"], errors="coerce")
    clean = clean.dropna(subset=["amfi_code", "sector", "weight_pct"])
    clean = clean.loc[clean["weight_pct"] > 0].copy()
    clean["amfi_code"] = clean["amfi_code"].astype("int64")

    scheme_names = (
        fund_master_df[["amfi_code", "scheme_name", "category", "sub_category"]]
        .drop_duplicates("amfi_code")
        .assign(amfi_code=lambda d: d["amfi_code"].astype("int64"))
        .set_index("amfi_code")
        .to_dict(orient="index")
    )

    # Group by scheme and sector first so multi-stock holdings in the same sector sum cleanly
    sector_grouped = clean.groupby(["amfi_code", "sector"], as_index=False)["weight_pct"].sum()
    rows: list[dict[str, Any]] = []

    for code, grp in sector_grouped.groupby("amfi_code", sort=True):
        total_w = float(grp["weight_pct"].sum())
        if total_w <= 0.0:
            continue
        norm_w = grp["weight_pct"] / total_w
        hhi_val = float(np.sum(np.square(norm_w.to_numpy(dtype=float))))
        hhi_10000 = hhi_val * 10000.0
        meta = scheme_names.get(int(code), {})
        rows.append(
            {
                "Scheme Name": str(meta.get("scheme_name", f"Scheme {code}")),
                "AMFI Code": int(code),
                "Sub-Category": str(meta.get("sub_category", "")),
                "Number of Sectors": int(grp["sector"].nunique()),
                "Raw Weight Sum (%)": round(total_w, 4),
                "HHI": hhi_val,
                "HHI (0-10,000 Scale)": round(hhi_10000, 2),
                "Concentration Classification": classify_hhi_concentration(hhi_10000),
            }
        )

    return pd.DataFrame(rows).sort_values(["HHI", "AMFI Code"], ascending=[False, True]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 6. Pipeline Runner & Markdown Summary
# ---------------------------------------------------------------------------

def write_advanced_analytics_summary(
    results: dict[str, Any],
    summary_path: Path = ADVANCED_ANALYTICS_SUMMARY_PATH,
) -> Path:
    """Write `reports/outputs/advanced_analytics_summary.md` with verified findings and file links."""
    var_df = results["var_cvar_df"]
    worst_var = var_df.iloc[0]
    best_var = var_df.dropna(subset=["CVaR 95% (Positive Loss)"]).iloc[-1]
    cohort_df = results["cohort_info"]["cohort_summary"]
    sip_sum = results["sip_summary"]
    hhi_df = results["hhi_df"]
    recs = results["recommendations"]

    top_invest_cohort = cohort_df.loc[cohort_df["Total Invested Amount (INR)"].idxmax()]
    top_sip_cohort = cohort_df.loc[cohort_df["Average SIP Amount (INR)"].idxmax()]

    lines: list[str] = [
        "# Advanced Mutual Fund Analytics — Executive Summary",
        "",
        f"- **Schemes Evaluated (VaR/CVaR):** {len(var_df)} / 40",
        f"- **Equity Schemes Evaluated (Sector HHI):** {len(hhi_df)} / 34 equity schemes (6 debt schemes hold no equities)",
        f"- **Eligible SIP Continuity Investors (`>= 6` SIPs):** {sip_sum['eligible_investors']:,} (out of {sip_sum['total_sip_investors']:,} total SIP investors)",
        "",
        "## 1. Key Findings",
        "",
        f"1. **Downside Risk (VaR & CVaR 95%):** `{worst_var['Scheme Name']}` ({int(worst_var['AMFI Code'])}) recorded the highest tail risk (`VaR 95% loss = {worst_var['VaR 95% (Positive Loss)']*100:.2f}%`, `CVaR 95% loss = {worst_var['CVaR 95% (Positive Loss)']*100:.2f}%`), while `{best_var['Scheme Name']}` ({int(best_var['AMFI Code'])}) had the lowest tail risk (`VaR 95% loss = {best_var['VaR 95% (Positive Loss)']*100:.2f}%`, `CVaR 95% loss = {best_var['CVaR 95% (Positive Loss)']*100:.2f}%`).",
        f"2. **Investor Cohorts (`2024` vs. `2025`):** Cohort `{int(top_invest_cohort['Cohort Year'])}` accounted for `₹{top_invest_cohort['Total Invested (INR Crore)']:.2f} crore` across `{int(top_invest_cohort['Unique Investors']):,}` investors (excluding redemptions), while Cohort `{int(top_sip_cohort['Cohort Year'])}` recorded an average SIP of `₹{top_sip_cohort['Average SIP Amount (INR)']:,.2f}`.",
        f"3. **SIP Continuity (`>= 6` SIPs, `> 35` day threshold):** Out of `{sip_sum['eligible_investors']:,}` eligible investors, `{sip_sum['regular_investors']:,}` (`{sip_sum['continuity_rate_pct']:.2f}%`) are `Regular` and `{sip_sum['at_risk_investors']:,}` (`{sip_sum['at_risk_pct']:.2f}%`) are flagged `At-Risk`, with an overall average SIP gap of `{sip_sum['mean_avg_gap_days']:.2f}` days across the 17-month transaction window.",
        "4. **Risk-Based Recommendations (`Low` / `Moderate` / `High`):**",
    ]
    for risk_lvl in ("Low", "Moderate", "High"):
        rec_df = recs[risk_lvl]
        top_row = rec_df.iloc[0]
        lines.append(
            f"   - **{risk_lvl} Risk #1:** `{top_row['Scheme name']}` (`{int(top_row['AMFI code'])}`, Sharpe `{top_row['Sharpe ratio']:.4f}`, 3Y CAGR `{top_row['3-year CAGR']*100:.2f}%`)"
        )
    top_hhi = hhi_df.iloc[0]
    low_hhi = hhi_df.iloc[-1]
    lines.extend(
        [
            f"5. **Portfolio Sector Concentration (HHI):** `{top_hhi['Scheme Name']}` ({int(top_hhi['AMFI Code'])}) is the most concentrated equity scheme (`HHI = {top_hhi['HHI']:.4f}`, `{top_hhi['HHI (0-10,000 Scale)']:.2f}` / `{top_hhi['Concentration Classification']}`), whereas `{low_hhi['Scheme Name']}` ({int(low_hhi['AMFI Code'])}) is the most diversified (`HHI = {low_hhi['HHI']:.4f}`, `{low_hhi['HHI (0-10,000 Scale)']:.2f}` / `{low_hhi['Concentration Classification']}`).",
            "",
            "## 2. Generated Artifacts",
            "",
            "- `reports/outputs/var_cvar_report.csv`",
            "- `reports/outputs/rolling_sharpe_chart.png`",
            "- `reports/outputs/sip_continuity_report.csv`",
            "- `reports/outputs/advanced_analytics_summary.md`",
            "- `src/analytics/recommender.py`",
            "- `notebooks/05_advanced_analytics.ipynb`",
            "",
        ]
    )
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    return summary_path


def run_advanced_analytics(
    processed_dir: Path = PROCESSED_DATA_DIR,
    var_output_path: Path = VAR_CVAR_REPORT_PATH,
    sip_output_path: Path = SIP_CONTINUITY_REPORT_PATH,
    rolling_chart_path: Path = ROLLING_SHARPE_CHART_PATH,
    summary_output_path: Path = ADVANCED_ANALYTICS_SUMMARY_PATH,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Execute all Advanced Analytics modules and generate CSV, PNG, and Markdown reports."""
    from src.analytics.recommender import recommend_funds

    log = logger or get_logger("src.analytics.advanced")

    fund_master = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["fund_master"])
    nav_history = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["nav_history"])
    perf_df = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["scheme_performance"])
    transactions = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["investor_transactions"])
    holdings = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["portfolio_holdings"])

    returns_df, _ = compute_daily_returns(nav_history, fund_master_df=fund_master)
    var_cvar_df = compute_historical_var_cvar(
        returns_df,
        fund_master,
        perf_df=perf_df,
        output_path=var_output_path,
    )

    rep_funds = select_representative_funds_for_rolling(fund_master, perf_df)
    rolling_series, rolling_summary = compute_rolling_sharpe(returns_df, rep_funds)
    plot_rolling_sharpe_chart(rolling_series, output_path=rolling_chart_path)

    cohort_info = compute_investor_cohorts(transactions, fund_master)
    sip_report_df, sip_summary = compute_sip_continuity(transactions, output_path=sip_output_path)
    hhi_df = compute_sector_hhi(holdings, fund_master)

    recommendations = {
        lvl: recommend_funds(lvl)
        for lvl in ("Low", "Moderate", "High")
    }

    results = {
        "var_cvar_df": var_cvar_df,
        "rep_funds": rep_funds,
        "rolling_series": rolling_series,
        "rolling_summary": rolling_summary,
        "cohort_info": cohort_info,
        "sip_report_df": sip_report_df,
        "sip_summary": sip_summary,
        "hhi_df": hhi_df,
        "recommendations": recommendations,
    }
    write_advanced_analytics_summary(results, summary_path=summary_output_path)
    log.info(
        "Advanced analytics complete: VaR/CVaR=%d schemes | Eligible SIP=%d | Equity HHI=%d",
        len(var_cvar_df),
        sip_summary["eligible_investors"],
        len(hhi_df),
    )
    return results
