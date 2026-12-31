# Bluestock Mutual Fund Analytics Pipeline

An end-to-end Mutual Fund Data Engineering & Analytics platform built for the Bluestock Mutual Fund Data Engineering Internship. It integrates Day 1 multi-source ingestion (static AMFI/industry CSV datasets and live MFAPI feeds) with Day 2 modular data cleaning, quarantine tracking, a normalized SQLite star schema, automated validation checks, and 10 analytical SQL queries.

---

## 1. Project Overview

This repository implements a reproducible Python + SQLite ETL pipeline covering 40 Indian mutual fund schemes across 10 Asset Management Companies (AMCs), 46,000 daily historical NAV records (2022–2026), 32,778 investor transactions across 5,000 investors, 322 equity portfolio holdings, 8,050 benchmark index observations, and industry-level AUM, SIP, category inflow, and folio datasets.

## 2. Project Objectives

- Ingest and profile 10 canonical CSV datasets alongside live MFAPI NAV feeds while preserving unmodified raw files.
- Clean, standardize, deduplicate, and validate every dataset using modular, reusable domain cleaners, isolating invalid records into `data/rejected/`.
- Model all datasets into a relational **SQLite Star Schema** (`bluestock_mf.db`) with enforced primary keys, foreign keys, check constraints, indexes, and analytical views.
- Execute 10 business-critical analytical SQL queries covering risk-adjusted returns, Direct vs. Regular plans, AMC market share, benchmark outperformance, SIP momentum, category flows, investor demographics, and sector concentration.
- Guarantee correctness through automated data quality checks, database integrity audits, and a comprehensive `pytest` suite.

## 3. Technology Stack

- **Language:** Python 3.12+
- **Data Processing:** `pandas`, `numpy`, `scipy`
- **Database & ORM:** SQLite 3 (`PRAGMA foreign_keys = ON`), `SQLAlchemy >= 2.0`
- **API Ingestion:** `requests`, `urllib3`
- **Testing:** `pytest`
- **Visualization & Notebooks (supported dependencies):** `matplotlib`, `seaborn`, `plotly`, `jupyter`

## 4. Complete Project Directory Structure

