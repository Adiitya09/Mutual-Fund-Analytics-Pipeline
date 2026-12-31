"""Optional Interactive Streamlit Dashboard Prototype (Bonus B2).

Run locally when `streamlit` is installed:
    pip install streamlit
    streamlit run dashboard/streamlit_app.py

NOTE: This optional Streamlit prototype complements — and never replaces —
the Power BI specification in `dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md`.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics.advanced import (  # noqa: E402
    compute_investor_cohorts,
    compute_sector_hhi,
    compute_sip_continuity,
)
from src.analytics.recommender import recommend_funds  # noqa: E402
from src.config.settings import (  # noqa: E402
    ALPHA_BETA_PATH,
    CAGR_COMPARISON_PATH,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    VAR_CVAR_REPORT_PATH,
)


def load_dashboard_bundle(processed_dir: Path = PROCESSED_DATA_DIR) -> dict[str, Any]:
    """Load and merge all cleaned datasets and computed reports cleanly for UI filtering."""
    fm = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["nav_history"])
    aum = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["aum_by_fund_house"])
    sip = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["monthly_sip_inflows"])
    fol = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["industry_folio_count"])
    tx = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["investor_transactions"])
    holdings = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["portfolio_holdings"])

    scorecard = pd.read_csv(FUND_SCORECARD_PATH)
    cagr = pd.read_csv(CAGR_COMPARISON_PATH)
    var_df = pd.read_csv(VAR_CVAR_REPORT_PATH)
    alpha_beta = pd.read_csv(ALPHA_BETA_PATH)

    master_metrics = (
        fm[["amfi_code", "fund_house", "category", "sub_category", "plan"]]
        .merge(scorecard, left_on="amfi_code", right_on="Scheme Code", how="inner")
        .merge(
            var_df[["AMFI Code", "Risk Grade", "VaR 95% (Positive Loss)", "CVaR 95% (Positive Loss)"]],
            left_on="amfi_code",
            right_on="AMFI Code",
            how="left",
        )
        .merge(
            alpha_beta[["Scheme Code", "CAPM Jensen Alpha (Annualized)", "R-Squared"]],
            on="Scheme Code",
            how="left",
        )
    )
    cohorts = compute_investor_cohorts(tx, fm)["cohort_summary"]
    sip_cont_df, sip_cont_meta = compute_sip_continuity(tx)
    hhi_df = compute_sector_hhi(holdings, fm)

    return {
        "fund_master": fm,
        "nav_history": nav,
        "aum": aum,
        "sip": sip,
        "folios": fol,
        "transactions": tx,
        "master_metrics": master_metrics,
        "cagr": cagr,
        "cohorts": cohorts,
        "sip_continuity": sip_cont_df,
        "sip_continuity_meta": sip_cont_meta,
        "hhi": hhi_df,
    }


def filter_scheme_metrics(
    master_metrics: pd.DataFrame,
    categories: list[str] | None = None,
    risk_grades: list[str] | None = None,
    fund_houses: list[str] | None = None,
) -> pd.DataFrame:
    """Apply interactive sidebar filters deterministically without mutating source frames."""
    out = master_metrics.copy()
    if categories:
        out = out.loc[out["category"].isin(categories)]
    if risk_grades:
        out = out.loc[out["Risk Grade"].isin(risk_grades)]
    if fund_houses:
        out = out.loc[out["fund_house"].isin(fund_houses)]
    return out.reset_index(drop=True)


def render_streamlit_app() -> None:
    """Render the 4-tab interactive Streamlit UI (requires optional `streamlit` package)."""
    try:
        import streamlit as st
    except ImportError as exc:  # pragma: no cover - runtime guard when streamlit is absent
        raise RuntimeError(
            "Optional dependency 'streamlit' is not installed. Run `pip install streamlit` first."
        ) from exc

    st.set_page_config(page_title="Bluestock Mutual Fund Analytics", layout="wide")
    st.title("Bluestock Mutual Fund Analytics — Interactive Portal (Bonus B2)")

    bundle = load_dashboard_bundle()
    mm = bundle["master_metrics"]

    with st.sidebar:
        st.header("Interactive Filters")
        sel_cats = st.multiselect("Category", sorted(mm["category"].unique()), default=sorted(mm["category"].unique()))
        sel_grades = st.multiselect("Risk Grade", sorted(mm["Risk Grade"].dropna().unique()), default=sorted(mm["Risk Grade"].dropna().unique()))
        sel_houses = st.multiselect("Fund House", sorted(mm["fund_house"].unique()), default=sorted(mm["fund_house"].unique()))
        sel_risk_appetite = st.selectbox("Recommender Appetite", ["Low", "Moderate", "High"])

    filtered = filter_scheme_metrics(mm, sel_cats, sel_grades, sel_houses)
    tabs = st.tabs(["Executive Overview", "Fund Performance", "Investor Analytics", "Risk Analysis & Recommender"])

    with tabs[0]:
        latest_dt = bundle["aum"]["date"].max()
        tot_aum_lcr = bundle["aum"].loc[bundle["aum"]["date"] == latest_dt, "aum_crore"].sum() / 100000.0
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Filtered Schemes", len(filtered))
        c2.metric(f"AMC AUM ({latest_dt})", f"₹{tot_aum_lcr:.2f}L Cr")
        c3.metric("Peak Monthly SIP", f"₹{bundle['sip']['sip_inflow_crore'].max():,.0f} Cr")
        c4.metric("Latest Industry Folios", f"{bundle['folios']['total_folios_crore'].max():.2f} Cr")
        st.bar_chart(bundle["aum"].loc[bundle["aum"]["date"] == latest_dt].set_index("fund_house")["aum_crore"])

    with tabs[1]:
        st.subheader("Filtered Scheme Performance Scorecard")
        st.dataframe(
            filtered[["Rank", "Scheme Code", "Fund Name", "category", "3Y CAGR", "Sharpe Ratio", "CAPM Jensen Alpha (Annualized)", "Maximum Drawdown", "Composite Score"]],
            use_container_width=True,
        )

    with tabs[2]:
        st.subheader("Investor Acquisition Cohorts & SIP Continuity")
        st.dataframe(bundle["cohorts"], use_container_width=True)
        meta = bundle["sip_continuity_meta"]
        st.info(
            f"Eligible >= 6 SIPs: {meta['eligible_investors']:,} | "
            f"Regular: {meta['regular_investors']} ({meta['continuity_rate_pct']:.2f}%) | "
            f"At-Risk: {meta['at_risk_investors']:,}"
        )

    with tabs[3]:
        st.subheader("Historical Tail Risk (VaR / CVaR), Equity HHI & Recommender")
        st.dataframe(
            filtered[["Scheme Code", "Fund Name", "Risk Grade", "VaR 95% (Positive Loss)", "CVaR 95% (Positive Loss)"]],
            use_container_width=True,
        )
        st.markdown(f"**Top 3 Recommended Funds ({sel_risk_appetite} Appetite):**")
        st.dataframe(recommend_funds(sel_risk_appetite, top_n=3), use_container_width=True)
        st.dataframe(bundle["hhi"].head(10), use_container_width=True)


if __name__ == "__main__":
    render_streamlit_app()
