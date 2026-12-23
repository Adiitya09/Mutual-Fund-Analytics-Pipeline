"""Top-5 Fund vs. Nifty 50 / Nifty 100 normalized comparison and tracking error."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config.settings import TRADING_DAYS_PER_YEAR


def align_top_funds_and_benchmarks(
    scorecard_df: pd.DataFrame,
    nav_df: pd.DataFrame,
    benchmark_df: pd.DataFrame,
    top_n: int = 5,
    years: int = 3,
    benchmarks: tuple[str, str] = ("NIFTY50", "NIFTY100"),
) -> tuple[pd.DataFrame, pd.DataFrame, dict[int, str]]:
    """Align top-N scorecard funds and benchmarks over the latest common 3-year window."""
    eligible = scorecard_df.dropna(subset=["Composite Score"]).sort_values("Composite Score", ascending=False).head(top_n)
    if eligible.empty:
        raise ValueError("No eligible funds with valid Composite Score found in scorecard.")

    top_codes = [int(c) for c in eligible["Scheme Code"].tolist()]
    code_to_name = dict(zip(eligible["Scheme Code"].astype(int), eligible["Fund Name"].astype(str)))

    nav_sub = nav_df.loc[nav_df["amfi_code"].isin(top_codes), ["date", "amfi_code", "nav"]].copy()
    nav_sub["nav"] = pd.to_numeric(nav_sub["nav"], errors="coerce")
    nav_sub = nav_sub.dropna(subset=["nav"])
    nav_sub = nav_sub.loc[nav_sub["nav"] > 0]
    nav_pivot = nav_sub.pivot_table(index="date", columns="amfi_code", values="nav", aggfunc="first")

    bmk_sub = benchmark_df.loc[benchmark_df["index_name"].isin(benchmarks), ["date", "index_name", "close_value"]].copy()
    bmk_sub["close_value"] = pd.to_numeric(bmk_sub["close_value"], errors="coerce")
    bmk_sub = bmk_sub.dropna(subset=["close_value"])
    bmk_sub = bmk_sub.loc[bmk_sub["close_value"] > 0]
    bmk_pivot = bmk_sub.pivot_table(index="date", columns="index_name", values="close_value", aggfunc="first")

    missing_bmk = [b for b in benchmarks if b not in bmk_pivot.columns]
    if missing_bmk:
        raise ValueError(f"Missing required benchmark series: {missing_bmk}")

    combined = nav_pivot.join(bmk_pivot[list(benchmarks)], how="inner").dropna().sort_index()
    if combined.empty:
        raise ValueError("No overlapping dates found across top funds and required benchmarks.")

    combined.index = pd.to_datetime(combined.index)
    end_dt = combined.index.max()
    target_start_dt = end_dt - pd.DateOffset(years=years)

    windowed = combined.loc[combined.index >= target_start_dt].copy()
    if windowed.empty or len(windowed) < 2:
        windowed = combined.copy()

    normalized = (windowed / windowed.iloc[0]) * 100.0
    return windowed, normalized, code_to_name


def compute_tracking_error(
    aligned_levels_df: pd.DataFrame,
    code_to_name: dict[int, str],
    benchmarks: tuple[str, str] = ("NIFTY50", "NIFTY100"),
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> pd.DataFrame:
    """Compute annualized tracking error for top funds against each benchmark."""
    daily_rets = aligned_levels_df.pct_change().dropna()
    bmk_label_map = {"NIFTY50": "Nifty 50", "NIFTY100": "Nifty 100"}

    rows: list[dict[str, Any]] = []
    for code, fund_name in code_to_name.items():
        if code not in daily_rets.columns:
            continue
        for bmk_col in benchmarks:
            if bmk_col not in daily_rets.columns:
                rows.append(
                    {
                        "Scheme Code": code,
                        "Fund Name": fund_name,
                        "Benchmark": bmk_label_map.get(bmk_col, bmk_col),
                        "Tracking Error": np.nan,
                        "Observation Count": 0,
                    }
                )
                continue
            active_ret = daily_rets[code] - daily_rets[bmk_col]
            te = float(active_ret.std(ddof=1) * np.sqrt(trading_days))
            rows.append(
                {
                    "Scheme Code": code,
                    "Fund Name": fund_name,
                    "Benchmark": bmk_label_map.get(bmk_col, bmk_col),
                    "Tracking Error": te,
                    "Observation Count": int(len(active_ret)),
                }
            )

    return pd.DataFrame(rows)


def plot_benchmark_comparison(
    normalized_df: pd.DataFrame,
    code_to_name: dict[int, str],
    output_path: Path,
    benchmarks: tuple[str, str] = ("NIFTY50", "NIFTY100"),
) -> Path:
    """Plot 3-year normalized cumulative growth (Base = 100) and save PNG chart."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(13, 7), dpi=150)
    palette = ["#1f77b4", "#2ca02c", "#d62728", "#9467bd", "#ff7f0e"]

    for i, (code, name) in enumerate(code_to_name.items()):
        if code not in normalized_df.columns:
            continue
        short_label = name if len(name) <= 42 else f"{name[:39]}..."
        ax.plot(
            normalized_df.index,
            normalized_df[code],
            label=f"{short_label} ({code})",
            linewidth=2.0,
            color=palette[i % len(palette)],
        )

    bmk_styles = {
        "NIFTY50": ("Nifty 50 Benchmark", "#111111", "--", 2.2),
        "NIFTY100": ("Nifty 100 Benchmark", "#555555", ":", 2.4),
    }
    for bmk_col in benchmarks:
        if bmk_col in normalized_df.columns:
            label, color, ls, lw = bmk_styles.get(bmk_col, (bmk_col, "#333333", "--", 2.0))
            ax.plot(
                normalized_df.index,
                normalized_df[bmk_col],
                label=label,
                color=color,
                linestyle=ls,
                linewidth=lw,
            )

    start_lbl = normalized_df.index.min().strftime("%Y-%m-%d")
    end_lbl = normalized_df.index.max().strftime("%Y-%m-%d")
    ax.set_title(
        f"Top 5 Scored Mutual Funds vs. Nifty 50 & Nifty 100 (3-Year Normalized Growth, Base = 100)\n"
        f"Period: {start_lbl} to {end_lbl}",
        fontsize=13,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Date", fontsize=11)
    ax.set_ylabel("Normalized Growth Index (Start = 100)", fontsize=11)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="upper left", fontsize=8.5, frameon=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path