```text
Bluestock-Mutual-Fund-Analytics/
├── data/
│   ├── raw/                             # 16 canonical source CSVs (10 core + 6 live MFAPI raw)
│   ├── processed/                       # 10 cleaned core CSVs + Day 1 live clean & validation CSVs
│   └── rejected/                        # Quarantined invalid records (e.g., live_nav_rejected.csv)
├── src/
│   ├── config/
│   │   ├── settings.py                  # Centralized pathlib paths & dataset mappings
│   │   └── database_config.py           # SQLite URL, chunk size, and pragma configuration
│   ├── ingestion/
│   │   ├── read_csv.py                  # Raw CSV reader, Day 1 profiler & AMFI validator
│   │   └── live_nav_fetch.py            # Live MFAPI NAV fetcher & scheme mapping validator
│   ├── cleaning/
│   │   ├── nav_cleaner.py               # Historical NAV cleaner & live NAV quarantine audit
│   │   ├── transaction_cleaner.py       # Investor transaction cleaning & business rule alerts
│   │   ├── performance_cleaner.py       # Scheme performance & risk bounds validation
│   │   └── other_cleaners.py            # Fund master, AUM, SIP, inflows, folio, holdings & benchmark cleaners
│   ├── analytics/
│   │   ├── returns.py                   # Daily return calculation, validation & multi-horizon CAGR
│   │   ├── risk_metrics.py              # Annualized Sharpe & Sortino ratios (Rf = 6.5% proxy)
│   │   ├── regression.py                # OLS Alpha & Beta regression against Nifty 100
│   │   ├── drawdown.py                  # Running max, max drawdown, peak/trough/recovery dates
│   │   ├── fund_scoring.py              # Composite 0–100 fund scorecard
│   │   ├── benchmark_analysis.py        # 3Y normalized benchmark chart & tracking error
│   │   └── eda.py                       # Day 3 EDA data pipelines, Plotly/Seaborn charts & reports
│   ├── database/
│   │   ├── connection.py                # SQLAlchemy engine & SQLite PRAGMA foreign_keys enforcement
│   │   └── loader.py                    # Star schema DDL execution, ordered data load & view creation
│   ├── validation/
│   │   ├── data_quality.py              # 18 post-cleaning data quality assertions & markdown report
│   │   └── db_checks.py                 # DB integrity, FK checks, SQL verification & markdown reports
│   ├── utils/
│   │   └── logger.py                    # Centralized console + file logging
│   └── main.py                          # Central ETL + Day 3 analytics orchestrator
├── sql/
│   ├── schema.sql                       # 5 dimension + 9 fact tables + indexes DDL
│   ├── queries.sql                      # 10 analytical SQL queries
│   └── views/
│       ├── vw_fund_house_aum_share.sql
│       ├── vw_investor_flow_summary.sql
│       └── vw_scheme_summary.sql
├── reports/
│   ├── amfi_scheme_code_explanation.txt # Day 1 AMFI code domain analysis
│   ├── data_quality_summary.txt         # Day 1 AMFI cross-validation summary
│   ├── day1_final_audit_report.txt      # Day 1 audit deliverable
│   ├── fund_master_exploration.txt      # Day 1 fund master exploration
│   ├── data_quality_report.md           # Post-cleaning validation report
│   ├── database_validation_report.md    # Star schema & SQL validation report
│   ├── etl_execution_report.md          # End-to-end ETL run report
│   ├── cagr_comparison.csv              # Day 3 1Y/3Y/5Y CAGR comparison across 40 schemes
│   ├── alpha_beta.csv                   # Day 3 OLS Alpha, Beta & R-Squared vs. Nifty 100
│   ├── fund_scorecard.csv               # Day 3 weighted 0–100 composite fund scorecard
│   ├── benchmark_comparison.png         # Day 3 Top 5 funds vs. Nifty 50 & Nifty 100 3Y chart
│   ├── eda_charts/                      # Day 3 EDA high-resolution PNG exports (19 charts)
│   ├── EDA_findings.md                  # Day 3 ten evidence-backed EDA findings
│   └── EDA_summary.txt                  # Day 3 EDA execution summary report
├── tests/
│   ├── test_cleaning.py                 # CSV reading, date parsing, dedup & cleaning bounds tests
│   ├── test_database.py                 # DB connectivity, schema, row counts & FK constraint tests
│   ├── test_queries.py                  # Execution tests for all 10 analytical SQL queries
│   ├── test_performance_analytics.py    # Day 3 returns, CAGR, Sharpe/Sortino, Alpha/Beta & scoring tests
│   └── test_eda.py                      # Day 3 EDA transformations, charts & deliverables tests
├── dashboard/                           # Preserved Day 1 placeholder directory
├── notebooks/
│   ├── .gitkeep
│   ├── Performance_Analytics.ipynb        # Day 3 interactive performance analytics notebook
│   └── EDA_Analysis.ipynb               # Day 3 interactive Exploratory Data Analysis notebook
├── bluestock_mf.db                      # Generated SQLite star schema database
├── data_dictionary.md                   # Complete dataset & star schema documentation
├── requirements.txt                     # Python dependencies
├── .gitignore
└── README.md
```

## 5. ETL Pipeline Architecture

Running `src/main.py` orchestrates 11 modular steps:

