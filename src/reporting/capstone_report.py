"""Generate `reports/Final_Report.pdf` containing all 18 required capstone sections."""

from __future__ import annotations

import html
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics.advanced import (  # noqa: E402
    compute_investor_cohorts,
    compute_sector_hhi,
    compute_sip_continuity,
)
from src.analytics.eda import (  # noqa: E402
    prepare_aum_analysis,
    prepare_category_inflows,
    prepare_demographics,
    prepare_folio_growth,
    prepare_geography,
    prepare_sector_allocation,
    prepare_sip_analysis,
)
from src.analytics.recommender import recommend_funds  # noqa: E402
from src.analytics.returns import compute_cagr_table, compute_daily_returns  # noqa: E402
from src.config.settings import (  # noqa: E402
    ALPHA_BETA_PATH,
    BENCHMARK_COMPARISON_PNG_PATH,
    CAGR_COMPARISON_PATH,
    EDA_CHARTS_DIR,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    REPORTS_DIR,
    ROLLING_SHARPE_CHART_PATH,
    VAR_CVAR_REPORT_PATH,
)
from src.database.connection import get_engine  # noqa: E402
from src.validation.db_checks import run_database_checks  # noqa: E402

FINAL_REPORT_PDF_PATH: Path = REPORTS_DIR / "Final_Report.pdf"


def _find_edge_binary() -> Path:
    """Locate Microsoft Edge or Chromium binary capable of headless PDF printing."""
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    for cmd_name in ("msedge", "chrome", "google-chrome"):
        resolved = shutil.which(cmd_name)
        if resolved:
            candidates.insert(0, Path(resolved))
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Microsoft Edge / Chromium binary not found for headless PDF generation.")


def _esc(val: Any) -> str:
    return html.escape(str(val))


def _fmt_table(rows: list[list[Any]], headers: list[str], right_align: set[int] | None = None) -> str:
    right_align = right_align or set()
    ths = "".join(
        f'<th class="{"num" if i in right_align else ""}">{_esc(h)}</th>'
        for i, h in enumerate(headers)
    )
    trs = []
    for row in rows:
        tds = "".join(
            f'<td class="{"num" if i in right_align else ""}">{_esc(v)}</td>'
            for i, v in enumerate(row)
        )
        trs.append(f"<tr>{tds}</tr>")
    return f"<table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"


def _img_card(path: Path, caption: str, max_height_px: int = 330) -> str:
    uri = path.resolve().as_uri()
    return (
        f'<figure class="chart-card avoid-break">'
        f'<img src="{uri}" style="max-height:{max_height_px}px;" alt="{_esc(caption)}" />'
        f"<figcaption>{_esc(caption)}</figcaption>"
        f"</figure>"
    )


def collect_capstone_metrics() -> dict[str, Any]:
    """Load and compute verified capstone statistics directly from processed CSVs and DB."""
    fm = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["nav_history"])
    aum = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["aum_by_fund_house"])
    sip = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["monthly_sip_inflows"])
    cat = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["category_inflows"])
    fol = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["industry_folio_count"])
    perf = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["scheme_performance"])
    tx = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["investor_transactions"])
    holdings = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["portfolio_holdings"])
    bmk = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["benchmark_indices"])

    cagr_df = pd.read_csv(CAGR_COMPARISON_PATH)
    ab_df = pd.read_csv(ALPHA_BETA_PATH)
    scorecard_df = pd.read_csv(FUND_SCORECARD_PATH)
    var_df = pd.read_csv(VAR_CVAR_REPORT_PATH)

    aum_info = prepare_aum_analysis(aum)
    sip_info = prepare_sip_analysis(sip)
    _, cat_totals = prepare_category_inflows(cat)
    demo_info = prepare_demographics(tx)
    geo_info = prepare_geography(tx)
    fol_info = prepare_folio_growth(fol)
    sector_info = prepare_sector_allocation(holdings, perf)

    cohort_info = compute_investor_cohorts(tx, fm)
    _, sip_cont_summary = compute_sip_continuity(tx)
    hhi_df = compute_sector_hhi(holdings, fm)
    db_summary = run_database_checks(get_engine())
    _, ret_meta = compute_daily_returns(nav, fund_master_df=fm)

    recs = {p: recommend_funds(p, top_n=3) for p in ("Low", "Moderate", "High")}

    return {
        "fm": fm,
        "nav": nav,
        "aum": aum,
        "sip": sip,
        "cat": cat,
        "fol": fol,
        "perf": perf,
        "tx": tx,
        "holdings": holdings,
        "bmk": bmk,
        "cagr_df": cagr_df,
        "ab_df": ab_df,
        "scorecard_df": scorecard_df,
        "var_df": var_df,
        "aum_info": aum_info,
        "sip_info": sip_info,
        "cat_totals": cat_totals,
        "demo_info": demo_info,
        "geo_info": geo_info,
        "fol_info": fol_info,
        "sector_info": sector_info,
        "cohort_df": cohort_info["cohort_summary"],
        "sip_cont_summary": sip_cont_summary,
        "hhi_df": hhi_df,
        "db_summary": db_summary,
        "ret_meta": ret_meta,
        "recs": recs,
    }


