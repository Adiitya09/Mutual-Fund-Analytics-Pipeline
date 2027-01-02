"""Exploratory Data Analysis (EDA) module for Bluestock Mutual Fund Analytics."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import seaborn as sns

from src.analytics.returns import compute_daily_returns
from src.config.settings import (
    EDA_CHARTS_DIR,
    EDA_FINDINGS_PATH,
    EDA_SUMMARY_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    TRADING_DAYS_PER_YEAR,
)
from src.utils.logger import get_logger

AGE_GROUP_ORDER: tuple[str, ...] = ("18-25", "26-35", "36-45", "46-55", "56+")
MPL_DPI: int = 300


def load_eda_datasets(processed_dir: Path = PROCESSED_DATA_DIR) -> dict[str, pd.DataFrame]:
    """Load all 10 cleaned CSV datasets required for EDA."""
    datasets: dict[str, pd.DataFrame] = {}
    for key, filename in PROCESSED_DATASET_FILES.items():
        path = processed_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Processed dataset not found: {path}")
        datasets[key] = pd.read_csv(path)
    return datasets


def _save_mpl(fig: plt.Figure, out_path: Path, dpi: int = MPL_DPI) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _save_plotly(fig: go.Figure, out_path: Path, width: int = 1400, height: int = 850, scale: int = 2) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_image(str(out_path), width=width, height=height, scale=scale)
    return out_path


# ---------------------------------------------------------------------------
# 1. NAV Trends (Phase 3)
# ---------------------------------------------------------------------------

def prepare_nav_trends(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Prepare chronological NAV history, Base-100 normalized index, and 2023/2024 period returns."""
    df = nav_df[["amfi_code", "date", "nav"]].copy()
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="coerce").astype("int64")
    df["date_dt"] = pd.to_datetime(df["date"], errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df = df.dropna(subset=["date_dt", "nav"])
    df = df.loc[df["nav"] > 0].sort_values(["amfi_code", "date_dt"]).drop_duplicates(
        subset=["amfi_code", "date_dt"], keep="first"
    )
    df["date"] = df["date_dt"].dt.strftime("%Y-%m-%d")

    meta_cols = ["amfi_code", "scheme_name", "fund_house", "category", "sub_category", "plan"]
    df = df.merge(fund_master_df[meta_cols].drop_duplicates("amfi_code"), on="amfi_code", how="left")
    df["normalized_nav"] = df.groupby("amfi_code", sort=False)["nav"].transform(
        lambda s: (s / float(s.iloc[0])) * 100.0
    )

    df["year"] = df["date_dt"].dt.year
    annual_rows: list[dict[str, Any]] = []
    for code, grp in df.groupby("amfi_code", sort=False):
        row_info: dict[str, Any] = {
            "amfi_code": int(code),
            "scheme_name": str(grp["scheme_name"].iloc[0]),
            "category": str(grp["category"].iloc[0]),
            "sub_category": str(grp["sub_category"].iloc[0]),
        }
        for yr in (2022, 2023, 2024, 2025, 2026):
            sub = grp.loc[grp["year"] == yr]
            if len(sub) >= 2:
                row_info[f"ret_{yr}_pct"] = float((sub["nav"].iloc[-1] / sub["nav"].iloc[0] - 1.0) * 100.0)
            else:
                row_info[f"ret_{yr}_pct"] = np.nan
        row_info["cum_return_pct"] = float((grp["nav"].iloc[-1] / grp["nav"].iloc[0] - 1.0) * 100.0)
        annual_rows.append(row_info)

    period_returns = pd.DataFrame(annual_rows)
    return df, period_returns


def build_nav_trend_figures(nav_trends_df: pd.DataFrame) -> tuple[go.Figure, go.Figure]:
    """Create Plotly raw NAV small-multiples figure and Base-100 normalized comparison figure."""
    def _bucket(row: pd.Series) -> str:
        if row["category"] == "Debt":
            return "Debt Schemes (6)"
        if row["sub_category"] == "Large Cap":
            return "Equity — Large Cap (14)"
        if row["sub_category"] == "Small Cap":
            return "Equity — Small Cap (6)"
        return "Equity — Mid / Flexi / Thematic / Index (14)"

    work = nav_trends_df.copy()
    work["panel"] = work.apply(_bucket, axis=1)
    panel_order = [
        "Equity — Large Cap (14)",
        "Equity — Mid / Flexi / Thematic / Index (14)",
        "Equity — Small Cap (6)",
        "Debt Schemes (6)",
    ]

    fig_raw = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=panel_order,
        shared_xaxes=True,
        vertical_spacing=0.11,
        horizontal_spacing=0.07,
    )
    palette = px.colors.qualitative.Dark24 + px.colors.qualitative.Set2
    code_color = {
        int(code): palette[i % len(palette)]
        for i, code in enumerate(sorted(work["amfi_code"].unique()))
    }

    for idx, panel_name in enumerate(panel_order):
        r, c = (idx // 2) + 1, (idx % 2) + 1
        sub_panel = work.loc[work["panel"] == panel_name]
        for code, grp in sub_panel.groupby("amfi_code", sort=True):
            name = str(grp["scheme_name"].iloc[0])
            short_name = name if len(name) <= 32 else f"{name[:29]}..."
            fig_raw.add_trace(
                go.Scatter(
                    x=grp["date_dt"],
                    y=grp["nav"],
                    mode="lines",
                    name=f"{short_name} ({code})",
                    line=dict(width=1.4, color=code_color[int(code)]),
                    customdata=np.stack([grp["scheme_name"], grp["amfi_code"]], axis=-1),
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "Scheme Code: %{customdata[1]}<br>"
                        "Date: %{x|%Y-%m-%d}<br>"
                        "NAV: ₹%{y:.4f}<extra></extra>"
                    ),
                    showlegend=False,
                ),
                row=r,
                col=c,
            )

    for r in (1, 2):
        for c in (1, 2):
            fig_raw.add_vrect(
                x0="2023-01-01",
                x1="2023-12-31",
                fillcolor="rgba(46, 204, 113, 0.14)",
                line_width=0,
                row=r,
                col=c,
            )
            fig_raw.add_vrect(
                x0="2024-01-01",
                x1="2024-12-31",
                fillcolor="rgba(231, 76, 60, 0.13)",
                line_width=0,
                row=r,
                col=c,
            )

    # Add centered non-overlapping labels in panel 1 without triggering Plotly default "new text"
    fig_raw.add_annotation(
        x="2023-07-02", y=0.97, xref="x", yref="y domain",
        text="2023 Bull-Run", showarrow=False,
        font=dict(size=10, color="#1e8449"), bgcolor="rgba(255,255,255,0.7)",
    )
    fig_raw.add_annotation(
        x="2024-07-02", y=0.97, xref="x", yref="y domain",
        text="2024 Correction", showarrow=False,
        font=dict(size=10, color="#c0392b"), bgcolor="rgba(255,255,255,0.7)",
    )

    fig_raw.update_layout(
        title=(
            "Daily NAV Trends Across All 40 Schemes (Jan 2022 – May 2026)<br>"
            "<sup>Grouped by category to prevent overcrowding; raw NAV levels depend on launch date and are not directly comparable across funds.</sup>"
        ),
        template="plotly_white",
        height=850,
        width=1400,
        margin=dict(t=95, b=55, l=65, r=35),
    )
    fig_raw.update_yaxes(title_text="NAV (₹)")
    fig_raw.update_xaxes(title_text="Date", row=2, col=1)
    fig_raw.update_xaxes(title_text="Date", row=2, col=2)

    # Second Plotly figure: Normalized Base = 100 comparison (Equity vs Debt)
    fig_norm = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Equity Schemes — Normalized NAV (Base = 100)", "Debt Schemes — Normalized NAV (Base = 100)"),
        shared_xaxes=True,
        horizontal_spacing=0.07,
    )
    for col_idx, cat_name in enumerate(("Equity", "Debt"), start=1):
        sub_cat = work.loc[work["category"] == cat_name]
        for code, grp in sub_cat.groupby("amfi_code", sort=True):
            fig_norm.add_trace(
                go.Scatter(
                    x=grp["date_dt"],
                    y=grp["normalized_nav"],
                    mode="lines",
                    name=f"{grp['scheme_name'].iloc[0]} ({code})",
                    line=dict(width=1.2, color=code_color[int(code)]),
                    opacity=0.65,
                    customdata=np.stack([grp["scheme_name"], grp["amfi_code"], grp["nav"]], axis=-1),
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "Scheme Code: %{customdata[1]}<br>"
                        "Date: %{x|%Y-%m-%d}<br>"
                        "Normalized Index: %{y:.2f} (Raw NAV: ₹%{customdata[2]:.4f})<extra></extra>"
                    ),
                    showlegend=False,
                ),
                row=1,
                col=col_idx,
            )
        cat_mean = sub_cat.groupby("date_dt", as_index=False)["normalized_nav"].mean()
        fig_norm.add_trace(
            go.Scatter(
                x=cat_mean["date_dt"],
                y=cat_mean["normalized_nav"],
                mode="lines",
                name=f"{cat_name} Category Equal-Weighted Mean",
                line=dict(width=3.2, color="#111111" if cat_name == "Equity" else "#0055aa"),
            ),
            row=1,
            col=col_idx,
        )
        fig_norm.add_vrect(x0="2023-01-01", x1="2023-12-31", fillcolor="rgba(46, 204, 113, 0.14)", line_width=0, row=1, col=col_idx)
        fig_norm.add_vrect(x0="2024-01-01", x1="2024-12-31", fillcolor="rgba(231, 76, 60, 0.13)", line_width=0, row=1, col=col_idx)
    fig_norm.add_annotation(
        x="2023-07-02", y=0.97, xref="x", yref="y domain",
        text="2023 Bull-Run", showarrow=False,
        font=dict(size=10, color="#1e8449"), bgcolor="rgba(255,255,255,0.7)",
    )
    fig_norm.add_annotation(
        x="2024-07-02", y=0.97, xref="x", yref="y domain",
        text="2024 Correction", showarrow=False,
        font=dict(size=10, color="#c0392b"), bgcolor="rgba(255,255,255,0.7)",
    )

    fig_norm.update_layout(
        title="Normalized NAV Performance Comparison Across All 40 Funds (Start Date 2022-01-03 = 100)",
        template="plotly_white",
        height=650,
        width=1400,
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5),
        margin=dict(t=85, b=95, l=65, r=35),
    )
    fig_norm.update_yaxes(title_text="Normalized Index (Start = 100)")
    fig_norm.update_xaxes(title_text="Date")
    return fig_raw, fig_norm