1. **Read Raw CSVs:** Load the 10 canonical raw datasets from `data/raw/`.
2. **Inspect Source Datasets:** Profile shapes, nulls, duplicates, anomalies, and regenerate Day 1 exploration & AMFI validation summaries.
3. **Clean & Transform:** Run specialized cleaners (`nav_cleaner`, `transaction_cleaner`, `performance_cleaner`, `other_cleaners`) using centralized rules.
4. **Save Cleaned Outputs:** Persist all 10 cleaned CSVs (`*_clean.csv`) to `data/processed/`.
5. **Quarantine Invalid Records:** Write rejected records (and live NAV zero-value anomalies) with rejection reasons to `data/rejected/`.
6. **Execute Schema DDL:** Apply `sql/schema.sql` cleanly with `PRAGMA foreign_keys = ON`.
7. **Load Star Schema:** Derive normalized dimensions (`dim_fund_houses`, `dim_funds`, `dim_investors`, `dim_date`, `dim_months`) and load all 9 fact tables + 3 views into `bluestock_mf.db`.
8. **Data Quality Validation:** Execute 18 automated schema, domain, and cross-dataset referential assertions.
9. **Database Integrity Validation:** Verify table/view existence, zero `PRAGMA foreign_key_check` violations, exact row counts, and all 10 analytical SQL queries.
10. **Generate Reports:** Write `data_quality_report.md`, `database_validation_report.md`, and `etl_execution_report.md` to `reports/`.
11. **Pipeline Summary:** Log and display final execution telemetry.

## 6. Data Cleaning Process

- **Whitespace & Null Standardization:** Trims strings and normalizes empty/placeholder tokens (`""`, `"nan"`, `"null"`, `"N/A"`) while preserving legitimate baseline nulls (`2022` `yoy_growth_pct` in `04_monthly_sip_inflows.csv`).
- **Date Normalization:** Standardizes date columns to ISO `YYYY-MM-DD` and monthly period keys to `YYYY-MM`.
- **Key & Referential Checks:** Coerces `amfi_code` to positive integers and enforces referential integrity against `01_fund_master`.
- **Domain Bounds & Deduplication:** Enforces `nav > 0`, `amount_inr > 0`, `0.1 <= expense_ratio_pct <= 2.5`, `std_dev_ann_pct > 0`, `max_drawdown_pct <= 0`, `morningstar_rating` in `1..5`, and removes key duplicates while logging authentic source warnings (e.g., 880 SIP transactions between 400–499 INR below `min_sip_amount=500`, `2025-04` SIP account spike of `46.00` lakh, and 1 quarantined `nav=0.0` row from `live_nav_120503_raw.csv`).

## 7. SQLite Star Schema Overview

- **5 Dimension Tables:**
  - `dim_fund_houses` (10 AMCs)
  - `dim_funds` (40 schemes)
  - `dim_investors` (5,000 unique investors)
  - `dim_date` (1,297 distinct calendar dates across all date-keyed facts)
  - `dim_months` (48 distinct monthly period keys with Indian Fiscal Year mapping)
- **9 Fact Tables:**
  - `fact_nav_history` (46,000 rows)
  - `fact_aum_by_fund_house` (90 rows)
  - `fact_monthly_sip_inflows` (48 rows)
  - `fact_category_inflows` (144 rows)
  - `fact_industry_folio_count` (21 rows)
  - `fact_scheme_performance` (40 rows)
  - `fact_investor_transactions` (32,778 rows)
  - `fact_portfolio_holdings` (322 rows)
  - `fact_benchmark_indices` (8,050 rows)
- **3 Analytical Views:** `vw_scheme_summary`, `vw_investor_flow_summary`, `vw_fund_house_aum_share`.

## 8. Analytical SQL Capabilities (`sql/queries.sql`)

1. Top 5 funds by AUM with risk-adjusted performance metrics (`return_1yr_pct`, `return_3yr_pct`, `alpha`, `sharpe_ratio`).
2. Funds with expense ratio below 1% (`expense_ratio_pct < 1.0`) across Direct and Regular plans.
3. Fund house AUM growth and market share evolution (2022 vs. 2025).
4. Average NAV per month by scheme and category (`avg_monthly_nav`, `min_monthly_nav`, `max_monthly_nav`).
5. Scheme cumulative return vs. matched benchmark index outperformance.
6. Monthly SIP inflows and Year-over-Year (YoY) growth trajectory (2022–2025).
7. Category-wise net inflows and market share ranking (FY 2024–25).
8. Investor transactions, T30/B30 counts, net flows, and KYC verification % by state.
9. Investor age group and payment mode behavior with equity allocation share.
10. Equity portfolio sector concentration alongside industry equity folio share context.

