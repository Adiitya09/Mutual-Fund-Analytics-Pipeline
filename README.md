# Bluestock Mutual Fund Analytics

End-to-end Mutual Fund Data Engineering, SQLite Warehousing, Quantitative Performance Attribution, Exploratory Visual Analytics, Behavioral Risk Intelligence, and Executive Reporting Capstone.

---

## 1. Project Overview

**Bluestock Mutual Fund Analytics** builds a reproducible, automated analytics pipeline across **40 Indian mutual fund schemes**, **10 leading Asset Management Companies (AMCs)**, **46,000 weekday NAV observations** (`2022-01-03` to `2026-05-29`), **7 benchmark indices**, **32,778 retail investor transactions** (`5,000` unique investors), and **322 equity stock portfolio disclosures**. Every KPI, chart, table, and report in the repository is derived deterministically from validated CSVs inside `data/processed/`.

---

## 2. Key Features

- **Automated ETL Pipeline (`scripts/etl_pipeline.py`, `src/main.py`):** Ingests, standardizes, deduplicates, validates (`18/18` assertions), quarantines bad records into `data/rejected/`, and logs execution into `etl_pipeline.log`.
- **Normalized SQLite Star Schema (`sql/schema.sql`, `sql/queries.sql`):** `14` relational tables (`5` dimensions, `9` facts, `93,888` rows), `3` analytical views, strict `PRAGMA foreign_keys = ON` (`0` violations), and `10` verified SQL queries.
- **Exploratory Data Analysis (`notebooks/EDA_Analysis.ipynb`, `src/analytics/eda.py`):** Exports `19` high-DPI charts under `reports/eda_charts/` and documents `10` data-verified findings across AUM, SIP inflows, category heatmaps, demographics, geography, folios, correlations, and sector allocations.
- **Quantitative Performance Analytics (`notebooks/Performance_Analytics.ipynb`):** Evaluates Daily Returns, dual **Calendar (`365.25d`) & Trading-Day (`252d`) CAGR**, **Sharpe & Sortino Ratios** (`6.5%` RBI repo proxy), **OLS Beta & Market-Model vs. CAPM Jensen's Alpha**, **Maximum Drawdown**, **0–100 Composite Scorecard**, and **Tracking Error** vs. Nifty 50 / Nifty 100.
- **Advanced Behavioral & Tail Risk Analytics (`notebooks/Advanced_Analytics.ipynb`, `src/analytics/advanced.py`):** Historical **95% VaR & CVaR**, simplified **Rolling 90-Day Sharpe**, **Investor Acquisition Cohorts** (redemptions strictly excluded), **SIP Continuity Monitoring** (`>= 6` SIP rule, `> 35` day `At-Risk` threshold), strict risk-grade **Mutual Fund Recommender** (`src/analytics/recommender.py`), and normalized **Equity Portfolio Sector HHI**.
- **Power BI Dashboard Preparation Toolkit (`dashboard/`):** Exports `19` star-schema/aggregate CSVs (`101,071` rows), parameterized Power Query M scripts, `28` DAX measures, and a 4-page build guide *(interactive `.pbix` GUI assembly documented below)*.
- **Bonus Implementations (`B1–B5`):** Scheduled Live MFAPI NAV ETL (`scripts/live_nav_fetch.py`), optional Streamlit portal (`dashboard/streamlit_app.py`), **5-Year Monte Carlo GBM Projection**, **Markowitz Efficient Frontier** (`src/analytics/bonus_quant.py`), and **Weekly HTML Digest** (`src/reporting/weekly_email_report.py`).

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Language & Config** | Python `3.12+`, `pathlib`, `argparse`, `logging` |
| **Data Processing** | `pandas`, `numpy`, `scipy`, `requests` |
| **Database & SQL** | `SQLite 3`, `SQLAlchemy 2.x` (`create_engine`, `DataFrame.to_sql`) |
| **Visualization & Reporting** | `matplotlib`, `seaborn`, `plotly`, `kaleido`, `Pillow`, Chromium/Edge Headless PDF, OOXML `.pptx` |
| **Notebooks, UI & QA** | `jupyter`, `nbformat`, `nbclient`, `pytest`, `streamlit` *(optional B2 UI)*, Power BI Desktop *(manual PBIX GUI)* |

---

## 4. Project Architecture