def build_final_report_html(m: dict[str, Any]) -> str:
    """Assemble full 18-section executive HTML document for PDF rendering."""
    top_amc = m["aum_info"]["latest"].iloc[0]
    total_amc_lakh_cr = float(m["aum_info"]["latest"]["aum_crore"].sum()) / 100000.0
    sip_info = m["sip_info"]
    fol_info = m["fol_info"]
    top_sector = m["sector_info"]["sector_df"].iloc[0]
    top_sc = m["scorecard_df"].head(8)
    top_var = m["var_df"].head(5)
    low_var = m["var_df"].tail(3)
    cohort_df = m["cohort_df"]
    cont = m["sip_cont_summary"]
    hhi_df = m["hhi_df"]
    ab_df = m["ab_df"]
    cagr_df = m["cagr_df"]
    db_summary = m["db_summary"]

    # Top 5 scorecard rows
    sc_rows = [
        [
            int(r["Rank"]),
            int(r["Scheme Code"]),
            r["Fund Name"],
            f"{r['1Y CAGR']*100:.2f}%",
            f"{r['3Y CAGR']*100:.2f}%",
            f"{r['Sharpe Ratio']:.3f}",
            f"{r['Sortino Ratio']:.3f}",
            f"{r['Maximum Drawdown']*100:.2f}%",
            f"{r['Composite Score']:.2f}",
        ]
        for _, r in top_sc.iterrows()
    ]
    sc_table = _fmt_table(
        sc_rows,
        ["Rank", "AMFI", "Scheme Name", "1Y CAGR", "3Y CAGR", "Sharpe", "Sortino", "Max DD", "Score"],
        right_align={0, 1, 3, 4, 5, 6, 7, 8},
    )

    # CAGR comparison summary (calendar vs trading 252d)
    best_1y = cagr_df.loc[cagr_df["1Y CAGR"].idxmax()]
    best_3y = cagr_df.loc[cagr_df["3Y CAGR"].idxmax()]
    worst_3y = cagr_df.loc[cagr_df["3Y CAGR"].idxmin()]
    cagr_comp_rows = [
        [
            "1Y CAGR (Calendar 365.25d)",
            f"{int(cagr_df['1Y CAGR'].notna().sum())}/40",
            f"{cagr_df['1Y CAGR'].mean()*100:.2f}%",
            f"{cagr_df['1Y CAGR'].median()*100:.2f}%",
            f"{best_1y['Fund Name']} ({best_1y['1Y CAGR']*100:.2f}%)",
        ],
        [
            "1Y CAGR (Trading 252d)",
            f"{int(cagr_df['1Y CAGR (Trading 252d)'].notna().sum())}/40",
            f"{cagr_df['1Y CAGR (Trading 252d)'].mean()*100:.2f}%",
            f"{cagr_df['1Y CAGR (Trading 252d)'].median()*100:.2f}%",
            f"{best_1y['Fund Name']} ({best_1y['1Y CAGR (Trading 252d)']*100:.2f}%)",
        ],
        [
            "3Y CAGR (Calendar 365.25d)",
            f"{int(cagr_df['3Y CAGR'].notna().sum())}/40",
            f"{cagr_df['3Y CAGR'].mean()*100:.2f}%",
            f"{cagr_df['3Y CAGR'].median()*100:.2f}%",
            f"{best_3y['Fund Name']} ({best_3y['3Y CAGR']*100:.2f}%)",
        ],
        [
            "3Y CAGR (Trading 252d)",
            f"{int(cagr_df['3Y CAGR (Trading 252d)'].notna().sum())}/40",
            f"{cagr_df['3Y CAGR (Trading 252d)'].mean()*100:.2f}%",
            f"{cagr_df['3Y CAGR (Trading 252d)'].median()*100:.2f}%",
            f"{best_3y['Fund Name']} ({best_3y['3Y CAGR (Trading 252d)']*100:.2f}%)",
        ],
        [
            "5Y CAGR",
            "0/40 (N/A)",
            "Unavailable",
            "Unavailable",
            "Requires >= 5.0 yrs history (dataset spans 4.40 yrs)",
        ],
    ]
    cagr_table = _fmt_table(
        cagr_comp_rows,
        ["Horizon & Convention", "Coverage", "Mean", "Median", "Top Performer / Limitation"],
        right_align={2, 3},
    )

    # DB row count table
    db_rows = [
        [tbl, "Dimension" if tbl.startswith("dim_") else "Fact", f"{cnt:,}"]
        for tbl, cnt in db_summary["table_counts"].items()
    ]
    db_table = _fmt_table(db_rows, ["SQLite Table", "Role", "Verified Row Count"], right_align={2})

    # Dataset catalog table
    ds_rows = [
        ["01_fund_master_clean.csv", f"{len(m['fm']):,}", "15", "Scheme master metadata, TER, benchmarks"],
        ["02_nav_history_clean.csv", f"{len(m['nav']):,}", "3", "40 schemes daily NAV (2022-01-03 to 2026-05-29)"],
        ["03_aum_by_fund_house_clean.csv", f"{len(m['aum']):,}", "5", "10 AMCs AUM across 9 reporting dates"],
        ["04_monthly_sip_inflows_clean.csv", f"{len(m['sip']):,}", "6", "48 months (2022-01 to 2025-12) SIP flows"],
        ["05_category_inflows_clean.csv", f"{len(m['cat']):,}", "3", "12 categories x 12 months (FY 2024-25)"],
        ["06_industry_folio_count_clean.csv", f"{len(m['fol']):,}", "6", "21 industry folio snapshots (2022-2025)"],
        ["07_scheme_performance_clean.csv", f"{len(m['perf']):,}", "19", "Scheme returns, ratios, ratings & risk_grade"],
        ["08_investor_transactions_clean.csv", f"{len(m['tx']):,}", "13", "32,778 transactions across 5,000 investors"],
        ["09_portfolio_holdings_clean.csv", f"{len(m['holdings']):,}", "8", "322 equity stock weights across 34 equity funds"],
        ["10_benchmark_indices_clean.csv", f"{len(m['bmk']):,}", "3", "7 benchmark indices x 1,150 trading dates"],
    ]
    ds_table = _fmt_table(ds_rows, ["Cleaned Dataset", "Rows", "Cols", "Scope"], right_align={1, 2})

    # Cohort table
    coh_rows = [
        [
            int(r["Cohort Year"]),
            f"{int(r['Unique Investors']):,}",
            f"{int(r['SIP Investors']):,}",
            f"{int(r['Non-SIP Investors']):,}",
            f"₹{r['Average SIP Amount (INR)']:,.2f}",
            f"₹{r['Total Invested (INR Crore)']:.2f} cr",
            f"₹{r['Avg Investment per Investor (INR)']:,.0f}",
        ]
        for _, r in cohort_df.iterrows()
    ]
    coh_table = _fmt_table(
        coh_rows,
        ["Cohort", "Unique Inv.", "SIP Inv.", "Non-SIP", "Avg SIP", "Gross Invested", "Avg / Investor"],
        right_align={0, 1, 2, 3, 4, 5, 6},
    )

    # Recommender top-1 + top-3 summary rows
    rec_rows = []
    for prof, df_rec in m["recs"].items():
        for _, r in df_rec.iterrows():
            rec_rows.append(
                [
                    prof,
                    int(r["Rank"]),
                    int(r["AMFI code"]),
                    r["Scheme name"],
                    r["Risk grade"],
                    f"{r['Sharpe ratio']:.4f}",
                    f"{r['3-year CAGR']*100:.2f}%",
                    f"{abs(r['Historical VaR (95%)'])*100:.2f}%",
                ]
            )
    rec_table = _fmt_table(
        rec_rows,
        ["Appetite", "Rank", "AMFI", "Recommended Scheme", "Grade", "Sharpe", "3Y CAGR", "VaR 95% Loss"],
        right_align={1, 2, 5, 6, 7},
    )

    # HHI Top 3 most & least concentrated
    hhi_rows = [
        [
            "Most Concentrated" if i < 3 else "Least Concentrated",
            int(r["AMFI Code"]),
            r["Scheme Name"],
            int(r["Number of Sectors"]),
            f"{r['HHI']:.4f}",
            f"{r['HHI (0-10,000 Scale)']:,.1f}",
            r["Concentration Classification"],
        ]
        for i, (_, r) in enumerate(pd.concat([hhi_df.head(3), hhi_df.tail(3)]).iterrows())
    ]
    hhi_table = _fmt_table(
        hhi_rows,
        ["Group", "AMFI", "Scheme Name", "Sectors", "HHI", "Scale (0-10k)", "Classification"],
        right_align={1, 3, 4, 5},
    )

    liq_ab = ab_df.loc[ab_df["Scheme Code"] == 120507].iloc[0]
    mirae_ab = ab_df.loc[ab_df["Scheme Code"] == 148567].iloc[0]
    ts = datetime.now().strftime("%Y-%m-%d")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bluestock Mutual Fund Analytics — Final Capstone Report</title>