## 9. Installation Instructions

From the project root (`Bluestock-Mutual-Fund-Analytics/`):

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 10. Pipeline Execution Commands

Run from `Bluestock-Mutual-Fund-Analytics/`:

```bash
# Run the complete 11-step ETL pipeline
python -m src.main

# Optional: run Day 1 standalone ingestion & exploration script
python -m src.ingestion.read_csv

# Optional: fetch fresh live NAV histories from MFAPI (requires network access)
python -m src.ingestion.live_nav_fetch
```

## 11. Testing Commands

Run the complete `pytest` suite from `Bluestock-Mutual-Fund-Analytics/`:

```bash
python -m pytest -v
```

## 12. Database Verification Instructions

Inspect `bluestock_mf.db` and run SQL checks from Python:

```bash
python -c "from src.database import get_engine; from src.validation import run_database_checks; r = run_database_checks(get_engine()); print('OK:', r['overall_ok'], 'FK violations:', r['fk_violations'], 'Tables:', r['table_counts'])"
```

Or query with SQLite CLI (`sqlite3 bluestock_mf.db`):

```sql
PRAGMA foreign_keys = ON;
PRAGMA foreign_key_check;
SELECT * FROM vw_fund_house_aum_share ORDER BY date DESC, market_share_pct DESC LIMIT 10;
```

---

## 13. Day 3 — Mutual Fund Performance Analytics

### Overview & Data Sources
Day 3 adds quantitative mutual fund analytics in `src/analytics/` and `notebooks/Performance_Analytics.ipynb`, reading cleaned scheme metadata (`dim_funds`), 46,000 daily NAV records (`fact_nav_history`, `2022-01-03` to `2026-05-29`), and daily benchmark index series (`fact_benchmark_indices`: `NIFTY50`, `NIFTY100`) from `bluestock_mf.db` / `data/processed/`.

### Methodology & Financial Formulas
- **Daily Return:** `r_t = (NAV_t / NAV_{t-1}) - 1`, calculated strictly per scheme without forward-filling missing NAVs.
- **CAGR (`1Y`, `3Y`, `5Y`):** `(NAV_end / NAV_start)^(1 / n) - 1` using actual calendar years (`days / 365.25`). Because `02_nav_history_clean.csv` spans `4.40` years, 1Y and 3Y CAGR are computed for all 40 schemes, while 5Y CAGR is explicitly recorded as unavailable (`NaN`).
- **Risk-Free Rate Assumption:** Uses **6.5% annually** (`Daily Rf = (1 + 0.065)^(1/252) - 1`) as the RBI repo-rate proxy assumption for this assignment (not a verified historical daily repo-rate series).
- **Sharpe Ratio:** `((mean(r - Rf_daily)) / std(r)) * sqrt(252)`.
- **Sortino Ratio:** `((mean(r - Rf_daily)) / DownsideDeviation) * sqrt(252)`, where `DownsideDeviation = sqrt((1/N) * sum(min(0, r - Rf_daily)^2))` (MAR = 0 on excess returns).
- **Alpha & Beta (`scipy.stats.linregress`):** OLS regression `Fund Return = Alpha + Beta * Nifty100 Return + Error` on exact paired dates, with `Annualized Alpha = Daily Alpha * 252`.
- **Maximum Drawdown:** `min((NAV / cummax(NAV)) - 1)` with exact Peak, Trough, and Recovery dates.
- **Composite Scorecard (0–100):** Normalized rank score (`rank 1 = 100`) weighted `0.30 * CAGR_3Y + 0.25 * Sharpe + 0.20 * Alpha + 0.15 * ExpenseRatio + 0.10 * Drawdown`.
- **Tracking Error:** `std(Fund Daily Return - Benchmark Daily Return) * sqrt(252)` against `NIFTY50` and `NIFTY100` over the aligned 3-year window.