```mermaid
flowchart LR
    RAW["data/raw/ (10 CSVs + 6 MFAPI)"] --> INGEST["src/ingestion/read_csv.py"]
    INGEST --> CLEAN["src/cleaning/ (NAV > 0, TER 0.1-2.5%, Dedup)"]
    CLEAN --> REJ["data/rejected/ (Quarantine)"]
    CLEAN --> PROC["data/processed/ (10 Clean CSVs)"]
    PROC --> DB[("bluestock_mf.db (14 Tables, 3 Views)")]
    PROC --> EDA["src/analytics/eda.py (19 PNGs)"]
    DB --> SQL["sql/queries.sql (10 Analytical Queries)"]
    PROC --> PERF["Performance & Risk Analytics (src/analytics/)"]
    PERF --> BONUS["Bonus Quant (Monte Carlo, Markowitz, HTML)"]
    PERF --> PBI["dashboard/prepared_data/ + DAX + Power Query M"]
    PERF --> DOCS["reports/Final_Report.pdf & Bluestock_MF_Presentation.pptx"]
```

---

## 5. Folder Structure

```text
Bluestock-Mutual-Fund-Analytics/
├── dashboard/
│   ├── prepared_data/                  # 19 star-schema & analytics CSVs for Power BI
│   ├── POWER_BI_IMPLEMENTATION_GUIDE.md
│   ├── dax_measures.dax                # 28 DAX KPIs & ratios across 4 pages
│   ├── power_query_m.pq                # Parameterized Power Query M ingestion
│   ├── prepare_powerbi_data.py         # Dataset exporter
│   └── streamlit_app.py                # Bonus B2 optional Streamlit web portal
├── data/
│   ├── raw/                            # Original immutable source CSVs + raw live NAVs
│   ├── processed/                      # 10 cleaned canonical CSVs + live NAV clean CSVs
│   └── rejected/                       # Quarantined invalid records (live_nav_rejected.csv)
├── notebooks/
│   ├── EDA_Analysis.ipynb              # Executed 32-cell EDA notebook
│   ├── Performance_Analytics.ipynb     # Executed 30-cell performance attribution notebook
│   └── Advanced_Analytics.ipynb        # Executed 18-cell tail-risk & behavioral notebook
├── reports/
│   ├── eda_charts/                     # 19 high-DPI PNG visualizations
│   ├── Final_Report.pdf                # Final 18-section capstone PDF report
│   ├── Bluestock_MF_Presentation.pptx  # 12-slide capstone presentation deck
│   ├── FINAL_SUBMISSION_CHECKLIST.md   # Rubric & self-review checklist
│   ├── final_project_audit.md          # Pre-remediation audit report
│   ├── final_evaluation_report.md      # Rubric evaluation summary
│   ├── fund_scorecard.csv              # 40-scheme 0-100 composite scorecard
│   ├── cagr_comparison.csv             # Calendar & 252-day trading CAGRs
│   ├── alpha_beta.csv                  # OLS Beta, raw Alpha & CAPM Jensen Alpha
│   ├── var_cvar_report.csv             # 95% historical VaR & CVaR results
│   ├── sip_continuity_report.csv       # Eligible (>=6 SIP) gap & At-Risk status
│   ├── monte_carlo_5yr.png & _summary.csv
│   ├── markowitz_efficient_frontier.png & _portfolios.csv
│   └── weekly_performance_report.html  # Standalone HTML weekly digest
├── scripts/
│   ├── run_pipeline.py                 # Master capstone coordinator CLI
│   ├── etl_pipeline.py                 # Standalone ETL CLI wrapper
│   ├── compute_metrics.py              # Performance + Advanced analytics CLI
│   ├── recommender.py                  # Risk-appetite recommendation CLI
│   └── live_nav_fetch.py               # Scheduled weekday MFAPI NAV ETL runner
├── sql/
│   ├── schema.sql                      # 14-table SQLite star schema DDL
│   ├── queries.sql                     # 10 verified analytical SQL queries
│   └── views/                          # 3 analytical SQL views
├── src/
│   ├── config/                         # settings.py (pathlib) & database_config.py
│   ├── ingestion/                      # read_csv.py & live_nav_fetch.py
│   ├── cleaning/                       # Modular dataset cleaners
│   ├── database/                       # connection.py & loader.py (SQLAlchemy)
│   ├── validation/                     # data_quality.py & db_checks.py
│   ├── analytics/                      # returns, risk, regression, drawdown, scoring, eda, advanced, bonus_quant
│   ├── reporting/                      # capstone_report.py, capstone_slides.py, weekly_email_report.py
│   ├── utils/                          # Central file/stdout logging
│   └── main.py                         # Central 11-step ETL module
├── tests/                              # Automated pytest suite across all modules
├── data_dictionary.md                  # Full CSV & star-schema column reference
├── requirements.txt                    # Core dependencies
└── README.md
```