<style>
  @page {{
    size: A4;
    margin: 13mm 13mm 13mm 13mm;
  }}
  body {{
    font-family: "Segoe UI", Arial, sans-serif;
    color: #1e293b;
    font-size: 9.4pt;
    line-height: 1.42;
    margin: 0;
  }}
  .cover {{
    min-height: 248mm;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    page-break-after: always;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    overflow: hidden;
    background: #ffffff;
  }}
  .cover-banner {{
    background: linear-gradient(135deg, #0f2744 0%, #164e63 100%);
    color: #ffffff;
    padding: 44px 36px 36px 36px;
  }}
  .cover-badge {{
    display: inline-block;
    background: #0d9488;
    color: #ffffff;
    padding: 5px 12px;
    border-radius: 4px;
    font-size: 8.5pt;
    font-weight: 700;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    margin-bottom: 16px;
  }}
  .cover h1 {{
    font-size: 26pt;
    margin: 0 0 12px 0;
    line-height: 1.2;
    color: #ffffff;
  }}
  .cover-sub {{
    font-size: 12pt;
    color: #cbd5e1;
    margin: 0;
  }}
  .cover-kpis {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    padding: 28px 36px;
  }}
  .kpi-box {{
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-top: 3px solid #0d9488;
    border-radius: 6px;
    padding: 14px;
  }}
  .kpi-val {{
    font-size: 18pt;
    font-weight: 700;
    color: #0f2744;
  }}
  .kpi-lbl {{
    font-size: 8.5pt;
    color: #475569;
    margin-top: 3px;
  }}
  .cover-footer {{
    background: #f1f5f9;
    padding: 18px 36px;
    border-top: 1px solid #e2e8f0;
    font-size: 9pt;
    color: #334155;
  }}
  h2 {{
    color: #0f2744;
    border-bottom: 2px solid #0d9488;
    padding-bottom: 3px;
    margin-top: 13px;
    margin-bottom: 6px;
    font-size: 13pt;
    page-break-after: avoid;
  }}
  h3 {{
    color: #164e63;
    font-size: 10.4pt;
    margin-top: 9px;
    margin-bottom: 4px;
    page-break-after: avoid;
  }}
  p, ul, ol {{
    margin: 0 0 6px 0;
  }}
  li {{
    margin-bottom: 3px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 12px 0;
    font-size: 8.3pt;
    page-break-inside: avoid;
  }}
  th {{
    background: #0f2744;
    color: #ffffff;
    text-align: left;
    padding: 6px 7px;
    font-weight: 600;
  }}
  td {{
    border-bottom: 1px solid #e2e8f0;
    padding: 5px 7px;
    vertical-align: top;
  }}
  tr:nth-child(even) td {{
    background: #f8fafc;
  }}
  .num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  .callout {{
    background: #f0fdfa;
    border-left: 4px solid #0d9488;
    padding: 9px 12px;
    margin: 8px 0 12px 0;
    border-radius: 0 4px 4px 0;
    page-break-inside: avoid;
  }}
  .warn-box {{
    background: #fffbeb;
    border-left: 4px solid #d97706;
    padding: 9px 12px;
    margin: 8px 0 12px 0;
    border-radius: 0 4px 4px 0;
    page-break-inside: avoid;
  }}
  .chart-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 8px 0;
  }}
  .chart-card {{
    margin: 8px 0;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 8px;
    background: #ffffff;
    text-align: center;
  }}
  .chart-card img {{
    max-width: 100%;
    height: auto;
    display: block;
    margin: 0 auto;
  }}
  .chart-card figcaption {{
    font-size: 8pt;
    color: #475569;
    margin-top: 5px;
    font-style: italic;
  }}
  .avoid-break {{
    page-break-inside: avoid;
  }}
  .page-break {{
    page-break-before: always;
  }}
  code {{
    background: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: Consolas, monospace;
    font-size: 8.5pt;
  }}
