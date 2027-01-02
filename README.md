# Bluestock Mutual Fund Analytics

End-to-end Mutual Fund Data Engineering, SQLite Star-Schema Warehousing, Exploratory Visual Analytics, Quantitative Performance Attribution, Behavioral Risk Intelligence, and Executive Reporting Capstone.

---

## 1. Project Overview

**Bluestock Mutual Fund Analytics** implements a reproducible, automated data pipeline and quantitative analytics suite covering **40 Indian mutual fund schemes** across **10 Asset Management Companies (AMCs)**, **46,000 weekday NAV observations** (`2022-01-03` to `2026-05-29`), **7 benchmark indices**, **32,778 retail investor transactions** (`5,000` unique investors), and **322 equity stock portfolio holdings**. All analytical tables, charts, reports, and BI model datasets are generated deterministically from validated CSVs in `data/processed/` and stored in `data/db/bluestock_mf.db`.

---

## 2. Key Features

- **Automated ETL & Orchestration ([scripts/etl_pipeline.py](scripts/etl_pipeline.py), [src/main.py](src/main.py)):** Extracts raw CSVs from `data/raw/`, standardizes ISO dates and enums, deduplicates composite keys, enforces numeric invariants (`nav > 0`, `amount_inr > 0`, TER `0.1%–2.5%`), runs `18/18` data-quality assertions, quarantines invalid rows in `data/rejected/`, loads the SQLite star schema, and optionally triggers bonus quantitative runs and report regeneration.
- **SQLite Star Schema ([sql/schema.sql](sql/schema.sql), [sql/queries.sql](sql/queries.sql)):** `14` normalized relational tables (`5` dimensions, `9` facts, `93,888` rows), `7` analytical indexes, `3` self-contained SQL views (`vw_scheme_summary`, `vw_investor_flow_summary`, `vw_fund_house_aum_share`), `PRAGMA foreign_keys = ON` (`0` violations), and `10` verified analytical SQL queries.
- **Exploratory Data Analysis ([notebooks/03_eda_analysis.ipynb](notebooks/03_eda_analysis.ipynb), [src/analytics/eda.py](src/analytics/eda.py)):** Exports `19` high-DPI charts under `reports/outputs/eda_charts/` and documents `10` verified empirical findings across NAV regimes, AMC AUM concentration, monthly SIP expansion, category inflows, investor demographics, T30/B30 geography, folios, return correlations, and AUM-weighted equity sectors.
- **Quantitative Performance Analytics ([notebooks/04_performance_analytics.ipynb](notebooks/04_performance_analytics.ipynb)):** Computes isolated per-scheme Daily Returns (no holiday forward-filling), dual **Calendar (`365.25d`) & Trading-Day (`252d`) CAGR**, **Sharpe & Sortino Ratios** (`6.5%` RBI repo proxy), **OLS Beta & CAPM Jensen's Alpha**, **Maximum Drawdown**, **0–100 Composite Scorecard**, and **Tracking Error** vs. Nifty 50 / Nifty 100.
- **Advanced Behavioral & Tail Risk Analytics ([notebooks/05_advanced_analytics.ipynb](notebooks/05_advanced_analytics.ipynb), [scripts/recommender.py](scripts/recommender.py)):** Computes Historical **95% VaR & CVaR**, simplified **Rolling 90-Day Sharpe**, **Investor Acquisition Cohorts** (redemptions strictly excluded from gross purchases), **SIP Continuity Monitoring** (`>= 6` SIP eligibility, `> 35` day `At-Risk` threshold), strict risk-grade **Mutual Fund Recommender**, and normalized **Equity Portfolio Sector HHI**.
- **Bonus Quantitative & Reporting Modules:** Retry-hardened incremental MFAPI NAV fetcher ([scripts/live_nav_fetch.py](scripts/live_nav_fetch.py)), optional Streamlit web portal ([dashboard/streamlit_app.py](dashboard/streamlit_app.py)), **5-Year Monte Carlo GBM Simulation** & **Long-Only Markowitz Efficient Frontier** ([src/analytics/bonus_quant.py](src/analytics/bonus_quant.py)), and **Weekly HTML Digest** ([src/reporting/weekly_email_report.py](src/reporting/weekly_email_report.py)).
- **Power BI Preparation Toolkit ([dashboard/](dashboard/)):** Exports `19` star-schema/aggregate CSVs (`dashboard/prepared_data/`, `101,071` rows), parameterized Power Query M ([dashboard/power_query_m.pq](dashboard/power_query_m.pq)), `28` DAX measures ([dashboard/dax_measures.dax](dashboard/dax_measures.dax)), and a 4-page build blueprint ([dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md](dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md)).

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Language & Config** | Python `3.12+`, `pathlib`, `argparse`, `logging` |
| **Data Processing** | `pandas`, `numpy`, `scipy`, `requests` |
| **Database & SQL** | `SQLite 3`, `SQLAlchemy 2.x` (`create_engine`, `DataFrame.to_sql`) |
| **Visualization & Reporting** | `matplotlib`, `seaborn`, `plotly`, `kaleido`, `Pillow`, headless Chromium/Edge PDF, OOXML `.pptx` |
| **Notebooks, Testing & BI** | `jupyter`, `nbformat`, `nbclient`, `pytest`, `streamlit` *(optional B2 UI)*, Power BI Desktop *(manual PBIX GUI)* |