---

## 6. Dataset Descriptions

| Cleaned Dataset (`data/processed/`) | Rows | Coverage | Target DB Table(s) |
|---|---:|---|---|
| `01_fund_master_clean.csv` | `40` | `40` schemes across `10` AMCs (`TER 0.55%–1.64%`) | `dim_funds`, `dim_fund_houses` |
| `02_nav_history_clean.csv` | `46,000` | `2022-01-03` to `2026-05-29` (`1,150` weekday dates) | `fact_nav_history`, `dim_date` |
| `03_aum_by_fund_house_clean.csv` | `90` | `2022–2025` (`9` reporting dates across `10` AMCs) | `fact_aum_by_fund_house` |
| `04_monthly_sip_inflows_clean.csv` | `48` | `2022-01` to `2025-12` (`12` baseline `2022` NULL YoY) | `fact_monthly_sip_inflows`, `dim_months` |
| `05_category_inflows_clean.csv` | `144` | `12` categories × `12` months (`FY 2024–25`) | `fact_category_inflows` |
| `06_industry_folio_count_clean.csv` | `21` | `2022-01` (`13.26 Cr`) to `2025-12` (`26.12 Cr`) | `fact_industry_folio_count` |
| `07_scheme_performance_clean.csv` | `40` | Trailing returns, ratios, AUM & `5` `risk_grade` tiers | `fact_scheme_performance` |
| `08_investor_transactions_clean.csv` | `32,778` | `5,000` investors (`2024-01-01` to `2025-05-30`) | `dim_investors`, `fact_investor_transactions` |
| `09_portfolio_holdings_clean.csv` | `322` | `34` equity schemes (`6` debt funds hold no equities) | `fact_portfolio_holdings` |
| `10_benchmark_indices_clean.csv` | `8,050` | `7` benchmark indices (`NIFTY50`, `NIFTY100`, etc.) | `fact_benchmark_indices` |

See [data_dictionary.md](data_dictionary.md) for full column types, constraints, and live MFAPI isolation notes.

---

## 7. Installation & Setup

### Prerequisites
- Python `3.12+` (verified on Python `3.12.8`)
- Microsoft Edge (`msedge`) only if regenerating `reports/Final_Report.pdf`
- Power BI Desktop *(optional, required only to interactively open/save the `.pbix` file)*

### Setup Commands

```bash
# Clone the repository
git clone https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline.git
cd Mutual-Fund-Analytics-Pipeline

# Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

# Install core project dependencies
pip install -r requirements.txt
```

### Environment Variables *(Optional — Bonus B5 SMTP Only)*
No credentials are stored in source control. If integrating external email dispatch into `src/reporting/weekly_email_report.py`, export `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `BLUESTOCK_SMTP_SENDER` externally.

---

## 8. How to Run

Execute all commands from the repository root (`Bluestock-Mutual-Fund-Analytics/`):

```bash
# Master Coordinator: ETL + Data Quality + SQLite Load + DB Validation + Performance + Advanced Analytics
python scripts/run_pipeline.py
python scripts/run_pipeline.py --help

# Optional master flags (include document rebuild or Monte Carlo / Markowitz bonus runs)
python scripts/run_pipeline.py --with-reports
python scripts/run_pipeline.py --with-bonus

# Individual Entry Points
python scripts/etl_pipeline.py                          # ETL + DB build + Day 3 metrics
python scripts/compute_metrics.py                       # Performance + Advanced metrics only
python scripts/recommender.py --risk Moderate --top-n 3 # Risk-based fund recommender CLI
python scripts/live_nav_fetch.py --dry-run              # Safe offline check for live MFAPI script

# Optional Bonus B2 Streamlit Portal (install streamlit first)
pip install streamlit
streamlit run dashboard/streamlit_app.py