# ---------------------------------------------------------------------------
# 2. AUM Growth by Fund House (Phase 4)
# ---------------------------------------------------------------------------

def prepare_aum_analysis(aum_df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate year-end AUM by fund house (2022-2025), compute market share and YoY growth."""
    df = aum_df.copy()
    df["date_dt"] = pd.to_datetime(df["date"])
    df["year"] = df["date_dt"].dt.year

    # Select latest available snapshot per (fund_house, year) to avoid summing semi-annual stock metrics
    annual = (
        df.sort_values(["fund_house", "year", "date_dt"])
        .groupby(["fund_house", "year"], as_index=False)
        .tail(1)
        .sort_values(["fund_house", "year"])
        .reset_index(drop=True)
    )
    annual["yoy_aum_growth_pct"] = annual.groupby("fund_house")["aum_crore"].pct_change() * 100.0
    annual["market_share_pct"] = (
        annual["aum_crore"] / annual.groupby("year")["aum_crore"].transform("sum")
    ) * 100.0

    latest_date = df["date_dt"].max().strftime("%Y-%m-%d")
    latest = (
        df.loc[df["date"] == latest_date]
        .sort_values("aum_crore", ascending=False)
        .reset_index(drop=True)
    )
    latest["market_share_pct"] = (latest["aum_crore"] / latest["aum_crore"].sum()) * 100.0

    earliest_date = df["date_dt"].min().strftime("%Y-%m-%d")
    earliest = df.loc[df["date"] == earliest_date, ["fund_house", "aum_crore"]].rename(
        columns={"aum_crore": "start_aum_crore"}
    )
    latest = latest.merge(earliest, on="fund_house", how="left")
    latest["total_growth_pct"] = ((latest["aum_crore"] - latest["start_aum_crore"]) / latest["start_aum_crore"]) * 100.0

    return {
        "annual": annual,
        "latest": latest,
        "latest_date": latest_date,
        "earliest_date": earliest_date,
        "total_latest_aum_crore": int(latest["aum_crore"].sum()),
    }


def export_aum_charts(aum_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> tuple[Path, Path]:
    """Generate `02_aum_growth.png` and `02b_top_fund_houses.png` via Seaborn."""
    annual = aum_info["annual"].copy()
    latest = aum_info["latest"].copy()
    house_order = latest["fund_house"].tolist()
    annual["year_str"] = annual["year"].astype(str)

    fig, ax = plt.subplots(figsize=(14, 7))
    sns.barplot(
        data=annual,
        x="fund_house",
        y="aum_crore",
        hue="year_str",
        order=house_order,
        palette="viridis",
        ax=ax,
    )
    sbi_latest = latest.loc[latest["fund_house"] == "SBI Mutual Fund"].iloc[0]
    ax.annotate(
        f"SBI MF ({aum_info['latest_date']}): ₹{sbi_latest['aum_crore']:,} cr\n"
        f"(₹{sbi_latest['aum_lakh_crore']:.2f} lakh cr | {sbi_latest['market_share_pct']:.1f}% share)",
        xy=(0.28, sbi_latest["aum_crore"]),
        xytext=(1.6, sbi_latest["aum_crore"] * 0.92),
        arrowprops=dict(arrowstyle="->", color="#c0392b", lw=1.8),
        fontsize=10,
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#fff5f5", edgecolor="#c0392b"),
    )
    ax.set_title("Assets Under Management (AUM) by Fund House & Year (2022–2025)", fontsize=14, fontweight="bold")
    ax.set_xlabel("Fund House", fontsize=11)
    ax.set_ylabel("AUM (₹ Crore)", fontsize=11)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    plt.setp(ax.get_xticklabels(), rotation=28, ha="right")
    ax.legend(title="Year", frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    p1 = _save_mpl(fig, charts_dir / "02_aum_growth.png")

    fig2, axes = plt.subplots(1, 2, figsize=(16, 6.5))
    sns.barplot(data=latest, y="fund_house", x="aum_crore", hue="fund_house", palette="Blues_r", legend=False, ax=axes[0])
    for bar, (_, r) in zip(axes[0].patches, latest.iterrows()):
        axes[0].text(
            bar.get_width() + 18000,
            bar.get_y() + bar.get_height() / 2,
            f"₹{r['aum_crore']:,.0f} cr ({r['market_share_pct']:.1f}%)",
            va="center",
            fontsize=8.5,
        )
    axes[0].set_xlim(0, latest["aum_crore"].max() * 1.28)
    axes[0].set_title(f"Top 10 Fund Houses by Latest AUM ({aum_info['latest_date']})", fontweight="bold")
    axes[0].set_xlabel("Latest AUM (₹ Crore)")
    axes[0].set_ylabel("Fund House")
    axes[0].xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))

    growth_sorted = latest.sort_values("total_growth_pct", ascending=False)
    sns.barplot(
        data=growth_sorted,
        y="fund_house",
        x="total_growth_pct",
        hue="fund_house",
        palette="Greens_r",
        legend=False,
        ax=axes[1],
    )
    for bar, (_, r) in zip(axes[1].patches, growth_sorted.iterrows()):
        axes[1].text(
            bar.get_width() + 1.5,
            bar.get_y() + bar.get_height() / 2,
            f"+{r['total_growth_pct']:.1f}%",
            va="center",
            fontsize=8.5,
        )
    axes[1].set_xlim(0, growth_sorted["total_growth_pct"].max() * 1.18)
    axes[1].set_title(f"Cumulative AUM Growth ({aum_info['earliest_date']} to {aum_info['latest_date']})", fontweight="bold")
    axes[1].set_xlabel("AUM Growth (%)")
    axes[1].set_ylabel("")
    fig2.tight_layout()
    p2 = _save_mpl(fig2, charts_dir / "02b_top_fund_houses.png")
    return p1, p2


# ---------------------------------------------------------------------------
# 3. SIP Inflow Time-Series (Phase 5)
# ---------------------------------------------------------------------------

def prepare_sip_analysis(sip_df: pd.DataFrame) -> dict[str, Any]:
    """Parse monthly SIP series, compute implied ticket size, and identify peak/spikes."""
    df = sip_df.copy()
    df["month_dt"] = pd.to_datetime(df["month"], format="%Y-%m")
    df = df.sort_values("month_dt").reset_index(drop=True)
    df["year"] = df["month_dt"].dt.year
    # sip_inflow_crore / active_sip_accounts_crore yields INR per active SIP account directly
    df["implied_ticket_inr"] = df["sip_inflow_crore"] / df["active_sip_accounts_crore"]

    ath_row = df.loc[df["sip_inflow_crore"].idxmax()]
    reg_spike_row = df.loc[df["new_sip_accounts_lakh"].idxmax()]
    dec_2025 = df.loc[df["month"] == "2025-12"]

    yearly = (
        df.groupby("year", as_index=False)
        .agg(
            months=("month", "count"),
            total_sip_inflow_crore=("sip_inflow_crore", "sum"),
            avg_monthly_sip_crore=("sip_inflow_crore", "mean"),
            year_end_sip_aum_lakh_crore=("sip_aum_lakh_crore", "max"),
            avg_ticket_inr=("implied_ticket_inr", "mean"),
            total_new_accounts_lakh=("new_sip_accounts_lakh", "sum"),
        )
    )
    return {
        "monthly": df,
        "yearly": yearly,
        "ath_month": str(ath_row["month"]),
        "ath_inflow_crore": float(ath_row["sip_inflow_crore"]),
        "dec_2025_inflow_crore": float(dec_2025["sip_inflow_crore"].iloc[0]) if not dec_2025.empty else np.nan,
        "reg_spike_month": str(reg_spike_row["month"]),
        "reg_spike_lakh": float(reg_spike_row["new_sip_accounts_lakh"]),
    }


def build_sip_figures(sip_info: dict[str, Any]) -> tuple[go.Figure, go.Figure]:
    """Create Plotly monthly SIP time-series and yearly comparison figures."""
    df = sip_info["monthly"]
    yearly = sip_info["yearly"]

    fig_ts = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.12,
        subplot_titles=(
            "Monthly Industry SIP Inflows (₹ Crore, Jan 2022 – Dec 2025)",
            "New Monthly SIP Registrations (Lakh) vs. Implied Monthly Ticket Size (₹)",
        ),
        specs=[[{"secondary_y": False}], [{"secondary_y": True}]],
    )
    fig_ts.add_trace(
        go.Scatter(
            x=df["month_dt"],
            y=df["sip_inflow_crore"],
            mode="lines+markers",
            name="Monthly SIP Inflow (₹ cr)",
            line=dict(color="#1f77b4", width=2.8),
            marker=dict(size=5),
            customdata=np.stack(
                [df["active_sip_accounts_crore"], df["implied_ticket_inr"], df["yoy_growth_pct"].fillna(0)],
                axis=-1,
            ),
            hovertemplate=(
                "Month: %{x|%Y-%m}<br>"
                "SIP Inflow: ₹%{y:,.0f} crore<br>"
                "Active SIP Accounts: %{customdata[0]:.2f} cr<br>"
                "Implied Ticket Size: ₹%{customdata[1]:,.0f}<br>"
                "YoY Growth: %{customdata[2]:.2f}%<extra></extra>"
            ),
        ),
        row=1,
        col=1,
    )
    fig_ts.add_annotation(
        x=f"{sip_info['ath_month']}-01",
        y=sip_info["ath_inflow_crore"],
        text=f"All-Time High ({sip_info['ath_month']}): ₹{sip_info['ath_inflow_crore']:,.0f} cr",
        showarrow=True,
        arrowhead=2,
        ax=-110,
        ay=-35,
        bgcolor="#eaf4fc",
        bordercolor="#1f77b4",
        row=1,
        col=1,
    )

    fig_ts.add_trace(
        go.Bar(
            x=df["month_dt"],
            y=df["new_sip_accounts_lakh"],
            name="New SIP Registrations (Lakh)",
            marker_color=["#e74c3c" if m == sip_info["reg_spike_month"] else "#95a5a6" for m in df["month"]],
            opacity=0.78,
            hovertemplate="Month: %{x|%Y-%m}<br>New Registrations: %{y:.2f} lakh<extra></extra>",
        ),
        row=2,
        col=1,
        secondary_y=False,
    )
    fig_ts.add_trace(
        go.Scatter(
            x=df["month_dt"],
            y=df["implied_ticket_inr"],
            mode="lines",
            name="Implied Ticket Size (₹)",
            line=dict(color="#2ecc71", width=2.4),
            hovertemplate="Month: %{x|%Y-%m}<br>Implied Ticket: ₹%{y:,.0f}<extra></extra>",
        ),
        row=2,
        col=1,
        secondary_y=True,
    )
    fig_ts.add_annotation(
        x=f"{sip_info['reg_spike_month']}-01",
        y=sip_info["reg_spike_lakh"],
        text=f"Registration Spike ({sip_info['reg_spike_month']}): {sip_info['reg_spike_lakh']:.2f} lakh",
        showarrow=True,
        arrowhead=2,
        ax=-120,
        ay=-20,
        bgcolor="#fdecea",
        bordercolor="#e74c3c",
        row=2,
        col=1,
    )
    fig_ts.update_layout(
        title="Industry SIP Inflows, New Registrations & Implied Ticket Size (2022–2025)",
        template="plotly_white",
        height=780,
        width=1350,
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5),
    )
    fig_ts.update_yaxes(title_text="SIP Inflow (₹ Crore)", row=1, col=1)
    fig_ts.update_yaxes(title_text="New SIP Accounts (Lakh)", row=2, col=1, secondary_y=False)
    fig_ts.update_yaxes(title_text="Implied Ticket Size (₹)", row=2, col=1, secondary_y=True)
    fig_ts.update_xaxes(title_text="Month", row=2, col=1)

    fig_yr = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Annual Total SIP Inflows (₹ Crore)", "Average Monthly SIP Inflow (₹ Crore) & Year-End SIP AUM"),
        specs=[[{"secondary_y": False}, {"secondary_y": True}]],
    )
    fig_yr.add_trace(
        go.Bar(
            x=yearly["year"].astype(str),
            y=yearly["total_sip_inflow_crore"],
            text=[f"₹{v:,.0f}" for v in yearly["total_sip_inflow_crore"]],
            textposition="outside",
            marker_color="#2980b9",
            name="Annual Total SIP Inflow (₹ cr)",
        ),
        row=1,
        col=1,
    )
    fig_yr.add_trace(
        go.Bar(
            x=yearly["year"].astype(str),
            y=yearly["avg_monthly_sip_crore"],
            text=[f"₹{v:,.0f}" for v in yearly["avg_monthly_sip_crore"]],
            textposition="outside",
            marker_color="#27ae60",
            name="Avg Monthly SIP (₹ cr)",
        ),
        row=1,
        col=2,
        secondary_y=False,
    )
    fig_yr.add_trace(
        go.Scatter(
            x=yearly["year"].astype(str),
            y=yearly["year_end_sip_aum_lakh_crore"],
            mode="lines+markers",
            name="Year-End SIP AUM (₹ Lakh cr)",
            line=dict(color="#8e44ad", width=3),
            marker=dict(size=8),
        ),
        row=1,
        col=2,
        secondary_y=True,
    )
    fig_yr.update_layout(
        title="Year-Wise SIP Inflow & AUM Expansion (2022–2025)",
        template="plotly_white",
        height=550,
        width=1350,
        legend=dict(orientation="h", yanchor="bottom", y=-0.18, xanchor="center", x=0.5),
    )
    fig_yr.update_yaxes(title_text="Total Annual SIP Inflow (₹ Crore)", row=1, col=1, range=[0, yearly["total_sip_inflow_crore"].max() * 1.15])
    fig_yr.update_yaxes(title_text="Avg Monthly SIP Inflow (₹ Crore)", row=1, col=2, secondary_y=False, range=[0, yearly["avg_monthly_sip_crore"].max() * 1.18])
    fig_yr.update_yaxes(title_text="Year-End SIP AUM (₹ Lakh Crore)", row=1, col=2, secondary_y=True)
    return fig_ts, fig_yr


# ---------------------------------------------------------------------------
# 4. Category Inflow Heatmap (Phase 6)
# ---------------------------------------------------------------------------

def prepare_category_inflows(cat_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pivot category inflows chronologically (rows=categories, cols=months) and rank totals."""
    df = cat_df.copy()
    df["month_dt"] = pd.to_datetime(df["month"], format="%Y-%m")
    sorted_months = (
        df[["month", "month_dt"]].drop_duplicates().sort_values("month_dt")["month"].tolist()
    )
    pivot = df.pivot_table(
        index="category",
        columns="month",
        values="net_inflow_crore",
        aggfunc="sum",
    )[sorted_months]

    totals = (
        df.groupby("category", as_index=False)["net_inflow_crore"]
        .agg(total_inflow_crore="sum", avg_monthly_inflow_crore="mean")
        .sort_values("total_inflow_crore", ascending=False)
        .reset_index(drop=True)
    )
    totals["share_pct"] = (totals["total_inflow_crore"] / totals["total_inflow_crore"].sum()) * 100.0
    pivot = pivot.loc[totals["category"]]
    return pivot, totals


def export_category_inflow_charts(
    pivot_df: pd.DataFrame,
    totals_df: pd.DataFrame,
    charts_dir: Path = EDA_CHARTS_DIR,
) -> tuple[Path, Path]:
    """Export `04_category_inflows_heatmap.png` and `04b_category_total_inflows.png`."""
    fig, ax = plt.subplots(figsize=(14, 7.5))
    has_neg = bool((pivot_df.to_numpy() < 0).any())
    cmap = "RdYlGn" if has_neg else "YlGnBu"
    sns.heatmap(
        pivot_df,
        annot=True,
        fmt=",.0f",
        cmap=cmap,
        center=0 if has_neg else None,
        linewidths=0.5,
        cbar_kws={"label": "Net Inflow (₹ Crore)"},
        ax=ax,
    )
    subtitle = "All 144 category-month cells show positive net inflows (₹437 cr to ₹41,952 cr)" if not has_neg else "Red = net outflow, Green = net inflow"
    ax.set_title(f"Monthly Net Inflows by Mutual Fund Category (₹ Crore, FY 2024–25)\n{subtitle}", fontsize=13, fontweight="bold")
    ax.set_xlabel("Month", fontsize=11)
    ax.set_ylabel("Fund Category", fontsize=11)
    p1 = _save_mpl(fig, charts_dir / "04_category_inflows_heatmap.png")

    fig2, ax2 = plt.subplots(figsize=(12, 6.5))
    sns.barplot(data=totals_df, y="category", x="total_inflow_crore", hue="category", palette="Teal_r" if "Teal_r" in plt.colormaps() else "crest", legend=False, ax=ax2)
    for bar, (_, r) in zip(ax2.patches, totals_df.iterrows()):
        ax2.text(
            bar.get_width() + 4500,
            bar.get_y() + bar.get_height() / 2,
            f"₹{r['total_inflow_crore']:,.0f} cr ({r['share_pct']:.1f}%)",
            va="center",
            fontsize=8.5,
        )
    ax2.set_xlim(0, totals_df["total_inflow_crore"].max() * 1.24)
    ax2.set_title("Total Net Inflows by Mutual Fund Category (Apr 2024 – Mar 2025)", fontsize=13, fontweight="bold")
    ax2.set_xlabel("Total Net Inflow (₹ Crore)")
    ax2.set_ylabel("Fund Category")
    ax2.xaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    p2 = _save_mpl(fig2, charts_dir / "04b_category_total_inflows.png")
    return p1, p2


# ---------------------------------------------------------------------------
# 5. Investor Demographics (Phase 7)
# ---------------------------------------------------------------------------

def prepare_demographics(tx_df: pd.DataFrame) -> dict[str, Any]:
    """Summarize investor age groups, SIP amounts by age group, and gender distributions."""
    valid = tx_df.loc[tx_df["amount_inr"].notna() & (tx_df["amount_inr"] > 0)].copy()

    # Unique investor demographic grain
    investors = valid.drop_duplicates(subset=["investor_id"], keep="first").copy()
    age_counts = (
        investors["age_group"]
        .value_counts()
        .reindex(list(AGE_GROUP_ORDER))
        .dropna()
        .astype(int)
        .reset_index()
    )
    age_counts.columns = ["age_group", "investor_count"]
    age_counts["share_pct"] = (age_counts["investor_count"] / age_counts["investor_count"].sum()) * 100.0

    gender_inv = investors["gender"].value_counts().reset_index()
    gender_inv.columns = ["gender", "investor_count"]
    gender_inv["share_pct"] = (gender_inv["investor_count"] / gender_inv["investor_count"].sum()) * 100.0

    sip_tx = valid.loc[valid["transaction_type"] == "SIP"].copy()
    sip_tx["age_group"] = pd.Categorical(sip_tx["age_group"], categories=list(AGE_GROUP_ORDER), ordered=True)
    sip_age_stats = (
        sip_tx.groupby("age_group", observed=True)["amount_inr"]
        .agg(tx_count="count", median_inr="median", mean_inr="mean", total_inr="sum", min_inr="min", max_inr="max")
        .reset_index()
    )

    gender_sip = (
        sip_tx.groupby("gender", as_index=False)["amount_inr"]
        .agg(sip_tx_count="count", total_sip_inr="sum", mean_sip_inr="mean")
    )
    gender_sip["total_sip_crore"] = gender_sip["total_sip_inr"] / 1e7

    return {
        "unique_investors": int(len(investors)),
        "sip_tx": sip_tx,
        "age_counts": age_counts,
        "sip_age_stats": sip_age_stats,
        "gender_investors": gender_inv,
        "gender_sip": gender_sip,
    }


def export_demographic_charts(demo_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> tuple[Path, Path, Path]:
    """Export `05_age_distribution.png`, `05b_sip_amount_by_age.png`, and `05c_gender_distribution.png`."""
    age_counts = demo_info["age_counts"]
    sip_tx = demo_info["sip_tx"]
    gender_inv = demo_info["gender_investors"]
    gender_sip = demo_info["gender_sip"]

    # 05_age_distribution.png
    fig1, ax1 = plt.subplots(figsize=(8.5, 7))
    colors = sns.color_palette("Set2", n_colors=len(age_counts))
    labels = [f"{r['age_group']} ({r['investor_count']:,})" for _, r in age_counts.iterrows()]
    ax1.pie(
        age_counts["investor_count"],
        labels=labels,
        autopct="%1.1f%%",
        startangle=140,
        colors=colors,
        textprops={"fontsize": 10},
    )
    ax1.set_title(
        f"Investor Distribution by Source Age Group (N = {demo_info['unique_investors']:,} Investors)\n"
        "Note: Dataset provides pre-binned buckets (18-25 .. 56+) rather than continuous numeric ages.",
        fontsize=12,
        fontweight="bold",
    )
    p1 = _save_mpl(fig1, charts_dir / "05_age_distribution.png")

    # 05b_sip_amount_by_age.png
    fig2, ax2 = plt.subplots(figsize=(11, 6.5))
    sns.boxplot(
        data=sip_tx,
        x="age_group",
        y="amount_inr",
        hue="age_group",
        order=list(AGE_GROUP_ORDER),
        palette="pastel",
        legend=False,
        ax=ax2,
    )
    medians = sip_tx.groupby("age_group", observed=True)["amount_inr"].median()
    for i, grp_lbl in enumerate(AGE_GROUP_ORDER):
        if grp_lbl in medians.index:
            med_val = float(medians.loc[grp_lbl])
            ax2.text(i, med_val + 1400, f"Med: ₹{med_val:,.0f}", ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax2.set_title(f"SIP Transaction Amount Spread by Age Group (n = {len(sip_tx):,} Valid SIP Transactions)", fontsize=13, fontweight="bold")
    ax2.set_xlabel("Age Group")
    ax2.set_ylabel("SIP Amount (INR)")
    ax2.yaxis.set_major_formatter(mticker.StrMethodFormatter("₹{x:,.0f}"))
    p2 = _save_mpl(fig2, charts_dir / "05b_sip_amount_by_age.png")

    # 05c_gender_distribution.png
    fig3, axes = plt.subplots(1, 2, figsize=(12.5, 5.5))
    sns.barplot(data=gender_inv, x="gender", y="investor_count", hue="gender", palette=["#3498db", "#e84393"], legend=False, ax=axes[0])
    for bar, (_, r) in zip(axes[0].patches, gender_inv.iterrows()):
        axes[0].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 50,
            f"{int(r['investor_count']):,} ({r['share_pct']:.1f}%)",
            ha="center",
            fontsize=9.5,
        )
    axes[0].set_ylim(0, gender_inv["investor_count"].max() * 1.15)
    axes[0].set_title("Unique Investors by Gender\n(No 'Other/Unspecified' present in source data)", fontweight="bold")
    axes[0].set_xlabel("Gender")
    axes[0].set_ylabel("Unique Investors")

    sns.barplot(data=gender_sip, x="gender", y="total_sip_crore", hue="gender", palette=["#3498db", "#e84393"], legend=False, ax=axes[1])
    for bar, (_, r) in zip(axes[1].patches, gender_sip.iterrows()):
        axes[1].text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.35,
            f"₹{r['total_sip_crore']:.2f} cr",
            ha="center",
            fontsize=9.5,
        )
    axes[1].set_ylim(0, gender_sip["total_sip_crore"].max() * 1.15)
    axes[1].set_title("Total SIP Amount by Gender (₹ Crore)", fontweight="bold")
    axes[1].set_xlabel("Gender")
    axes[1].set_ylabel("Total SIP Amount (₹ Crore)")
    fig3.tight_layout()
    p3 = _save_mpl(fig3, charts_dir / "05c_gender_distribution.png")
    return p1, p2, p3


# ---------------------------------------------------------------------------
# 6. Geographic Distribution (Phase 8)
# ---------------------------------------------------------------------------

def prepare_geography(tx_df: pd.DataFrame) -> dict[str, Any]:
    """Aggregate SIP transactions by state (top 15 / all available) and T30 vs B30 tiers."""
    sip_tx = tx_df.loc[(tx_df["transaction_type"] == "SIP") & (tx_df["amount_inr"] > 0)].copy()

    by_state = (
        sip_tx.groupby("state", as_index=False)
        .agg(
            sip_tx_count=("amount_inr", "count"),
            unique_investors=("investor_id", "nunique"),
            total_sip_inr=("amount_inr", "sum"),
        )
        .sort_values("total_sip_inr", ascending=False)
        .reset_index(drop=True)
    )
    by_state["total_sip_crore"] = by_state["total_sip_inr"] / 1e7
    by_state["share_pct"] = (by_state["total_sip_inr"] / by_state["total_sip_inr"].sum()) * 100.0

    by_tier = (
        sip_tx.groupby("city_tier", as_index=False)
        .agg(
            sip_tx_count=("amount_inr", "count"),
            total_sip_inr=("amount_inr", "sum"),
        )
        .sort_values("sip_tx_count", ascending=False)
        .reset_index(drop=True)
    )
    by_tier["total_sip_crore"] = by_tier["total_sip_inr"] / 1e7
    by_tier["tx_share_pct"] = (by_tier["sip_tx_count"] / by_tier["sip_tx_count"].sum()) * 100.0
    by_tier["amount_share_pct"] = (by_tier["total_sip_inr"] / by_tier["total_sip_inr"].sum()) * 100.0

    return {"by_state": by_state.head(15), "total_states": int(len(by_state)), "by_tier": by_tier}


def export_geography_charts(geo_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> tuple[Path, Path]:
    """Export `06_state_wise_sip.png` and `06b_t30_b30_distribution.png`."""
    by_state = geo_info["by_state"]
    by_tier = geo_info["by_tier"]

    fig1, ax1 = plt.subplots(figsize=(12, 6.5))
    sns.barplot(data=by_state, y="state", x="total_sip_crore", hue="state", palette="mako", legend=False, ax=ax1)
    for bar, (_, r) in zip(ax1.patches, by_state.iterrows()):
        ax1.text(
            bar.get_width() + 0.03,
            bar.get_y() + bar.get_height() / 2,
            f"₹{r['total_sip_crore']:.2f} cr ({r['sip_tx_count']:,} tx)",
            va="center",
            fontsize=8.5,
        )
    ax1.set_xlim(0, by_state["total_sip_crore"].max() * 1.28)
    ax1.set_title(
        f"SIP Investment Amount by State (Top {len(by_state)} / All Available States, ₹ Crore)",
        fontsize=13,
        fontweight="bold",
    )
    ax1.set_xlabel("Total SIP Amount (₹ Crore)")
    ax1.set_ylabel("State")
    p1 = _save_mpl(fig1, charts_dir / "06_state_wise_sip.png")

    fig2, axes = plt.subplots(1, 2, figsize=(12, 5.5))
    colors = ["#2980b9", "#f39c12"]
    axes[0].pie(
        by_tier["sip_tx_count"],
        labels=[f"{r['city_tier']} ({r['sip_tx_count']:,})" for _, r in by_tier.iterrows()],
        autopct="%1.1f%%",
        startangle=120,
        colors=colors,
    )
    axes[0].set_title("T30 vs. B30 Share by SIP Transaction Count", fontweight="bold")
    axes[1].pie(
        by_tier["total_sip_crore"],
        labels=[f"{r['city_tier']} (₹{r['total_sip_crore']:.2f} cr)" for _, r in by_tier.iterrows()],
        autopct="%1.1f%%",
        startangle=120,
        colors=colors,
    )
    axes[1].set_title("T30 vs. B30 Share by SIP Amount (₹ Crore)", fontweight="bold")
    fig2.suptitle("City-Tier (T30 vs. B30) SIP Distribution", fontsize=13, fontweight="bold", y=1.02)
    fig2.tight_layout()
    p2 = _save_mpl(fig2, charts_dir / "06b_t30_b30_distribution.png")
    return p1, p2


# ---------------------------------------------------------------------------
# 7. Folio Count Growth (Phase 9)
# ---------------------------------------------------------------------------

def prepare_folio_growth(folio_df: pd.DataFrame) -> dict[str, Any]:
    """Compute folio growth metrics, endpoint totals, and fastest-growth periods."""
    df = folio_df.copy()
    df["month_dt"] = pd.to_datetime(df["month"], format="%Y-%m")
    df = df.sort_values("month_dt").reset_index(drop=True)
    df["abs_change_crore"] = df["total_folios_crore"].diff()
    df["pct_change"] = df["total_folios_crore"].pct_change() * 100.0
    df["months_elapsed"] = df["month_dt"].diff().dt.days / 30.4375
    df["monthly_growth_rate_pct"] = df["pct_change"] / df["months_elapsed"]

    start_val = float(df["total_folios_crore"].iloc[0])
    end_val = float(df["total_folios_crore"].iloc[-1])
    abs_growth = end_val - start_val
    pct_growth = (abs_growth / start_val) * 100.0

    fastest_step = df.dropna(subset=["pct_change"]).loc[df["pct_change"].idxmax()]
    fastest_rate = df.dropna(subset=["monthly_growth_rate_pct"]).loc[df["monthly_growth_rate_pct"].idxmax()]

    return {
        "df": df,
        "start_month": str(df["month"].iloc[0]),
        "start_folios_crore": start_val,
        "end_month": str(df["month"].iloc[-1]),
        "end_folios_crore": end_val,
        "abs_growth_crore": abs_growth,
        "pct_growth": pct_growth,
        "fastest_step_month": str(fastest_step["month"]),
        "fastest_step_pct": float(fastest_step["pct_change"]),
        "fastest_rate_month": str(fastest_rate["month"]),
        "fastest_rate_monthly_pct": float(fastest_rate["monthly_growth_rate_pct"]),
    }


def export_folio_charts(folio_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> tuple[Path, Path]:
    """Export `07_folio_growth.png` and `07b_folio_growth_pct.png`."""
    df = folio_info["df"]

    fig1, ax1 = plt.subplots(figsize=(13, 6.5))
    ax1.plot(df["month_dt"], df["total_folios_crore"], marker="o", linewidth=2.8, color="#1f77b4", label="Total Folios")
    ax1.plot(df["month_dt"], df["equity_folios_crore"], marker="s", linewidth=2.0, color="#2ecc71", label="Equity Folios")
    ax1.plot(df["month_dt"], df["debt_folios_crore"], linestyle="--", linewidth=1.8, color="#e67e22", label="Debt Folios")
    ax1.plot(df["month_dt"], df["hybrid_folios_crore"], linestyle=":", linewidth=1.8, color="#9b59b6", label="Hybrid Folios")
    ax1.plot(df["month_dt"], df["others_folios_crore"], linestyle="-.", linewidth=1.8, color="#7f8c8d", label="Other Folios")

    ax1.annotate(
        f"Start ({folio_info['start_month']}):\n{folio_info['start_folios_crore']:.2f} cr",
        xy=(df["month_dt"].iloc[0], folio_info["start_folios_crore"]),
        xytext=(df["month_dt"].iloc[0], folio_info["start_folios_crore"] + 3.2),
        arrowprops=dict(arrowstyle="->", color="#1f77b4"),
        fontsize=9.5,
        fontweight="bold",
    )
    milestone = df.loc[df["total_folios_crore"] >= 20.0].iloc[0]
    ax1.annotate(
        f"20+ Cr Milestone ({milestone['month']}):\n{milestone['total_folios_crore']:.2f} cr",
        xy=(milestone["month_dt"], milestone["total_folios_crore"]),
        xytext=(milestone["month_dt"] - pd.DateOffset(months=7), milestone["total_folios_crore"] + 2.8),
        arrowprops=dict(arrowstyle="->", color="#111111"),
        fontsize=9,
    )
    ax1.annotate(
        f"End ({folio_info['end_month']}):\n{folio_info['end_folios_crore']:.2f} cr (+{folio_info['pct_growth']:.1f}%)",
        xy=(df["month_dt"].iloc[-1], folio_info["end_folios_crore"]),
        xytext=(df["month_dt"].iloc[-1] - pd.DateOffset(months=9), folio_info["end_folios_crore"] - 4.0),
        arrowprops=dict(arrowstyle="->", color="#1f77b4"),
        fontsize=9.5,
        fontweight="bold",
    )
    ax1.set_title("Industry Mutual Fund Folio Count Growth (Jan 2022 – Dec 2025)", fontsize=14, fontweight="bold")
    ax1.set_xlabel("Month")
    ax1.set_ylabel("Folio Count (Crore)")
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax1.legend(loc="upper left", frameon=True)
    ax1.grid(True, linestyle="--", alpha=0.4)
    p1 = _save_mpl(fig1, charts_dir / "07_folio_growth.png")

    step_df = df.dropna(subset=["pct_change"]).copy()
    fig2, ax2 = plt.subplots(figsize=(13, 5.5))
    colors = ["#27ae60" if v >= 0 else "#e74c3c" for v in step_df["pct_change"]]
    ax2.bar(step_df["month"], step_df["pct_change"], color=colors, alpha=0.85, label="Snapshot-to-Snapshot % Change")
    ax2.plot(step_df["month"], step_df["monthly_growth_rate_pct"], color="#1f77b4", marker="o", linewidth=2, label="Normalized Monthly Growth Rate (%/mo)")
    ax2.axhline(0.0, color="black", linewidth=0.8)
    plt.setp(ax2.get_xticklabels(), rotation=45, ha="right")
    ax2.set_title("Industry Folio Growth Percentage Change Across Reporting Snapshots (2022–2025)", fontsize=13, fontweight="bold")
    ax2.set_xlabel("Reporting Snapshot Month")
    ax2.set_ylabel("Growth Rate (%)")
    ax2.legend()
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    p2 = _save_mpl(fig2, charts_dir / "07b_folio_growth_pct.png")
    return p1, p2


# ---------------------------------------------------------------------------
# 8. NAV Return Correlation Matrix (Phase 10)
# ---------------------------------------------------------------------------

def compute_return_correlation(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    perf_df: pd.DataFrame,
    n_funds: int = 10,
) -> dict[str, Any]:
    """Select 10 reproducible multi-category funds and compute pairwise daily return correlations."""
    merged = fund_master_df[["amfi_code", "scheme_name", "category", "sub_category"]].merge(
        perf_df[["amfi_code", "aum_crore"]], on="amfi_code", how="left"
    )
    # Pick top-AUM scheme per distinct sub-category first, then fill if needed
    top_per_subcat = (
        merged.sort_values(["aum_crore", "amfi_code"], ascending=[False, True])
        .groupby("sub_category", as_index=False)
        .head(1)
        .sort_values(["category", "aum_crore"], ascending=[True, False])
    )
    selected = top_per_subcat.head(n_funds).copy()
    if len(selected) < n_funds:
        rem = merged.loc[~merged["amfi_code"].isin(selected["amfi_code"])].sort_values("aum_crore", ascending=False)
        selected = pd.concat([selected, rem.head(n_funds - len(selected))], ignore_index=True)

    selected = selected.sort_values(["category", "amfi_code"]).reset_index(drop=True)
    codes = selected["amfi_code"].astype(int).tolist()

    ret_df, _ = compute_daily_returns(nav_df.loc[nav_df["amfi_code"].isin(codes)], fund_master_df=selected)
    ret_valid = ret_df.dropna(subset=["daily_return"])
    pivot_ret = ret_valid.pivot(index="date", columns="amfi_code", values="daily_return").dropna()

    short_labels = {
        int(r["amfi_code"]): f"{str(r['scheme_name']).split(' - ')[0]} ({r['sub_category']})"
        for _, r in selected.iterrows()
    }
    labeled_ret = pivot_ret[[c for c in codes if c in pivot_ret.columns]].rename(columns=short_labels)
    corr_matrix = labeled_ret.corr(method="pearson")

    # Find highest and lowest distinct off-diagonal pairs
    pairs: list[tuple[str, str, float]] = []
    cols = list(corr_matrix.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            pairs.append((cols[i], cols[j], float(corr_matrix.iloc[i, j])))
    pairs.sort(key=lambda x: x[2], reverse=True)

    return {
        "selected_funds": selected,
        "aligned_returns": labeled_ret,
        "corr_matrix": corr_matrix,
        "common_dates_count": int(len(labeled_ret)),
        "highest_pair": pairs[0] if pairs else None,
        "lowest_pair": pairs[-1] if pairs else None,
    }


def export_correlation_chart(corr_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> Path:
    """Export `08_return_correlation.png` Seaborn heatmap."""
    corr = corr_info["corr_matrix"]
    fig, ax = plt.subplots(figsize=(12.5, 10))
    sns.heatmap(
        corr,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        center=0.0,
        vmin=-1.0,
        vmax=1.0,
        square=True,
        linewidths=0.6,
        cbar_kws={"label": "Pearson Daily Return Correlation"},
        ax=ax,
    )
    ax.set_title(
        f"Daily NAV Return Correlation Matrix Across 10 Diverse Mutual Funds\n"
        f"(Common Trading Dates: {corr_info['common_dates_count']:,})",
        fontsize=13,
        fontweight="bold",
        pad=14,
    )
    ax.set_xlabel("Mutual Fund Scheme", fontsize=11)
    ax.set_ylabel("Mutual Fund Scheme", fontsize=11)
    plt.setp(ax.get_xticklabels(), rotation=35, ha="right", fontsize=9)
    plt.setp(ax.get_yticklabels(), rotation=0, fontsize=9)
    return _save_mpl(fig, charts_dir / "08_return_correlation.png")


# ---------------------------------------------------------------------------
# 9. Sector Allocation Donut Chart (Phase 11)
# ---------------------------------------------------------------------------

def prepare_sector_allocation(holdings_df: pd.DataFrame, perf_df: pd.DataFrame) -> dict[str, Any]:
    """Compute AUM-weighted sector allocation across equity portfolio holdings."""
    merged = holdings_df.merge(perf_df[["amfi_code", "aum_crore"]], on="amfi_code", how="left")
    if merged["aum_crore"].isna().any():
        raise ValueError("Missing scheme AUM while weighting equity sector holdings.")

    # Normalize each scheme's raw weight_pct slightly if rounding caused 99.98..100.02%
    scheme_weight_sums = merged.groupby("amfi_code")["weight_pct"].transform("sum")
    merged["norm_scheme_weight"] = merged["weight_pct"] / scheme_weight_sums
    merged["aum_weighted_cr"] = merged["norm_scheme_weight"] * merged["aum_crore"]

    total_equity_aum_cr = float(merged.groupby("amfi_code")["aum_crore"].first().sum())
    sector_df = (
        merged.groupby("sector", as_index=False)
        .agg(
            aum_weighted_cr=("aum_weighted_cr", "sum"),
            schemes_holding=("amfi_code", "nunique"),
            holdings_count=("stock_symbol", "count"),
            equal_avg_weight_pct=("weight_pct", "mean"),
        )
        .sort_values("aum_weighted_cr", ascending=False)
        .reset_index(drop=True)
    )
    sector_df["allocation_pct"] = (sector_df["aum_weighted_cr"] / total_equity_aum_cr) * 100.0

    return {
        "sector_df": sector_df,
        "equity_schemes_count": int(merged["amfi_code"].nunique()),
        "total_equity_aum_cr": total_equity_aum_cr,
        "method": "AUM-weighted aggregation across all 34 equity schemes",
    }


def export_sector_charts(sector_info: dict[str, Any], charts_dir: Path = EDA_CHARTS_DIR) -> tuple[Path, Path]:
    """Export `09_sector_allocation.png` donut chart and `09b_top_sectors.png`."""
    sdf = sector_info["sector_df"].copy()

    # Donut chart: show top 9 sectors individually and group remaining small tail (<3%) in donut label clarity if needed,
    # OR plot all 14 with percentage labels on >=4% slices and full legend with exact ₹ cr & %!
    fig1, ax1 = plt.subplots(figsize=(12, 8))
    colors = sns.color_palette("tab20", n_colors=len(sdf))
    wedges, _, autotexts = ax1.pie(
        sdf["allocation_pct"],
        labels=None,
        autopct=lambda pct: f"{pct:.1f}%" if pct >= 3.5 else "",
        pctdistance=0.78,
        startangle=140,
        colors=colors,
        wedgeprops=dict(width=0.42, edgecolor="white", linewidth=1.5),
    )
    for at in autotexts:
        at.set_fontsize(9)
        at.set_fontweight("bold")

    ax1.text(
        0,
        0,
        f"Equity AUM\n₹{sector_info['total_equity_aum_cr']:,.0f} cr\n({sector_info['equity_schemes_count']} Funds)",
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
    )
    legend_labels = [
        f"{r['sector']}: {r['allocation_pct']:.2f}% (₹{r['aum_weighted_cr']:,.0f} cr)"
        for _, r in sdf.iterrows()
    ]
    ax1.legend(
        wedges,
        legend_labels,
        title="Sector (AUM-Weighted Allocation)",
        loc="center left",
        bbox_to_anchor=(0.98, 0.5),
        fontsize=8.8,
        frameon=True,
    )
    ax1.set_title(
        "Equity Fund Portfolio Sector Allocation (AUM-Weighted Donut Chart)",
        fontsize=14,
        fontweight="bold",
        pad=14,
    )
    p1 = _save_mpl(fig1, charts_dir / "09_sector_allocation.png")

    fig2, ax2 = plt.subplots(figsize=(12, 6.5))
    sns.barplot(data=sdf, y="sector", x="allocation_pct", hue="sector", palette="viridis", legend=False, ax=ax2)
    for bar, (_, r) in zip(ax2.patches, sdf.iterrows()):
        ax2.text(
            bar.get_width() + 0.25,
            bar.get_y() + bar.get_height() / 2,
            f"{r['allocation_pct']:.2f}% | ₹{r['aum_weighted_cr']:,.0f} cr ({int(r['schemes_holding'])} funds)",
            va="center",
            fontsize=8.5,
        )
    ax2.set_xlim(0, sdf["allocation_pct"].max() * 1.35)
    ax2.set_title("Sector Allocation Ranking Across Equity Schemes (AUM-Weighted %)", fontsize=13, fontweight="bold")
    ax2.set_xlabel("AUM-Weighted Allocation (%)")
    ax2.set_ylabel("Sector")
    p2 = _save_mpl(fig2, charts_dir / "09b_top_sectors.png")
    return p1, p2


# ---------------------------------------------------------------------------
# 10. Supplementary Chart: Volatility & Fund Category Distribution (Phase 12)
# ---------------------------------------------------------------------------

def export_supplementary_chart(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    charts_dir: Path = EDA_CHARTS_DIR,
) -> Path:
    """Export `10_fund_volatility_and_categories.png` (annualized volatility & category mix)."""
    ret_df, _ = compute_daily_returns(nav_df, fund_master_df=fund_master_df)
    vol_df = (
        ret_df.dropna(subset=["daily_return"])
        .groupby(["amfi_code", "scheme_name", "category", "sub_category"], as_index=False)["daily_return"]
        .std(ddof=1)
    )
    vol_df["ann_vol_pct"] = vol_df["daily_return"] * np.sqrt(TRADING_DAYS_PER_YEAR) * 100.0
    subcat_counts = (
        fund_master_df.groupby(["sub_category", "category"], as_index=False)["amfi_code"]
        .count()
        .rename(columns={"amfi_code": "scheme_count"})
        .sort_values("scheme_count", ascending=False)
    )

    fig, axes = plt.subplots(1, 2, figsize=(15, 6.5))
    order_sub = (
        vol_df.groupby("sub_category")["ann_vol_pct"].median().sort_values(ascending=False).index.tolist()
    )
    sns.boxplot(
        data=vol_df,
        y="sub_category",
        x="ann_vol_pct",
        hue="category",
        order=order_sub,
        palette={"Equity": "#3498db", "Debt": "#2ecc71"},
        ax=axes[0],
    )
    axes[0].set_title("Annualized Return Volatility by Sub-Category (40 Schemes)", fontweight="bold")
    axes[0].set_xlabel("Annualized Volatility (%)")
    axes[0].set_ylabel("Sub-Category")
    axes[0].legend(title="Category")

    sns.barplot(
        data=subcat_counts,
        y="sub_category",
        x="scheme_count",
        hue="category",
        palette={"Equity": "#3498db", "Debt": "#2ecc71"},
        dodge=False,
        ax=axes[1],
    )
    for bar in axes[1].patches:
        w = bar.get_width()
        if w > 0:
            axes[1].text(w + 0.2, bar.get_y() + bar.get_height() / 2, f"{int(w)}", va="center", fontsize=9)
    axes[1].set_xlim(0, subcat_counts["scheme_count"].max() * 1.18)
    axes[1].set_title("Fund Master Scheme Distribution by Sub-Category (N = 40)", fontweight="bold")
    axes[1].set_xlabel("Number of Schemes")
    axes[1].set_ylabel("")
    axes[1].legend(title="Category")
    fig.tight_layout()
    return _save_mpl(fig, charts_dir / "10_fund_volatility_and_categories.png")


# ---------------------------------------------------------------------------
# 11. Ten Key Findings & Complete EDA Pipeline Orchestrator (Phase 13-18)
# ---------------------------------------------------------------------------

def build_ten_eda_findings(results: dict[str, Any]) -> list[dict[str, str]]:
    """Build 10 evidence-backed EDA findings directly from computed results."""
    pr = results["nav_period_returns"]
    eq_23 = pr.loc[pr["category"] == "Equity", "ret_2023_pct"]
    eq_24 = pr.loc[pr["category"] == "Equity", "ret_2024_pct"]
    aum_top = results["aum_info"]["latest"].iloc[0]
    sip_info = results["sip_info"]
    cat_top = results["category_totals"].iloc[0]
    cat_total_sum = float(results["category_totals"]["total_inflow_crore"].sum())
    demo = results["demo_info"]
    top_age = demo["age_counts"].sort_values("investor_count", ascending=False).iloc[0]
    male_row = demo["gender_investors"].loc[demo["gender_investors"]["gender"] == "Male"].iloc[0]
    female_row = demo["gender_investors"].loc[demo["gender_investors"]["gender"] == "Female"].iloc[0]
    geo = results["geo_info"]
    top_state = geo["by_state"].iloc[0]
    t30_row = geo["by_tier"].loc[geo["by_tier"]["city_tier"] == "T30"].iloc[0]
    b30_row = geo["by_tier"].loc[geo["by_tier"]["city_tier"] == "B30"].iloc[0]
    fol = results["folio_info"]
    corr = results["corr_info"]
    hi_p = corr["highest_pair"]
    lo_p = corr["lowest_pair"]
    sec_df = results["sector_info"]["sector_df"]
    top_sec = sec_df.iloc[0]
    top3_sec_pct = float(sec_df.head(3)["allocation_pct"].sum())

    return [
        {
            "title": "Finding 1 — NAV Movement & Regime Dispersion (2023 vs. 2024)",
            "insight": (
                "Equity mutual funds recorded broad gains in 2023 before median performance cooled sharply with wide cross-fund dispersion in 2024, while Debt funds delivered steady single-digit progression across both windows."
            ),
            "evidence": (
                f"Across 34 Equity schemes, 2023 annual return averaged +{eq_23.mean():.2f}% (median +{eq_23.median():.2f}%, range {eq_23.min():.2f}% to +{eq_23.max():.2f}%), "
                f"whereas 2024 median return fell to +{eq_24.median():.2f}% (mean +{eq_24.mean():.2f}%, range {eq_24.min():.2f}% to +{eq_24.max():.2f}%)."
            ),
            "chart": "`01_nav_trends.png`, `01b_nav_normalized_comparison.png`",
        },
        {
            "title": "Finding 2 — Fund House AUM Concentration",
            "insight": (
                "Industry assets remain concentrated among the top three AMCs, led decisively by SBI Mutual Fund at ₹12.50 lakh crore as of December 2025."
            ),
            "evidence": (
                f"{aum_top['fund_house']} reached ₹{aum_top['aum_crore']:,} crore (₹{aum_top['aum_lakh_crore']:.2f} lakh crore, "
                f"{aum_top['market_share_pct']:.2f}% market share across the 10 AMCs) on {results['aum_info']['latest_date']}, "
                f"up +{aum_top['total_growth_pct']:.2f}% from {results['aum_info']['earliest_date']}."
            ),
            "chart": "`02_aum_growth.png`, `02b_top_fund_houses.png`",
        },
        {
            "title": "Finding 3 — Sustained SIP Inflow Expansion & Registration Anomaly",
            "insight": (
                "Monthly SIP inflows climbed persistently from early 2022 to an all-time peak of ₹31,002 crore in December 2025, even as new account registrations exhibited an isolated spike in April 2025."
            ),
            "evidence": (
                f"Monthly SIP inflows rose from ₹{sip_info['monthly']['sip_inflow_crore'].iloc[0]:,.0f} crore (2022-01) to a record ₹{sip_info['dec_2025_inflow_crore']:,.0f} crore in {sip_info['ath_month']} "
                f"(+{(sip_info['dec_2025_inflow_crore'] / sip_info['monthly']['sip_inflow_crore'].iloc[0] - 1)*100:.1f}%), "
                f"while new SIP accounts spiked to {sip_info['reg_spike_lakh']:.2f} lakh in {sip_info['reg_spike_month']} (vs. 7.5–10.5 lakh in other months)."
            ),
            "chart": "`03_sip_inflows.png`, `03b_sip_yearly_comparison.png`",
        },
        {
            "title": "Finding 4 — Category Net Inflow Dominance",
            "insight": (
                "Liquid funds captured nearly half of all FY 2024–25 industry category net inflows, with all 12 tracked categories remaining net-positive every month."
            ),
            "evidence": (
                f"{cat_top['category']} led with ₹{cat_top['total_inflow_crore']:,.0f} crore ({cat_top['share_pct']:.2f}% of the ₹{cat_total_sum:,.0f} crore total across all 12 categories in 2024-04..2025-03; zero negative monthly cells)."
            ),
            "chart": "`04_category_inflows_heatmap.png`, `04b_category_total_inflows.png`",
        },
        {
            "title": "Finding 5 — Young-Adult Investor Concentration (Age Distribution)",
            "insight": (
                "Investors aged 26–35 form the largest demographic cohort by account share, while median SIP ticket sizes remain tightly clustered across age buckets."
            ),
            "evidence": (
                f"Among {demo['unique_investors']:,} unique investors, `{top_age['age_group']}` accounts for {int(top_age['investor_count']):,} investors ({top_age['share_pct']:.2f}%). "
                "(Note: Source data uses pre-binned `age_group` labels `18-25`..`56+` rather than raw numeric ages.)"
            ),
            "chart": "`05_age_distribution.png`, `05b_sip_amount_by_age.png`",
        },
        {
            "title": "Finding 6 — Investor Gender Skew",
            "insight": (
                "Participation in the transaction dataset is skewed roughly 2:1 toward male investors in both investor headcount and total SIP capital deployed."
            ),
            "evidence": (
                f"Male investors represent {int(male_row['investor_count']):,} of {demo['unique_investors']:,} unique investors ({male_row['share_pct']:.2f}%), "
                f"compared with {int(female_row['investor_count']):,} Female investors ({female_row['share_pct']:.2f}%); zero 'Other/Unspecified' records exist."
            ),
            "chart": "`05c_gender_distribution.png`",
        },
        {
            "title": "Finding 7 — Geographic & City-Tier (T30 vs. B30) SIP Distribution",
            "insight": (
                "T30 cities generate roughly two-thirds of SIP transactions and SIP volume, while state-level SIP inflows are distributed fairly evenly across the 12 represented states."
            ),
            "evidence": (
                f"Top state `{top_state['state']}` contributed ₹{top_state['total_sip_crore']:.2f} crore across {int(top_state['sip_tx_count']):,} SIPs ({top_state['share_pct']:.2f}% of SIP total); "
                f"`{t30_row['city_tier']}` accounts for {t30_row['tx_share_pct']:.2f}% of SIP counts ({t30_row['amount_share_pct']:.2f}% of SIP INR) vs. `{b30_row['city_tier']}` at {b30_row['tx_share_pct']:.2f}%."
            ),
            "chart": "`06_state_wise_sip.png`, `06b_t30_b30_distribution.png`",
        },
        {
            "title": "Finding 8 — Industry Folio Count Nearly Doubled (2022–2025)",
            "insight": (
                "Total industry mutual fund folios nearly doubled between January 2022 and December 2025, driven primarily by sustained Equity folio expansion."
            ),
            "evidence": (
                f"Folios grew from {fol['start_folios_crore']:.2f} crore ({fol['start_month']}) to {fol['end_folios_crore']:.2f} crore ({fol['end_month']}), "
                f"an absolute gain of +{fol['abs_growth_crore']:.2f} crore (+{fol['pct_growth']:.2f}%); largest single-snapshot jump occurred at {fol['fastest_step_month']} (+{fol['fastest_step_pct']:.2f}%)."
            ),
            "chart": "`07_folio_growth.png`, `07b_folio_growth_pct.png`",
        },
        {
            "title": "Finding 9 — Low Cross-Scheme Daily Return Correlation",
            "insight": (
                "Pairwise daily return correlations across the 10 representative multi-category schemes stay tightly clustered near zero, indicating independent daily NAV trajectories in the synthetic dataset."
            ),
            "evidence": (
                f"Across {corr['common_dates_count']:,} common trading dates, pairwise Pearson correlations ranged from "
                f"{lo_p[2]:.4f} ({lo_p[0]} vs. {lo_p[1]}) to +{hi_p[2]:.4f} ({hi_p[0]} vs. {hi_p[1]}). Correlation reflects historical co-movement only and does not guarantee future diversification."
            ),
            "chart": "`08_return_correlation.png`",
        },
        {
            "title": "Finding 10 — AUM-Weighted Equity Sector Concentration",
            "insight": (
                "Banking, IT, and Pharma form the core of equity mutual fund portfolios, representing nearly half of AUM-weighted holdings across the 34 equity schemes."
            ),
            "evidence": (
                f"`{top_sec['sector']}` leads at {top_sec['allocation_pct']:.2f}% (₹{top_sec['aum_weighted_cr']:,.0f} crore across {int(top_sec['schemes_holding'])} equity schemes), "
                f"and the top 3 sectors combined account for {top3_sec_pct:.2f}% of total equity AUM (₹{results['sector_info']['total_equity_aum_cr']:,.0f} crore)."
            ),
            "chart": "`09_sector_allocation.png`, `09b_top_sectors.png`",
        },
    ]


def write_eda_reports(
    findings: list[dict[str, str]],
    chart_paths: list[Path],
    results: dict[str, Any],
    findings_path: Path = EDA_FINDINGS_PATH,
    summary_path: Path = EDA_SUMMARY_PATH,
) -> tuple[Path, Path]:
    """Write `reports/outputs/EDA_findings.md` and `reports/outputs/EDA_summary.txt`."""
    findings_path.parent.mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# Mutual Fund Exploratory Data Analysis — 10 Key Findings",
        "",
        f"**Datasets Analyzed:** 10 cleaned CSVs (`data/processed/`) | **Schemes:** {len(results['datasets']['fund_master'])} | **Charts Exported:** {len(chart_paths)}",
        "",
    ]
    for f in findings:
        md_lines.extend(
            [
                f"### {f['title']}",
                "",
                f"{f['insight']}",
                "",
                f"- **Evidence:** {f['evidence']}",
                f"- **Supporting chart(s):** {f['chart']}",
                "",
            ]
        )
    findings_path.write_text("\n".join(md_lines), encoding="utf-8")

    txt_lines = [
        "=" * 80,
        "BLUESTOCK MUTUAL FUND ANALYTICS — DAY 3 EDA EXECUTION SUMMARY",
        "=" * 80,
        f"Datasets Analyzed      : {len(results['datasets'])}",
        f"Schemes Analyzed       : {len(results['datasets']['fund_master'])}",
        f"NAV Date Coverage      : {results['nav_trends_df']['date'].min()} to {results['nav_trends_df']['date'].max()}",
        f"SIP Date Coverage      : {results['sip_info']['monthly']['month'].min()} to {results['sip_info']['monthly']['month'].max()}",
        f"Exported PNG Charts    : {len(chart_paths)} -> {EDA_CHARTS_DIR}",
        "",
        "Exported Files:",
    ]
    for p in chart_paths:
        txt_lines.append(f"  - {p.name} ({p.stat().st_size:,} bytes)")
    txt_lines.append("")
    txt_lines.append("Ten Key Findings:")
    for i, f in enumerate(findings, start=1):
        txt_lines.append(f"  {i:2d}. {f['title']}: {f['insight']}")
    summary_path.write_text("\n".join(txt_lines), encoding="utf-8")
    return findings_path, summary_path


def run_eda_pipeline(
    processed_dir: Path = PROCESSED_DATA_DIR,
    charts_dir: Path = EDA_CHARTS_DIR,
    findings_path: Path = EDA_FINDINGS_PATH,
    summary_path: Path = EDA_SUMMARY_PATH,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Execute the complete Day 3 Exploratory Data Analysis workflow and export all PNG charts & reports."""
    log = logger or get_logger("src.analytics.eda")
    sns.set_theme(style="whitegrid", context="notebook")

    datasets = load_eda_datasets(processed_dir=processed_dir)
    nav_trends_df, nav_period_returns = prepare_nav_trends(datasets["nav_history"], datasets["fund_master"])
    fig_nav_raw, fig_nav_norm = build_nav_trend_figures(nav_trends_df)
    p_01 = _save_plotly(fig_nav_raw, charts_dir / "01_nav_trends.png", width=1400, height=850)
    p_01b = _save_plotly(fig_nav_norm, charts_dir / "01b_nav_normalized_comparison.png", width=1400, height=650)

    aum_info = prepare_aum_analysis(datasets["aum_by_fund_house"])
    p_02, p_02b = export_aum_charts(aum_info, charts_dir=charts_dir)

    sip_info = prepare_sip_analysis(datasets["monthly_sip_inflows"])
    fig_sip_ts, fig_sip_yr = build_sip_figures(sip_info)
    p_03 = _save_plotly(fig_sip_ts, charts_dir / "03_sip_inflows.png", width=1350, height=780)
    p_03b = _save_plotly(fig_sip_yr, charts_dir / "03b_sip_yearly_comparison.png", width=1350, height=550)

    cat_pivot, cat_totals = prepare_category_inflows(datasets["category_inflows"])
    p_04, p_04b = export_category_inflow_charts(cat_pivot, cat_totals, charts_dir=charts_dir)

    demo_info = prepare_demographics(datasets["investor_transactions"])
    p_05, p_05b, p_05c = export_demographic_charts(demo_info, charts_dir=charts_dir)

    geo_info = prepare_geography(datasets["investor_transactions"])
    p_06, p_06b = export_geography_charts(geo_info, charts_dir=charts_dir)

    folio_info = prepare_folio_growth(datasets["industry_folio_count"])
    p_07, p_07b = export_folio_charts(folio_info, charts_dir=charts_dir)

    corr_info = compute_return_correlation(datasets["nav_history"], datasets["fund_master"], datasets["scheme_performance"])
    p_08 = export_correlation_chart(corr_info, charts_dir=charts_dir)

    sector_info = prepare_sector_allocation(datasets["portfolio_holdings"], datasets["scheme_performance"])
    p_09, p_09b = export_sector_charts(sector_info, charts_dir=charts_dir)

    p_10 = export_supplementary_chart(datasets["nav_history"], datasets["fund_master"], charts_dir=charts_dir)

    chart_paths = [
        p_01, p_01b, p_02, p_02b, p_03, p_03b, p_04, p_04b,
        p_05, p_05b, p_05c, p_06, p_06b, p_07, p_07b, p_08, p_09, p_09b, p_10,
    ]

    results: dict[str, Any] = {
        "datasets": datasets,
        "nav_trends_df": nav_trends_df,
        "nav_period_returns": nav_period_returns,
        "aum_info": aum_info,
        "sip_info": sip_info,
        "category_pivot": cat_pivot,
        "category_totals": cat_totals,
        "demo_info": demo_info,
        "geo_info": geo_info,
        "folio_info": folio_info,
        "corr_info": corr_info,
        "sector_info": sector_info,
        "chart_paths": chart_paths,
        "figures": {
            "nav_raw": fig_nav_raw,
            "nav_norm": fig_nav_norm,
            "sip_ts": fig_sip_ts,
            "sip_yr": fig_sip_yr,
        },
    }
    findings = build_ten_eda_findings(results)
    write_eda_reports(findings, chart_paths, results, findings_path=findings_path, summary_path=summary_path)
    results["findings"] = findings

    log.info("Day 3 EDA complete: %d PNG charts exported to %s", len(chart_paths), charts_dir)
    return results