---

## 4. Final Folder Structure

```text
Bluestock-Mutual-Fund-Analytics/
├── data/
│   ├── raw/                                # 10 immutable source CSVs + 6 raw live MFAPI CSVs
│   ├── processed/                          # 10 cleaned canonical CSVs + AMFI validation + 6 live clean CSVs
│   ├── db/
│   │   └── bluestock_mf.db                 # Local SQLite star schema (gitignored; rebuilt by etl_pipeline.py)
│   └── rejected/                           # Quarantined invalid records (live_nav_rejected.csv)
├── notebooks/
│   ├── 03_eda_analysis.ipynb               # Exploratory Data Analysis (32 cells)
│   ├── 04_performance_analytics.ipynb      # Performance & Risk Attribution (30 cells)
│   └── 05_advanced_analytics.ipynb         # Tail Risk, Cohorts, SIP Continuity & HHI (18 cells)
├── scripts/
│   ├── etl_pipeline.py                     # Master ETL, DB load, validation & analytics coordinator CLI
│   ├── live_nav_fetch.py                   # Scheduled weekday MFAPI NAV ETL with duplicate-safe append
│   ├── compute_metrics.py                  # Performance + Advanced analytics runner CLI
│   └── recommender.py                      # Risk-appetite mutual fund recommender CLI
├── sql/
│   ├── schema.sql                          # Self-contained 14-table star schema DDL, 7 indexes & 3 views
│   └── queries.sql                         # 10 verified analytical SQL queries
├── dashboard/
│   ├── prepared_data/                      # 19 Power BI star-schema & aggregate CSVs + manifest
│   ├── POWER_BI_IMPLEMENTATION_GUIDE.md    # Star-schema relationships & 4-page Power BI blueprint
│   ├── dax_measures.dax                    # 28 DAX KPIs & analytical measures
│   ├── power_query_m.pq                    # Parameterized Power Query M ingestion script
│   ├── prepare_powerbi_data.py             # Power BI CSV model exporter
│   └── streamlit_app.py                    # Optional interactive Streamlit UI (Bonus B2)
├── reports/
│   ├── Final_Report.pdf                    # Final 18-section capstone PDF report
│   ├── Presentation.pptx                   # 12-slide widescreen executive presentation
│   └── outputs/                            # Pipeline CSVs, PNGs, eda_charts/, HTML digest & validation reports
├── src/                                    # Supporting modular Python package imported by scripts/notebooks/tests
│   ├── config/                             # Centralized pathlib paths & SQLite settings
│   ├── ingestion/                          # CSV profiling, AMFI validation & MFAPI client
│   ├── cleaning/                           # Domain cleaners & quarantine helpers
│   ├── database/                           # SQLAlchemy engine & star-schema loader
│   ├── validation/                         # Automated data-quality & DB integrity checks
│   ├── analytics/                          # Returns, risk, regression, drawdown, scoring, EDA, advanced & bonus quant
│   ├── reporting/                          # PDF, PPTX & weekly HTML digest generators
│   ├── utils/                              # Central file/stdout logging
│   └── main.py                             # Core 11-step ETL module
├── tests/                                  # Automated pytest verification suite (7 test modules)
├── data_dictionary.md                      # Complete CSV & SQLite star-schema column reference
├── requirements.txt                        # Core Python dependencies
└── README.md
```