# Run complete automated pytest suite
python -m pytest -v
```

---

## 9. Database Access (`bluestock_mf.db`)

Local SQLite binaries (`*.db`, `*.sqlite`) are excluded in `.gitignore` and omitted from GitHub. Running `python scripts/etl_pipeline.py` (or `python scripts/run_pipeline.py`) builds `bluestock_mf.db` locally from `sql/schema.sql` (`93,888` rows across `14` tables and `3` analytical views) with foreign-key enforcement active (`0` violations).

Verify DB integrity and run SQL queries via Python:

```bash
python -c "from src.database import get_engine; from src.validation import run_database_checks; r = run_database_checks(get_engine()); print('OK:', r['overall_ok'], 'FK:', r['fk_violations'], 'Tables:', len(r['table_counts']))"
```

---

## 10. Power BI Dashboard Status & Instructions

> **Dashboard Status Notice:** `dashboard/bluestock_mf_dashboard.pbix` and `reports/dashboard_screenshots/` are not yet compiled because Power BI Desktop Store GUI lacks headless CLI/COM build automation. No mock screenshots are substituted.

All required BI modeling artifacts are prepared and ready under `dashboard/`:
1. Generate all `19` clean CSV tables (`dashboard/prepared_data/`, `101,071` rows):
   ```bash
   python dashboard/prepare_powerbi_data.py
   ```
2. Open Power BI Desktop -> configure parameter `pPreparedDataDir` -> paste [dashboard/power_query_m.pq](dashboard/power_query_m.pq).
3. Wire relationships per [dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md](dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md) (`amfi_code`, `fund_house`, `investor_id`, `date`, `month`, one-to-many single direction).
4. Add the `28` measures from [dashboard/dax_measures.dax](dashboard/dax_measures.dax) and assemble the 4 pages (*Industry Overview*, *Fund Performance* + NAV Drill-Through, *Investor Analytics*, *SIP & Market Trends*) with slicers (`Year`, `Fund House`, `Category`, `Plan`, `State`, `Age Group`, `City Tier`), then save as `dashboard/bluestock_mf_dashboard.pbix`.
5. *Publishing Note (Task 6):* Publishing to Power BI Service requires interactive sign-in to an authenticated Power BI Pro/organizational workspace; synthetic capstone data is kept local and no public dashboard URL was fabricated.

---

## 11. Project Results Summary

- **Tracked AMC Scale:** Combined 10-AMC AUM reached **`₹62.74 lakh crore`** (`2025-12-31`), led by **SBI Mutual Fund** at **`₹12.50 lakh crore`** (`19.92%` share, `+106.61%` growth vs. `2022-03`). *(Prompt reference `₹81L Cr` reflects broader full-industry context outside the 10 tracked AMCs.)*
- **SIP & Folio Boom:** Monthly SIP inflows peaked at **`₹31,002 crore`** (`2025-12`, `+169.2%` vs. `2022-01`) and folios expanded **`+96.98%`** from `13.26 crore` to **`26.12 crore`**.
- **Top Scorecard Scheme:** **Mirae Asset Large Cap Fund - Regular - Growth (`148567`)** ranked `#1` (`Score = 85.90`, `3Y CAGR = 33.99%`, `Sharpe = 1.46`, `CAPM Jensen Alpha = 20.83%`).
- **Downside Tail Risk (95% CVaR):** Small Cap equity carries the highest daily tail risk (`ABSL Small Cap Fund`, `3.25%` daily loss) while Liquid debt sustains stability (`ICICI Pru Liquid Fund`, `0.04%` daily loss).
- **Portfolio Optimization (Bonus B4):** Long-only Markowitz Max-Sharpe portfolio achieves **`Sharpe = 2.693`** (`Annual Return = 12.41%`, `Volatility = 2.20%`) combining Liquid debt (`73.1%`) with top equity schemes.

---

## 12. Reports and Presentation

- **Final Capstone PDF Report:** [reports/Final_Report.pdf](reports/Final_Report.pdf)
- **Executive 12-Slide Presentation:** [reports/Bluestock_MF_Presentation.pptx](reports/Bluestock_MF_Presentation.pptx)
- **Submission Checklist:** [reports/FINAL_SUBMISSION_CHECKLIST.md](reports/FINAL_SUBMISSION_CHECKLIST.md)
- **Audit & Evaluation Reports:** [reports/final_project_audit.md](reports/final_project_audit.md) | [reports/final_evaluation_report.md](reports/final_evaluation_report.md)

---

## 13. Limitations and Future Scope

- **4.40-Year NAV Span:** NAV history runs `2022-01-03` to `2026-05-29`; `5Y CAGR` is left `NaN` rather than extrapolated from insufficient history.
- **Synthetic Data Properties:** Near-zero daily NAV cross-scheme correlations (`-0.0467` to `+0.0427`) and sparse random transaction spacing over 17 months yield a high `97.80%` `At-Risk` SIP flag rate under the `> 35` day rule.
- **Future Scope:** Register weekday 8 PM live MFAPI ingestion (`scripts/live_nav_fetch.py`), finalize `bluestock_mf_dashboard.pbix` in Power BI Desktop GUI, and host `dashboard/streamlit_app.py` for interactive deployment.

---

## 14. Author

- **Aditya Patil**
- **GitHub:** [https://github.com/Adiitya09](https://github.com/Adiitya09)
- **Repository:** [https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline](https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline)