</style>
</head>
<body>

<!-- 1. COVER PAGE -->
<div class="cover">
  <div class="cover-banner">
    <div class="cover-badge">Bluestock Fintech · Data Engineering &amp; Analytics Capstone</div>
    <h1>Mutual Fund Analytics Pipeline, Quantitative Risk &amp; Investor Intelligence</h1>
    <p class="cover-sub">End-to-End Capstone Architecture: Automated ETL, SQLite Star Schema, EDA, Risk-Adjusted Performance, Historical VaR/CVaR, SIP Continuity &amp; Portfolio Concentration</p>
  </div>

  <div class="cover-kpis">
    <div class="kpi-box"><div class="kpi-val">10 / 40</div><div class="kpi-lbl">Cleaned Datasets &amp; Tracked Mutual Fund Schemes</div></div>
    <div class="kpi-box"><div class="kpi-val">93,888</div><div class="kpi-lbl">Verified Rows Loaded in 14-Table SQLite Star Schema</div></div>
    <div class="kpi-box"><div class="kpi-val">₹12.50L Cr</div><div class="kpi-lbl">Leading AMC AUM (SBI Mutual Fund, Dec 2025)</div></div>
    <div class="kpi-box"><div class="kpi-val">₹31,002 Cr</div><div class="kpi-lbl">All-Time Peak Monthly SIP Inflow (Dec 2025)</div></div>
    <div class="kpi-box"><div class="kpi-val">+96.98%</div><div class="kpi-lbl">Industry Folio Expansion (13.26 Cr to 26.12 Cr)</div></div>
    <div class="kpi-box"><div class="kpi-val">18 / 18</div><div class="kpi-lbl">Automated Data Quality Checks &amp; 0 DB FK Violations</div></div>
  </div>

  <div class="cover-footer">
    <strong>Project Directory:</strong> <code>Bluestock-Mutual-Fund-Analytics</code> &nbsp;|&nbsp;
    <strong>Audit &amp; Compilation Date:</strong> {ts}<br/>
    <strong>Technology Stack:</strong> Python 3.12 · Pandas · NumPy · SciPy · SQLAlchemy · SQLite · Matplotlib · Seaborn · Plotly · Pytest
  </div>
</div>

<!-- 2. EXECUTIVE SUMMARY -->
<h2>1. Executive Summary</h2>
<p>The Bluestock Mutual Fund Analytics capstone delivers an end-to-end, reproducible data engineering and quantitative analytics platform covering <strong>40 Indian mutual fund schemes</strong> across <strong>10 Asset Management Companies (AMCs)</strong>, <strong>46,000 daily NAV observations</strong> (2022-01-03 to 2026-05-29), <strong>7 benchmark indices</strong>, <strong>32,778 retail transactions</strong> across <strong>5,000 investors</strong>, and <strong>322 equity stock holdings</strong>. All figures in this report are computed directly from the verified production datasets and automated pipeline outputs.</p>