---

## 5. Dataset Descriptions

| Cleaned Dataset (`data/processed/`) | Rows | Coverage | Target DB Table(s) |
|---|---:|---|---|
| `01_fund_master_clean.csv` | `40` | `40` schemes across `10` AMCs (`TER 0.55%–1.64%`) | `dim_funds`, `dim_fund_houses` |
| `02_nav_history_clean.csv` | `46,000` | `2022-01-03` to `2026-05-29` (`1,150` weekday dates) | `fact_nav_history`, `dim_date` |
| `03_aum_by_fund_house_clean.csv` | `90` | `2022–2025` (`9` reporting dates across `10` AMCs) | `fact_aum_by_fund_house` |
| `04_monthly_sip_inflows_clean.csv` | `48` | `2022-01` to `2025-12` (`12` expected `2022` NULL YoY) | `fact_monthly_sip_inflows`, `dim_months` |
| `05_category_inflows_clean.csv` | `144` | `12` categories × `12` months (`FY 2024–25`) | `fact_category_inflows` |
| `06_industry_folio_count_clean.csv` | `21` | `2022-01` (`13.26 Cr`) to `2025-12` (`26.12 Cr`) | `fact_industry_folio_count` |
| `07_scheme_performance_clean.csv` | `40` | Trailing returns, ratios, AUM & `5` `risk_grade` tiers | `fact_scheme_performance` |
| `08_investor_transactions_clean.csv` | `32,778` | `5,000` investors (`2024-01-01` to `2025-05-30`) | `dim_investors`, `fact_investor_transactions` |
| `09_portfolio_holdings_clean.csv` | `322` | `34` equity schemes (`6` debt funds hold no equities) | `fact_portfolio_holdings` |
| `10_benchmark_indices_clean.csv` | `8,050` | `7` benchmark indices (`NIFTY50`, `NIFTY100`, etc.) | `fact_benchmark_indices` |

See [data_dictionary.md](data_dictionary.md) for full column types, constraints, and live MFAPI isolation notes.

---

## 6. Installation Instructions

### Prerequisites
- Python `3.12+`
- Microsoft Edge (`msedge`) or Chromium *(only if regenerating `reports/Final_Report.pdf`)*
- Power BI Desktop *(optional, required only to build and save `dashboard/bluestock_mf.pbix`)*

### Setup

```bash
git clone https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline.git
cd Mutual-Fund-Analytics-Pipeline

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

---

## 7. Running the ETL Pipeline, Analytics & Tests

Run all commands from the repository root (`Bluestock-Mutual-Fund-Analytics/`):

```bash
# 1. Execute complete ETL + SQLite warehouse build + quality checks + performance & advanced analytics
python scripts/etl_pipeline.py

# Optional ETL flags
python scripts/etl_pipeline.py --help
python scripts/etl_pipeline.py --skip-analytics    # Run ingestion, cleaning, DB build & quality checks only
python scripts/etl_pipeline.py --skip-etl          # Verify existing data/db/bluestock_mf.db & recompute metrics
python scripts/etl_pipeline.py --with-bonus        # Include 5Y Monte Carlo & Markowitz Efficient Frontier
python scripts/etl_pipeline.py --with-reports      # Regenerate PDF, PPTX, and weekly HTML digest

# 2. Standalone Analytics, Recommender & Live NAV Fetch
python scripts/compute_metrics.py
python scripts/recommender.py --risk Moderate --top-n 3
python scripts/live_nav_fetch.py --dry-run         # Safe offline check (omit --dry-run for live api.mfapi.in fetch)