### Day 3 Execution & Notebook Commands

```bash
# Run full ETL + Day 3 quantitative analytics pipeline
python -m src.main

# Run Day 3 analytics standalone
python -c "from src.analytics import run_performance_analytics; run_performance_analytics()"

# Execute the interactive notebook headlessly from project root
python -c "import nbformat; from nbclient import NotebookClient; nb=nbformat.read('notebooks/Performance_Analytics.ipynb', as_version=4); NotebookClient(nb, timeout=180, kernel_name='python3').execute(); nbformat.write(nb, 'notebooks/Performance_Analytics.ipynb')"

# Or launch Jupyter interactively
jupyter notebook notebooks/Performance_Analytics.ipynb

# Run all unit & integration tests (Days 1-3)
python -m pytest -v
```

### Generated Day 3 Deliverables
- `notebooks/Performance_Analytics.ipynb`: Executed 15-section interactive analytics notebook with tables, interpretations, and visualizations.
- `reports/cagr_comparison.csv`: 1Y, 3Y, and 5Y CAGR comparison across all 40 schemes.
- `reports/alpha_beta.csv`: OLS Beta, Daily Alpha, Annualized Alpha, R-Squared, and paired observation counts vs. Nifty 100.
- `reports/fund_scorecard.csv`: Complete 0–100 composite scorecard for all 40 schemes sorted by rank.
- `reports/benchmark_comparison.png`: 3-year normalized cumulative growth chart (`Base = 100`) comparing Top 5 scored funds against Nifty 50 and Nifty 100.
- `tests/test_performance_analytics.py`: Automated tests covering returns, CAGR, Sharpe, Sortino, OLS regression, drawdowns, scoring bounds, tracking error, and deliverable generation.

---

## Exploratory Data Analysis

### Objectives & Datasets
Implements a reproducible Exploratory Data Analysis across all **10 cleaned CSV datasets** (`01_fund_master_clean.csv` through `10_benchmark_indices_clean.csv`) in `data/processed/` via `src/analytics/eda.py` and `notebooks/EDA_Analysis.ipynb`.

### 10 Analysis Areas Covered
1. **NAV Trend Analysis (Plotly):** Daily NAV trends for all 40 schemes (`2022-01-03` to `2026-05-29`) grouped in category small multiples plus a `Base = 100` normalized comparison, shading the 2023 bull-run and 2024 market-correction windows.
2. **AUM Growth by Fund House (Seaborn):** Year-end AUM snapshots (`2022–2025`), YoY growth, market share, and SBI Mutual Fund dominance (`₹12.50 lakh crore`).
3. **SIP Inflow Time-Series (Plotly):** 48-month SIP inflow trajectory (`2022-01` to `2025-12`, peak `₹31,002 crore`), new SIP registrations (`2025-04` spike `46.00 lakh`), implied ticket size, and yearly summaries.
4. **Category Inflow Heatmap (Seaborn):** FY 2024–25 Category × Month net inflow matrix (`₹ crore`) and total category inflow ranking.
5. **Investor Demographics (Seaborn/Matplotlib):** Age group distribution, SIP amount boxplots by age group, and gender breakdown across `5,000` unique investors.
6. **Geographic Distribution (Seaborn/Matplotlib):** State-wise SIP inflows across all `12` represented states and T30 vs. B30 city-tier transaction & amount shares.
7. **Folio Count Growth (Matplotlib):** Industry folio expansion from `13.26 crore` (`2022-01`) to `26.12 crore` (`2025-12`, `+96.98%`) plus snapshot growth rates.
8. **NAV Return Correlation Matrix (Seaborn):** Pairwise Pearson daily return correlations across 10 representative schemes spanning Equity and Debt sub-categories.
9. **Sector Allocation Donut Chart (Matplotlib/Seaborn):** AUM-weighted sector allocation across the 34 equity funds (`09_portfolio_holdings_clean.csv` weighted by `07_scheme_performance_clean.csv` AUM).
10. **Volatility & Category Mix (Seaborn):** Annualized return volatility and scheme count distribution across all 40 funds.

