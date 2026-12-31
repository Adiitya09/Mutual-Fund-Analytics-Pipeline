# Bluestock Mutual Fund Analytics — Final Evaluation Report

**Evaluation Date:** 2026-12-30  
**Repository:** `D:\Bluestock\Bluestock-Mutual-Fund-Analytics` (`branch: main`)

---

## 1. Official Capstone Rubric Evaluation (Core Deliverables — 100 Marks)

| Deliverable | Weight | Status | Estimated Score | Reason for Score |
|---|---:|---|---:|---|
| **D1 – ETL Pipeline** | 15% | **Complete & Verified** | **15 / 15** | Repeatable 11-step ETL (`scripts/etl_pipeline.py` -> `src/main.py`) reads all 10 CSVs via `pathlib.Path` (`0` hardcoded drive paths), cleans `87,533` records in `4.20s`, quarantines bad live NAV (`live_nav_rejected.csv`), handles `0`-weekend/non-ffill holidays properly, logs to `etl_pipeline.log`, and passes `18/18` quality checks (`tests/test_cleaning.py`). |
| **D2 – SQLite Database** | 10% | **Complete & Verified** | **10 / 10** | Star schema (`sql/schema.sql`, `14` tables, `93,888` rows, `3` views) loaded via SQLAlchemy `create_engine()` and `DataFrame.to_sql()`, `PRAGMA foreign_keys = ON` (`0` FK violations), `10/10` SQL queries verified (`sql/queries.sql`), `data_dictionary.md`, `database_validation_report.md`. Fixed Git tracking issue (`*.db` added to `.gitignore`, `bluestock_mf.db` removed from Git index via `git rm --cached`). |
| **D3 – EDA Notebook** | 15% | **Complete & Verified** | **15 / 15** | `notebooks/EDA_Analysis.ipynb` (`32` cells, `14/14` code cells executed, `0` errors) and `src/analytics/eda.py` generate `19` high-DPI PNG charts in `reports/eda_charts/`, covering all 12 analysis requirements and `10` data-verified findings in `reports/EDA_findings.md` (`tests/test_eda.py` all passing). |
| **D4 – Performance Analytics** | 15% | **Complete & Verified** | **15 / 15** | `notebooks/Performance_Analytics.ipynb` (`30` cells, `14/14` executed, `0` errors), `scripts/compute_metrics.py`, and `src/analytics/` evaluate all 40 schemes (`benchmark_comparison.png`, `fund_scorecard.csv`, `cagr_comparison.csv`, `alpha_beta.csv`). Audit added explicit 252-trading-day CAGR alongside calendar CAGR (`5Y CAGR` preserved N/A for `4.40y` span) and CAPM `Rf=6.5%` Jensen Alpha alongside raw OLS alpha (`tests/test_performance_analytics.py` all passing). |
| **D5 – Interactive Power BI Dashboard** | 20% | **Blocked (Prep Kit Complete)** | **8 / 20** | **Blocker:** No `.pbix` existed and Power BI Desktop (`2.161.851.0` Store GUI) offers no headless CLI/COM `.pbix` compilation or UI screenshot automation (`reports/dashboard_screenshots/` omitted cleanly rather than faking PNGs). Awarded `8/20` strictly for verified `dashboard/prepare_powerbi_data.py` (`19` CSV tables, `101,071` rows), `power_query_m.pq`, `dax_measures.dax` (28 DAX measures), and 4-page `POWER_BI_IMPLEMENTATION_GUIDE.md`; `-12` deducted for unbuilt interactive `.pbix` binary. |
| **D6 – Advanced Analytics** | 10% | **Complete & Verified** | **10 / 10** | `notebooks/Advanced_Analytics.ipynb` (`18` cells, `8/8` executed, `0` errors), `src/analytics/advanced.py`, `src/analytics/recommender.py`, `scripts/recommender.py`. Implements VaR/CVaR (`40` schemes), Rolling 90d Sharpe (`5` funds, `rolling_sharpe_chart.png`), Investor Cohorts (`2024`/`2025`, redemptions excluded), SIP Continuity (`1,362` eligible `>=6` SIPs, `>35d` At-Risk = `97.80%`), Risk Recommender (zero cross-grade leakage), and Normalized Sector HHI (`34` equity funds) (`tests/test_advanced_analytics.py` all passing). |
| **D7 – Final Report + Slides** | 15% | **Complete & Verified** | **15 / 15** | `reports/Final_Report.pdf` (`10` pages, visually inspected, `2.86 MB`, all `18` sections + charts + tables) generated via `src/reporting/capstone_report.py` (Edge headless HTML->PDF), and `reports/Presentation.pptx` (`15` widescreen slides, visually inspected, `1.85 MB`) generated via `src/reporting/capstone_slides.py` (valid OOXML). |
| **CORE TOTAL** | **100%** | — | **88 / 100** | Full marks across all CLI, database, Python analytics, testing, PDF, and PPTX deliverables; minus 12 marks strictly for the headless GUI limitation preventing automated `bluestock_mf.pbix` generation. |