# 3. Execute Jupyter Notebooks (optional batch run)
jupyter nbconvert --to notebook --execute --inplace notebooks/03_eda_analysis.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/04_performance_analytics.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/05_advanced_analytics.ipynb

# 4. Run full automated test suite
python -m pytest -v

# 5. Optional Streamlit Prototype (Bonus B2)
pip install streamlit
streamlit run dashboard/streamlit_app.py
```

---

## 8. SQL Database Instructions

`data/db/bluestock_mf.db` is excluded from Git via `.gitignore` (`*.db`) and recreated locally whenever `python scripts/etl_pipeline.py` runs.

- **Schema & Views:** [sql/schema.sql](sql/schema.sql) defines all `14` tables, `7` indexes, and `3` analytical views (`vw_scheme_summary`, `vw_investor_flow_summary`, `vw_fund_house_aum_share`) with `PRAGMA foreign_keys = ON`.
- **Analytical Queries:** [sql/queries.sql](sql/queries.sql) contains `10` verified business queries.

Verify database integrity and run all 10 queries from Python:

```bash
python -c "from src.database import get_engine; from src.validation import run_database_checks; r = run_database_checks(get_engine()); print('OK:', r['overall_ok'], 'FK:', r['fk_violations'], 'Tables:', len(r['table_counts']), 'Queries:', len(r['query_results']))"
```

---

## 9. Power BI Dashboard Instructions

> **Status Note:** A populated `dashboard/bluestock_mf.pbix` file has not been assembled yet because Power BI Desktop does not support headless CLI/COM model compilation. All prepared datasets, Power Query M scripts, and DAX measures are ready under `dashboard/`.

1. Refresh the Power BI prepared CSV layer (`19` tables, `101,071` rows in `dashboard/prepared_data/`):
   ```bash
   python dashboard/prepare_powerbi_data.py
   ```
2. Open Power BI Desktop, create parameter `pPreparedDataDir` pointing to `<repo_root>\dashboard\prepared_data\`, and paste the queries from [dashboard/power_query_m.pq](dashboard/power_query_m.pq).
3. Configure the star-schema relationships and 4-page layout per [dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md](dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md).
4. Add the `28` measures from [dashboard/dax_measures.dax](dashboard/dax_measures.dax), then save as `dashboard/bluestock_mf.pbix`.

---

## 10. Reports & Presentation

- **Final Capstone PDF Report:** [reports/Final_Report.pdf](reports/Final_Report.pdf)
- **Executive 12-Slide Presentation:** [reports/Presentation.pptx](reports/Presentation.pptx)
- **Generated Pipeline Outputs:** `reports/outputs/` (19 EDA PNGs in `eda_charts/`, performance & risk CSVs, Monte Carlo & Markowitz outputs, validation markdown reports, and `weekly_performance_report.html`)

---

## 11. Project Limitations

- **4.40-Year NAV Window:** Historical NAV observations span `2022-01-03` to `2026-05-29`; `5Y CAGR` is deliberately preserved as `NaN` rather than extrapolated.
- **Synthetic Data Characteristics:** Daily NAV series exhibit near-zero cross-scheme correlation (`-0.0467` to `+0.0427`), and sparse synthetic transaction spacing over `17` months results in `97.80%` `At-Risk` SIP flags under the `> 35`-day gap threshold.
- **Live MFAPI Isolation:** All `6` live-fetched MFAPI scheme codes exhibit scheme or plan mismatches against static `01_fund_master.csv` and are kept isolated in `data/processed/live_nav_*_clean.csv` rather than mixed into `fact_nav_history`.
- **Missing Interactive Deliverables:** `notebooks/01_data_ingestion.ipynb` and `notebooks/02_data_cleaning.ipynb` are absent because ingestion, cleaning, and warehouse loading were implemented directly as modular Python packages under `src/` and `scripts/etl_pipeline.py`; `dashboard/bluestock_mf.pbix` requires manual assembly in Power BI Desktop GUI.

---

## 12. Author

- **Aditya Patil**
- **GitHub:** [https://github.com/Adiitya09](https://github.com/Adiitya09)
- **Repository:** [https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline](https://github.com/Adiitya09/Mutual-Fund-Analytics-Pipeline)
