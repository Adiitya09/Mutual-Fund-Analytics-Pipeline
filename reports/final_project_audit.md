# Bluestock Mutual Fund Analytics — Pre-Completion Project Audit Report

**Audit Date:** 2026-12-30  
**Repository:** `D:\Bluestock\Bluestock-Mutual-Fund-Analytics` (`branch: main`, base commit `7cb1896`)

This audit reflects the inspected state of the repository at the start of Phase 1 (before capstone remediation edits), verified directly against source files, datasets, SQLite tables, notebooks, charts, tests, and system tooling.

---

## 1. Deliverable Audit Classification Summary

| ID | Deliverable | Rubric Weight | Classification | Verified Evidence & Audit Findings |
|---|---|---:|---|---|
| **D1** | ETL Pipeline (`src/main.py`, `scripts/etl_pipeline.py`) | 15% | **Implemented but requires improvement** | Modular 11-step pipeline exists in `src/main.py` (`87,533` rows across `10` datasets, `0` hardcoded paths, `etl_pipeline.log`, `test_cleaning.py` `6/6` pass). **Gap:** `scripts/etl_pipeline.py` entry-point wrapper requested in Phase 2/12 is missing; weekend/holiday handling rules (`is_weekend=0` in source, non-ffill daily gaps) need explicit documentation and verification test. |
| **D2** | SQLite Database (`bluestock_mf.db`, `sql/`) | 10% | **Implemented but requires improvement** | `14` star-schema tables (`93,888` rows), `3` views, `0` FK violations (`PRAGMA foreign_key_check`), `10/10` SQL queries pass, SQLAlchemy `create_engine` + `to_sql` verified, `data_dictionary.md` complete. **Critical Defect:** `bluestock_mf.db` is currently tracked in Git (`git ls-files *.db`) and `.gitignore` omits `*.db` / `*.sqlite`. |
| **D3** | EDA Notebook (`notebooks/EDA_Analysis.ipynb`) | 15% | **Complete and verified** | Executed `32`-cell notebook (`14/14` code cells, `0` errors), `src/analytics/eda.py`, `19` high-DPI PNG charts in `reports/eda_charts/` (`> 160 KB` each), `reports/EDA_findings.md` with `10` numerical findings, `test_eda.py` `9/9` pass. |
| **D4** | Performance Analytics (`Performance_Analytics.ipynb`, CSVs) | 15% | **Implemented but requires improvement** | `Performance_Analytics.ipynb` (`30` cells, `14/14` executed, `0` errors), `cagr_comparison.csv`, `alpha_beta.csv`, `fund_scorecard.csv`, `benchmark_comparison.png`, `test_performance_analytics.py` `9/9` pass. **Gaps:** (1) CAGR uses calendar-day annualisation (`elapsed_days / 365.25`) instead of also providing trading-day annualisation `(NAV_end/NAV_start)**(252/trading_days)-1` (`785` weekday obs in 3Y window vs `756`); (2) Alpha reports raw OLS intercept (`*252`) without CAPM risk-free-adjusted Jensen's Alpha (`Rf = 6.5%`); (3) `scripts/compute_metrics.py` wrapper missing. |
| **D5** | Interactive Power BI Dashboard (`dashboard/bluestock_mf.pbix`) | 20% | **Blocked by unavailable headless Power BI automation** | `dashboard/` contains only `.gitkeep`; no `.pbix` exists anywhere in `D:\Bluestock`, and `reports/dashboard_screenshots/` does not exist. Power BI Desktop `2.161.851.0` (`PBIDesktop.exe`) is a GUI-only Microsoft Store app without headless CLI/COM build/export/screenshot automation (`pbi-tools` not installed; UI COM blocked). Complete data model CSVs, DAX measures, Power Query M, and build guide can be prepared instead. |
| **D6** | Advanced Analytics (`Advanced_Analytics.ipynb`, CSVs) | 10% | **Complete and verified** *(minor wrapper gap)* | `Advanced_Analytics.ipynb` (`18` cells, `8/8` executed, `0` errors), `var_cvar_report.csv` (`40` schemes), `sip_continuity_report.csv` (`1,362` eligible), `rolling_sharpe_chart.png`, `src/analytics/recommender.py`, `src/analytics/advanced.py`, `test_advanced_analytics.py` `8/8` pass. **Minor Gap:** Add `scripts/recommender.py` CLI wrapper per Phase 12. |
| **D7** | Final Report PDF & Presentation PPTX | 15% | **Missing** | Neither `reports/Final_Report.pdf` nor `reports/Presentation.pptx` exists. Verified that Microsoft Edge (`159.0.4402.78`) headless `--print-to-pdf` works cleanly for `Final_Report.pdf` and pure-Python OOXML packaging builds `Presentation.pptx`. |

---

## 2. Bonus Challenges Pre-Completion Check (50 Marks Target)

| ID | Bonus Challenge | Classification | Notes |
|---|---|---|---|
| **B1** | Scheduled NAV ETL (`scripts/live_nav_fetch.py`) | **Implemented but requires improvement** | Core logic exists in `src/ingestion/live_nav_fetch.py`; needs `scripts/live_nav_fetch.py` CLI wrapper with safe SQLite/CSV duplicate-free append support + Windows Task Scheduler & Linux cron documentation. |
| **B2** | Streamlit Interactive Web App | **Missing** *(runtime blocked)* | `streamlit` package is not installed (`importlib.util.find_spec('streamlit') == False`). Interactive app code + modular data helper functions can be implemented & unit-tested without claiming live server runtime. |
| **B3** | Monte Carlo 5-Year Simulation | **Missing** | Not yet implemented; fully feasible using NumPy/Pandas/Matplotlib. |
| **B4** | Markowitz Efficient Frontier | **Missing** | Not yet implemented; fully feasible using SciPy `optimize.minimize`, NumPy, and Matplotlib. |
| **B5** | Automated HTML Email Report | **Missing** | Not yet implemented; HTML report generation + documented SMTP template (no sending without credentials) is feasible. |

---

## 3. Environment & Baseline Verification Snapshot

- **Pytest Baseline (`python -m pytest -v`):** `38 passed, 0 failed` (`test_cleaning.py`: 6, `test_database.py`: 4, `test_eda.py`: 9, `test_performance_analytics.py`: 9, `test_queries.py`: 2, `test_advanced_analytics.py`: 8).
- **Hardcoded Absolute Path Scan (`src/`, `tests/`, `notebooks/`):** `0` hardcoded `C:\` / `D:\` paths found.
- **SQLite Integrity (`bluestock_mf.db`):** `14/14` tables present (`93,888` rows), `3/3` views present, `0` FK violations, `10/10` SQL queries return valid non-empty results.
- **NAV Date Calendar Check:** `1,150` unique dates (`2022-01-03` to `2026-05-29`), `0` weekend dates (`260–262` weekday dates/year).
- **Available Document Tooling:** Microsoft Edge `159.0.4402.78` (`--headless=new --print-to-pdf` verified working), Pillow, Matplotlib, OpenPyXL, SciPy. Office PowerPoint COM (`win32com`) returns `Access is denied` inside sandbox; `python-pptx`, `reportlab`, `fpdf2`, `streamlit` are not installed.