### Charting Libraries, Execution & Outputs
- **Libraries:** `plotly`, `kaleido` (static PNG export), `seaborn`, `matplotlib` (`300 DPI`).
- **Run EDA Pipeline Standalone:**
  ```bash
  python -c "from src.analytics.eda import run_eda_pipeline; run_eda_pipeline()"
  ```
- **Execute Notebook Headlessly from Project Root:**
  ```bash
  python -c "import nbformat; from nbclient import NotebookClient; nb=nbformat.read('notebooks/EDA_Analysis.ipynb', as_version=4); NotebookClient(nb, timeout=300, kernel_name='python3').execute(); nbformat.write(nb, 'notebooks/EDA_Analysis.ipynb')"
  ```
- **Run EDA Tests:**
  ```bash
  python -m pytest tests/test_eda.py -v
  ```
- **Output Locations:** `reports/eda_charts/` (**19** PNG charts), `reports/EDA_findings.md` (10 findings), `reports/EDA_summary.txt`, and `notebooks/EDA_Analysis.ipynb`.

### Documented Data Limitations
- `02_nav_history_clean.csv` spans `2022-01-03` to `2026-05-29` (no observations after May 2026).
- `08_investor_transactions_clean.csv` uses pre-binned `age_group` labels (`18-25`, `26-35`, `36-45`, `46-55`, `56+`) rather than continuous numeric ages, lists two gender values (`Male`, `Female`), and covers `12` states.
- Daily scheme NAV series show near-zero linear correlation (`-0.0467` to `+0.0427`) due to independent synthetic daily simulation.

---

## Advanced Analytics

Implements quantitative downside risk, behavioral cohort tracking, SIP continuity monitoring, rule-based fund recommendation, and portfolio sector concentration analysis in `src/analytics/advanced.py`, `src/analytics/recommender.py`, and `notebooks/Advanced_Analytics.ipynb`.

### Analysis Modules Covered
1. **Historical VaR & CVaR (95%):** Evaluates daily tail risk (`P_5(R)` and conditional expected shortfall `E[R | R <= VaR_95]`) independently across all `40` schemes (`reports/var_cvar_report.csv`).
2. **Rolling 90-Day Sharpe Ratio:** Evaluates simplified rolling risk-adjusted return `(RollingMean(90) / RollingStd(90)) * sqrt(252)` (with `min_periods=90`, `Rf = 0`) across 5 representative funds spanning all `risk_grade` tiers (`reports/rolling_sharpe_chart.png`).
3. **Investor Cohort Analysis:** Assigns `5,000` unique investors to acquisition cohorts (`2024`, `2025`) by earliest transaction date, distinguishing gross purchases (`SIP + Lumpsum`) from `Redemption` transactions and computing per-cohort SIP averages and top preferred schemes.
4. **SIP Continuity & At-Risk Analysis:** Filters investors with `>= 6` SIP transactions (`1,362` eligible out of `4,762` SIP investors) and flags those with average inter-SIP gaps `> 35` days as `At-Risk` (`reports/sip_continuity_report.csv`).
5. **Risk-Based Mutual Fund Recommender (`src/analytics/recommender.py`):** Exposes `recommend_funds(risk_appetite)` for `Low`, `Moderate`, and `High` profiles using exact dataset `risk_grade` mappings and descending Sharpe Ratio ranking (top 3 schemes).
6. **Sector Concentration Analysis (HHI):** Computes normalized sector-weight Herfindahl-Hirschman Index (`sum(w_i^2)` and `0–10,000` scale) across all `34` equity schemes in `09_portfolio_holdings_clean.csv`.

### Execution & Testing Commands