---

## 2. Bonus Challenges Evaluation (Separate — Up to 50 Marks)

| Bonus ID | Feature | Status | Score | Verified Evidence & Limitations |
|---|---|---|---:|---|
| **B1** | Scheduled Live NAV ETL (`scripts/live_nav_fetch.py`) | **Complete (Scheduler Documented)** | **9 / 10** | `append_unique_nav_records` handles `mfapi.in` errors, enforces `nav > 0`, avoids duplicate `(amfi_code, date)`, and `--dry-run` passes; weekday 8:00 PM Windows Task Scheduler & Linux cron setup documented cleanly (`-1` because background OS scheduler daemon is not registered). |
| **B2** | Interactive Streamlit App (`dashboard/streamlit_app.py`) | **Implemented (Runtime Absent)** | **6 / 10** | Complete 4-tab UI and data/filter functions (`load_dashboard_bundle`, `filter_scheme_metrics`) verified via pytest; `-4` because optional `streamlit` runtime is not installed on host Python (`streamlit: False`), preventing live server rendering. |
| **B3** | Monte Carlo 5-Year Simulation (`src/analytics/bonus_quant.py`) | **Complete & Verified** | **10 / 10** | Deterministic `seed=42` GBM simulation (`1,000` paths x `1,260` trading steps) produces monotonic P10–P90 bands (`reports/monte_carlo_5yr.png`, `reports/monte_carlo_summary.csv`) with explicit stochastic assumptions and unit tests. |
| **B4** | Markowitz Efficient Frontier (`src/analytics/bonus_quant.py`) | **Complete & Verified** | **10 / 10** | SciPy SLSQP long-only optimization across `5` funds (`sum(w) = 1.0`, `0 <= w <= 1`, `Rf = 6.5%`) solves Min-Variance (`Vol=0.50%`, `Sharpe=0.68`) and Max-Sharpe (`Vol=2.20%`, `Sharpe=2.69`), exported to `reports/markowitz_efficient_frontier.png` and `reports/markowitz_portfolios.csv`. |
| **B5** | Automated Weekly HTML Email Digest (`src/reporting/weekly_email_report.py`) | **Complete (No Unsolicited Send)** | **9 / 10** | Generates standalone `reports/weekly_performance_report.html` (`1.54 MB`) with base64-embedded visuals, AUM/SIP cards, top/bottom 5 tables, VaR/CVaR, plus env-var `build_smtp_email_payload` helper (`-1` as SMTP send is disabled pending external credentials). |
| **BONUS TOTAL** | **Up to 50 Marks** | — | **44 / 50** | Evaluated conservatively based strictly on verified local execution and runtime availability. |

---

## 3. Automated Testing & Common Mistake Audit Summary

- **Full Pytest Suite (`python -m pytest -v`):** Verified across all 7 test modules (`test_cleaning.py`, `test_database.py`, `test_eda.py`, `test_performance_analytics.py`, `test_queries.py`, `test_advanced_analytics.py`, `test_capstone_audit_and_bonus.py`).
- **Notebooks Executed End-to-End (`0` Error Cells):** `EDA_Analysis.ipynb` (`32` cells / `14` code), `Performance_Analytics.ipynb` (`30` cells / `14` code), `Advanced_Analytics.ipynb` (`18` cells / `8` code).
- **15-Point Common Mistake Audit:** All check items verified clean (zero hardcoded Windows paths; zero weekend NAVs / non-ffill holiday returns; explicit 252d trading-day & calendar CAGR; AMC-level vs. 40-scheme AUM distinction preserved; `14` tables with `0` FK violations; benchmark date inner-join alignment; dual signed/positive VaR/CVaR labeling; normalized `HHI` weights summing to `1.0`; Redemptions excluded from cohort gross investments; `*.db` ignored in `.gitignore` and removed from Git index).