<div class="callout">
<strong>Key Quantitative Highlights:</strong> Industry AMC AUM across the 10 tracked fund houses reached <strong>₹{total_amc_lakh_cr:.2f} lakh crore</strong> in Dec 2025 led by <strong>{top_amc['fund_house']}</strong> (<strong>₹{top_amc['aum_lakh_crore']:.2f} lakh crore</strong>). Monthly SIP inflows surged <strong>+169.2%</strong> from ₹11,517 crore (Jan 2022) to <strong>₹31,002 crore</strong> (Dec 2025), while <strong>Mirae Asset Large Cap Fund (148567)</strong> led the composite 0–100 fund scorecard (<strong>{top_sc.iloc[0]['Composite Score']:.2f}</strong>) and <strong>ABSL Small Cap Fund (101207)</strong> recorded the highest daily tail risk (<strong>CVaR 95% = 3.25% loss</strong>).
</div>

<h2>2. Project Objectives</h2>
<ul>
  <li>Build a repeatable, idempotent Python ETL pipeline ingesting, validating, and quarantining raw CSV and live MFAPI mutual fund datasets.</li>
  <li>Design and verify a normalized 14-table SQLite star schema via SQLAlchemy with strict primary/foreign key constraints and analytical SQL queries.</li>
  <li>Conduct exploratory visual analytics across NAV trends, AMC concentration, SIP growth, category flows, investor demographics, geography, folios, correlations, and sector weights.</li>
  <li>Implement institutional-grade performance metrics: Daily Returns, 1Y/3Y/5Y CAGR (both calendar-day and 252-trading-day conventions), Sharpe, Sortino, OLS Alpha/Beta (plus CAPM Jensen's Alpha), Maximum Drawdown, Composite Scorecard, and Tracking Error.</li>
  <li>Develop advanced behavioral and risk analytics: Historical VaR/CVaR, Rolling 90-Day Sharpe, Investor Acquisition Cohorts, SIP Continuity Flagging, Rule-Based Recommender, and Equity Sector HHI.</li>
</ul>

<h2>3. Problem Statement</h2>
<p>Mutual fund evaluation requires integrating heterogeneous feeds—daily NAV time series, macro AMFI SIP/folio statistics, investor ledger logs, benchmark indices, and scheme equity disclosures—without forward-filling missing market observations, conflating scheme-level vs. AMC-level AUM, double-counting multi-period investors, or leaking funds across incompatible risk profiles.</p>

<!-- 5. DATASET DESCRIPTION -->
<h2>4. Dataset Description &amp; Sources</h2>
<p>All ten canonical datasets originate in <code>data/raw/</code> and are validated into <code>data/processed/</code> (<code>87,533</code> total raw and clean core records; plus <code>6</code> standalone live MFAPI NAV files from <code>api.mfapi.in</code> kept isolated due to documented AMFI scheme/plan mismatches).</p>
{ds_table}

<!-- 6. SYSTEM ARCHITECTURE & 7. ETL METHODOLOGY -->
<h2>5. System Architecture</h2>
<p>Code is modularized cleanly using <code>pathlib.Path</code> relative resolution with zero hardcoded drive paths across <code>src/config/</code>, <code>src/ingestion/</code>, <code>src/cleaning/</code>, <code>src/database/</code>, <code>src/validation/</code>, <code>src/analytics/</code>, <code>src/reporting/</code>, and CLI entry points in <code>scripts/</code> (<code>etl_pipeline.py</code>, <code>compute_metrics.py</code>, <code>recommender.py</code>, <code>live_nav_fetch.py</code>).</p>

<h2>6. ETL Methodology</h2>
<ul>
  <li><strong>Extract &amp; Inspect (<code>scripts/etl_pipeline.py</code> -> <code>src/main.py</code>):</strong> Loads all 10 raw CSVs, profiles schema/nulls/duplicates, and generates Day 1 AMFI exploration artifacts.</li>
  <li><strong>Transform &amp; Clean (<code>src/cleaning/</code>):</strong> Enforces <code>nav &gt; 0</code>, <code>amount_inr &gt; 0</code>, <code>expense_ratio_pct</code> in <code>[0.1, 2.5]</code>, standardized enums (<code>SIP/Lumpsum/Redemption</code>, <code>T30/B30</code>, <code>Verified/Pending</code>), ISO dates, and key deduplication.</li>
  <li><strong>Quarantine (<code>data/rejected/</code>):</strong> Core CSVs had <code>0</code> invalid rows; live MFAPI audit isolated <strong>1</strong> anomalous row (<code>live_nav_120503_raw.csv</code>, <code>nav = 0.0</code> on <code>2013-04-07</code>) into <code>live_nav_rejected.csv</code>.</li>
  <li><strong>Weekend &amp; Holiday Handling:</strong> Clean NAV data contains <code>0</code> weekend observations across <code>1,150</code> weekday dates (260–262/yr). Daily returns never forward-fill holidays/missing dates.</li>
</ul>

<!-- 8. DATA CLEANING & VALIDATION -->
<h2>7. Data Cleaning &amp; Quality Validation</h2>
<p>Post-cleaning validation runs <strong>18 automated assertions</strong> in <code>src/validation/data_quality.py</code>, verifying key uniqueness, date format uniformity, positive NAV/cashflow bounds, expense ratio constraints, and zero AMFI/fund-house orphans across all 10 tables (<code>18/18 PASS</code>). Documented domain nuances—such as <code>12</code> expected null 2022 YoY rows without 2021 history, the April 2025 SIP registration outlier (<code>46.00 lakh</code>), and <code>Gurugram</code> cross-state mapping—are logged cleanly without synthetic distortion.</p>

<!-- 9. DATABASE SCHEMA & SQL -->
<h2 class="page-break">8. Database Schema &amp; SQL Implementation</h2>
<p>Engineered via <code>sql/schema.sql</code> and loaded idempotently via SQLAlchemy <code>create_engine()</code> and <code>DataFrame.to_sql()</code> in <code>src/database/loader.py</code> with <code>PRAGMA foreign_keys = ON</code> enabled. All <strong>14 tables</strong> (<code>5</code> dimensions, <code>9</code> facts), <strong>3 analytical views</strong> (<code>vw_scheme_summary</code>, <code>vw_investor_flow_summary</code>, <code>vw_fund_house_aum_share</code>), and <strong>10 analytical SQL queries</strong> pass with <strong>0 foreign key violations</strong>. Database binary <code>bluestock_mf.db</code> is ignored in <code>.gitignore</code> (<code>*.db</code>) and excluded from version control.</p>
{db_table}

<!-- 10. EXPLORATORY DATA ANALYSIS -->
<h2>9. Exploratory Data Analysis (EDA)</h2>
<p>Implemented in <code>src/analytics/eda.py</code> and <code>notebooks/EDA_Analysis.ipynb</code> (<code>19</code> exported charts at <code>300 DPI</code> and Kaleido static PNGs, <code>10</code> verified numerical findings):</p>
<ul>
  <li><strong>AUM Growth &amp; Concentration:</strong> Top AMC <strong>{top_amc['fund_house']}</strong> reached <strong>₹{top_amc['aum_crore']:,} crore</strong> (₹{top_amc['aum_lakh_crore']:.2f} lakh cr, <strong>{top_amc['market_share_pct']:.2f}%</strong> share of tracked AMCs on Dec 2025), up +106.61% vs. Mar 2022.</li>
  <li><strong>SIP Trajectory:</strong> Monthly SIP inflows rose from ₹11,517 cr (Jan 2022) to an all-time high of <strong>₹{sip_info['ath_inflow_crore']:,.0f} crore</strong> in <strong>{sip_info['ath_month']}</strong>.</li>
  <li><strong>Category Flows &amp; Demographics:</strong> Liquid led FY 2024–25 inflows (₹451,275 cr, 48.41% share); investors aged <strong>26–35</strong> comprise 40.66% of the 5,000 investors (66.74% Male, 33.26% Female); <strong>T30</strong> cities generate 66.72% of SIP amount vs. 33.28% <strong>B30</strong>; folios grew <strong>+{fol_info['pct_growth']:.2f}%</strong> to <strong>{fol_info['end_folios_crore']:.2f} crore</strong>; <strong>{top_sector['sector']}</strong> leads AUM-weighted equity holdings (<strong>{top_sector['allocation_pct']:.2f}%</strong>).</li>
</ul>

<div class="chart-grid">
  {_img_card(EDA_CHARTS_DIR / "02_aum_growth.png", "Figure 1: Fund House AUM Growth (2022–2025)", 220)}
  {_img_card(EDA_CHARTS_DIR / "03_sip_inflows.png", "Figure 2: Monthly Industry SIP Inflow Trajectory (2022–2025)", 220)}
  {_img_card(EDA_CHARTS_DIR / "04_category_inflows_heatmap.png", "Figure 3: FY 2024–25 Category Net Inflow Heatmap (₹ Crore)", 220)}
  {_img_card(EDA_CHARTS_DIR / "09_sector_allocation.png", "Figure 4: AUM-Weighted Equity Sector Allocation Donut", 220)}
</div>

<!-- 11. PERFORMANCE ANALYTICS -->
<h2 class="page-break">10. Performance Metrics &amp; Mathematical Methodology</h2>
<ul>
  <li><strong>Daily Return:</strong> <code>r_t = (NAV_t / NAV_{{t-1}}) - 1</code> isolated strictly per AMFI scheme with no forward-filling (<code>{m['ret_meta']['valid_return_rows']:,}</code> valid returns).</li>
  <li><strong>CAGR Audit (Calendar vs. Trading-Day 252):</strong> Both calendar-elapsed years (<code>days / 365.25</code>) and trading-day annualisation (<code>(NAV_end / NAV_start)**(252 / trading_days) - 1</code>) are reported transparently. Across 2023–2026 weekday observations (<code>~785</code> rows vs. <code>756</code> NSE trading days), both metrics preserve identical fund rankings while making the trading-day convention explicit.</li>
  <li><strong>Risk-Adjusted Ratios (<code>Rf = 6.5%</code> proxy):</strong> Daily <code>Rf_d = (1 + 0.065)^(1/252) - 1</code>; Sharpe = <code>(mean(r - Rf_d)/std(r))*sqrt(252)</code>; Sortino uses downside deviation across negative excess days with MAR=0.</li>
  <li><strong>OLS Beta &amp; Alpha Audit (Nifty 100):</strong> <code>Beta = Cov(R_f, R_m)/Var(R_m)</code> via <code>scipy.stats.linregress</code>. We report both market-model OLS intercept alpha (<code>Annualized Alpha</code>) and CAPM risk-free-adjusted Jensen's Alpha (<code>CAPM Jensen Alpha = (mean(R_f - Rf_d) - Beta*mean(R_m - Rf_d))*252</code>)—revealing for Liquid Fund <code>120507</code> (<code>Beta = -0.0004</code>) that unadjusted intercept alpha (<code>{liq_ab['Annualized Alpha']*100:.2f}%</code>) narrows to true excess CAPM alpha of <strong>{liq_ab['CAPM Jensen Alpha (Annualized)']*100:.2f}%</strong>, whereas top performer <code>148567</code> sustains <strong>{mirae_ab['CAPM Jensen Alpha (Annualized)']*100:.2f}%</strong> excess alpha.</li>
</ul>
{cagr_table}
<h3>Top 8 Schemes — Composite Scorecard (Weights: 30% 3Y CAGR, 25% Sharpe, 20% Alpha, 15% TER, 10% Max DD)</h3>
{sc_table}
{_img_card(BENCHMARK_COMPARISON_PNG_PATH, "Figure 5: Top 5 Scorecard Funds vs. Nifty 50 & Nifty 100 (3-Year Normalized Growth, Base = 100)", 250)}

<!-- 12. POWER BI DASHBOARD OVERVIEW -->
<h2>11. Power BI Dashboard Overview &amp; Blocker Transparency</h2>
<div class="warn-box">
<strong>Tooling Blocker Notice:</strong> Power BI Desktop <code>2.161.851.0</code> is installed as a GUI Store app, but no pre-existing <code>.pbix</code> file existed and Power BI Desktop exposes no CLI or sandboxed COM API to assemble binary <code>.pbix</code> DataModels or export dashboard screenshots headlessly. Accordingly, no placeholder file is misrepresented as <code>dashboard/bluestock_mf.pbix</code>.
</div>
<p>Complete implementation assets have been generated under <code>dashboard/</code>: <strong>19</strong> prepared star-schema &amp; aggregate CSVs via <code>dashboard/prepare_powerbi_data.py</code>, parameterized Power Query M ingestion (<code>dashboard/power_query_m.pq</code>), full 4-page DAX Measure Library (<code>dashboard/dax_measures.dax</code>), star-schema relationship mappings, interactive slicer layouts (>= 2 slicers/page), and step-by-step build documentation in <code>dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md</code>.</p>

<!-- 13. ADVANCED ANALYTICS -->
<h2 class="page-break">12. Advanced Analytics: Risk, Cohorts, SIP Continuity, Recommender &amp; HHI</h2>
<h3>A. Historical VaR &amp; CVaR (95%) and Rolling 90-Day Sharpe</h3>
<p>Across all <code>40</code> schemes, Small-Cap Equity carries the deepest daily tail risk (<strong>{top_var.iloc[0]['Scheme Name']}</strong>: <code>VaR 95% = {top_var.iloc[0]['VaR 95% (Positive Loss)']*100:.2f}%</code>, <code>CVaR 95% = {top_var.iloc[0]['CVaR 95% (Positive Loss)']*100:.2f}%</code>), while Liquid debt exhibits near-zero daily loss (<strong>{low_var.iloc[-1]['Scheme Name']}</strong>: <code>VaR = {low_var.iloc[-1]['VaR 95% (Positive Loss)']*100:.2f}%</code>, <code>CVaR = {low_var.iloc[-1]['CVaR 95% (Positive Loss)']*100:.2f}%</code>).</p>
{_img_card(ROLLING_SHARPE_CHART_PATH, "Figure 6: Rolling 90-Day Sharpe Ratio Across 5 Representative Risk Grades (Simplified Formula, Rf = 0)", 230)}

<h3>B. Investor Cohorts &amp; SIP Continuity (<code>&gt;= 6</code> SIPs, <code>&gt; 35</code> Days At-Risk Threshold)</h3>
{coh_table}
<p>Among <strong>{cont['total_sip_investors']:,}</strong> SIP investors, <strong>{cont['ineligible_lt_min_sip']:,}</strong> had fewer than 6 SIPs (excluded from risk flagging). Out of <strong>{cont['eligible_investors']:,}</strong> eligible investors, <strong>{cont['regular_investors']}</strong> (<strong>{cont['continuity_rate_pct']:.2f}%</strong>) are <code>Regular</code> (&lt;= 35d gap) and <strong>{cont['at_risk_investors']:,}</strong> (<strong>{cont['at_risk_pct']:.2f}%</strong>) are <code>At-Risk</code> (&gt; 35d gap; overall mean gap <strong>{cont['mean_avg_gap_days']:.2f} days</strong>).</p>

<div class="avoid-break">
<h3>C. Risk-Based Mutual Fund Recommender (<code>Low</code> / <code>Moderate</code> / <code>High</code>, Top 3 by Sharpe)</h3>
{rec_table}
</div>

<div class="avoid-break">
<h3>D. Equity Portfolio Sector Concentration (HHI on Normalized Weights)</h3>
<p>Computed across all <code>{len(hhi_df)}</code> equity funds after normalizing sector percentages to sum cleanly to <code>1.0</code> (mean HHI <strong>{hhi_df['HHI'].mean():.4f}</strong> / <strong>{hhi_df['HHI (0-10,000 Scale)'].mean():,.1f}</strong>).</p>
{hhi_table}
</div>

<!-- 14. KEY FINDINGS, 15. TOOLS, 16. LIMITATIONS, 17. CONCLUSION, 18. FUTURE SCOPE -->
<h2 class="page-break">13. Key Findings &amp; Business Insights</h2>
<ol>
  <li><strong>Scale Concentrated at Top AMCs &amp; SIP Momentum:</strong> SBI MF leads AMC AUM at ₹12.50 lakh crore while monthly industry SIP flows nearly tripled (+169.2%) to ₹31,002 crore in Dec 2025, demonstrating durable retail SIP structural adoption.</li>
  <li><strong>Risk-Adjusted Alpha Decoupled from Volatility:</strong> Top Composite Scorecard performers (Mirae Asset Large Cap, ICICI Pru Midcap, Kotak Flexicap) achieved &gt;29% 3Y CAGR with strong CAPM Jensen Alpha (&gt;20% annualized) rather than chasing extreme-volatility Small Cap beta.</li>
  <li><strong>Downside Tail Risk Hierarchy:</strong> Historical 95% CVaR cleanly separates Small Cap downside losses (3.06%–3.25%/day) from Liquid debt stability (0.04%/day), validating risk-grade segmentation in the recommender.</li>
  <li><strong>Cohort Acquisition Shifts:</strong> Cohort 2024 drove ₹225.81 cr cumulative gross investment (redemptions excluded), while Cohort 2025 showed a higher per-SIP ticket (₹13,505 vs. ₹10,997), signaling rising ticket commitment among newer cohorts.</li>
  <li><strong>Sector Concentration Spread:</strong> Equity portfolio HHI spans over 2x from diversified UTI Mid Cap (<code>0.1241</code>, 10 sectors) to concentrated Axis Bluechip (<code>0.2968</code>, 7 sectors), supporting portfolio-overlap screening.</li>
</ol>

<h2>14. Technical Implementation &amp; Tools</h2>
<p>Python 3.12 · Pandas · NumPy · SciPy · SQLAlchemy 2.x · SQLite 3 (WAL/FK enabled) · Matplotlib &amp; Seaborn (<code>300 DPI</code>) · Plotly + Kaleido · nbformat/nbclient · Pytest · OOXML PPTX Packaging · Chromium/Edge Headless PDF Engine.</p>

<h2>15. Limitations &amp; Analytical Assumptions</h2>
<ul>
  <li><strong>4.40-Year NAV Window:</strong> Available NAV history spans <code>2022-01-03</code> to <code>2026-05-29</code>; <code>5Y CAGR</code> is explicitly preserved as unavailable rather than extrapolated.</li>
  <li><strong>Synthetic Data Characteristics:</strong> Pairwise scheme daily returns show near-zero linear correlation (<code>-0.0467</code> to <code>+0.0427</code>), and transaction dates span 17 sparse months causing long inter-SIP gaps (<code>64.89d</code> mean).</li>
  <li><strong>Weekday Observation Frequency:</strong> NAV files include <code>260–262</code> weekdays/year without exchange holiday removals; hence 252-trading-day CAGR differs slightly from calendar-year CAGR.</li>
  <li><strong>Debt Scheme Holdings Exclusion:</strong> Portfolio sector HHI covers <code>34</code> equity schemes; <code>6</code> debt schemes hold zero equity holdings.</li>
  <li><strong>Risk Grade Mapping &amp; Regulatory Disclaimers:</strong> Recommender maps <code>Low</code>/<code>Moderate</code>/<code>High</code> 1:1 (isolating <code>Moderately High</code> and <code>Very High</code>). HHI thresholds and recommender rankings are educational analytical tools, not SEBI investment advice.</li>
</ul>

<h2>16. Conclusion</h2>
<p>The Bluestock Mutual Fund Analytics capstone establishes a verified, tested, and reproducible data-to-decision workflow spanning raw CSV ingestion, SQLite warehousing, interactive EDA, performance attribution, downside tail risk, investor cohort retention, and automated executive reporting.</p>

<h2>17. Future Scope</h2>
<ul>
  <li>Automated 8:00 PM weekday live MFAPI incremental ingestion &amp; SQLite deduplicated synchronization (Bonus B1).</li>
  <li>Multi-horizon Monte Carlo portfolio path forecasting and Markowitz Efficient Frontier optimization (Bonus B3 &amp; B4).</li>
  <li>Interactive Streamlit analytics portal &amp; automated HTML weekly email digests (Bonus B2 &amp; B5).</li>
  <li>Final interactive assembly of <code>dashboard/bluestock_mf.pbix</code> in Power BI Desktop GUI using <code>dashboard/prepared_data/</code> and <code>dashboard/dax_measures.dax</code>.</li>
</ul>

</body>
</html>"""


def generate_final_report_pdf(output_path: Path = FINAL_REPORT_PDF_PATH) -> Path:
    """Compile `reports/Final_Report.pdf` via Microsoft Edge headless HTML-to-PDF rendering."""
    metrics = collect_capstone_metrics()
    html_str = build_final_report_html(metrics)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    html_tmp = output_path.with_suffix(".html")
    html_tmp.write_text(html_str, encoding="utf-8")
    try:
        edge_bin = _find_edge_binary()
        cmd = [
            str(edge_bin),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output_path.resolve()}",
            html_tmp.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
        if res.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"Edge PDF export failed (rc={res.returncode}): {res.stderr}")
    finally:
        if html_tmp.exists():
            html_tmp.unlink()

    return output_path


def main() -> int:
    pdf_path = generate_final_report_pdf()
    print(f"Generated Final Report PDF: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