```bash
# Run Advanced Analytics module standalone
python -c "from src.analytics.advanced import run_advanced_analytics; run_advanced_analytics()"

# Execute the Advanced Analytics notebook headlessly from project root
python -c "import nbformat; from nbclient import NotebookClient; nb=nbformat.read('notebooks/Advanced_Analytics.ipynb', as_version=4); NotebookClient(nb, timeout=300, kernel_name='python3').execute(); nbformat.write(nb, 'notebooks/Advanced_Analytics.ipynb')"

# Run Advanced Analytics automated tests (or full pytest suite)
python -m pytest tests/test_advanced_analytics.py -v
python -m pytest -v
```

### Generated Advanced Analytics Deliverables
- `notebooks/Advanced_Analytics.ipynb`: Executed 18-cell notebook with formulas, tables, charts, and five quantitative key findings.
- `src/analytics/advanced.py` & `src/analytics/recommender.py`: Modular analytics and rule-based recommender implementations.
- `reports/var_cvar_report.csv`: Historical 95% VaR and CVaR results for all 40 schemes.
- `reports/sip_continuity_report.csv`: Investor-level SIP gap and continuity status for all 1,362 eligible investors.
- `reports/rolling_sharpe_chart.png`: Rolling 90-day Sharpe Ratio comparison across 5 representative schemes.
- `reports/advanced_analytics_summary.md`: Concise executive summary of all five key findings.
- `tests/test_advanced_analytics.py`: Automated test suite verifying formulas, edge cases, and deliverables.

---

## Final Capstone Deliverables, Submission Scripts & Bonus Modules

### Unified CLI Entry Points (`scripts/`)
```bash
# Run repeatable 11-step ETL + SQLite load + validation + scorecard metrics
python scripts/etl_pipeline.py

# Recompute Day 3 Performance + Advanced Risk Analytics reports
python scripts/compute_metrics.py

# Query Risk-Based Mutual Fund Recommender (Low / Moderate / High)
python scripts/recommender.py --risk Moderate --top-n 3

# Scheduled Live MFAPI NAV ETL (dry-run local check; remove --dry-run when network enabled)
python scripts/live_nav_fetch.py --dry-run
```

### Capstone Dashboards, Reporting & Bonus Analytics
- **Power BI Dashboard Toolkit (`dashboard/`):** Exports `19` Star-Schema & aggregate CSVs via `python dashboard/prepare_powerbi_data.py`, parameterized Power Query M (`dashboard/power_query_m.pq`), 4-page DAX measures (`dashboard/dax_measures.dax`), and step-by-step assembly instructions in `dashboard/POWER_BI_IMPLEMENTATION_GUIDE.md` *(Documents why `bluestock_mf.pbix` cannot be compiled without Power BI Desktop GUI automation).*
- **Executive Capstone Deliverables (`reports/`):** `Final_Report.pdf` (`python src/reporting/capstone_report.py`) and 15-slide `Presentation.pptx` (`python src/reporting/capstone_slides.py`), plus `final_project_audit.md` and `final_evaluation_report.md`.
- **Quantitative Bonus B1–B5:**
  - **B1 Scheduled Live NAV ETL:** `scripts/live_nav_fetch.py` with deduplicating incremental merge (`append_unique_nav_records`) and Windows Task Scheduler / Linux cron weekday 8:00 PM schedule instructions.
  - **B2 Interactive Streamlit Prototype:** `dashboard/streamlit_app.py` (run with optional `pip install streamlit && streamlit run dashboard/streamlit_app.py`).
  - **B3 5-Year Monte Carlo & B4 Markowitz Efficient Frontier:** `python src/analytics/bonus_quant.py` (`reports/monte_carlo_5yr.png`, `monte_carlo_summary.csv`, `markowitz_efficient_frontier.png`, `markowitz_portfolios.csv`).
  - **B5 Automated Weekly HTML Digest:** `python src/reporting/weekly_email_report.py` (`reports/weekly_performance_report.html` + env-var SMTP configuration without stored credentials).
