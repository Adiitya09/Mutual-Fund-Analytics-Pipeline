# Data Quality Report

**Generated:** 2026-12-21 19:25:07  
**Overall Status:** PASS (18/18 checks passed)

## 1. Dataset Cleaning Summary (10 Core Datasets)

| Dataset | Raw Rows | Clean Rows | Rejected Rows | Duplicates Removed | Source Nulls |
|---|---:|---:|---:|---:|---:|
| `01_fund_master` | 40 | 40 | 0 | 0 | 0 |
| `02_nav_history` | 46,000 | 46,000 | 0 | 0 | 0 |
| `03_aum_by_fund_house` | 90 | 90 | 0 | 0 | 0 |
| `04_monthly_sip_inflows` | 48 | 48 | 0 | 0 | 12 |
| `05_category_inflows` | 144 | 144 | 0 | 0 | 0 |
| `06_industry_folio_count` | 21 | 21 | 0 | 0 | 0 |
| `07_scheme_performance` | 40 | 40 | 0 | 0 | 0 |
| `08_investor_transactions` | 32,778 | 32,778 | 0 | 0 | 0 |
| `09_portfolio_holdings` | 322 | 322 | 0 | 0 | 0 |
| `10_benchmark_indices` | 8,050 | 8,050 | 0 | 0 | 0 |

## 2. Quarantined / Rejected Records (`data/rejected/`)

- Core 10 datasets hard-rejected rows: **0**
- Live MFAPI audit quarantined rows (`live_nav_rejected.csv`): **1** (row `07-04-2013` with `nav = 0.0` in `live_nav_120503_raw.csv`; Day 1 `live_nav_*_clean.csv` files preserved unaltered).

## 3. Automated Quality Checks

| Check | Status | Details |
|---|---|---|
| All 10 cleaned datasets non-empty | **PASS** | Dataset count: 10/10 |
| Fund master unique amfi_code | **PASS** | 40 unique schemes |
| NAV history unique (amfi_code, date) | **PASS** | 46000 rows |
| AUM unique (date, fund_house) | **PASS** | 90 rows |
| Monthly SIP unique month | **PASS** | 48 months |
| Category inflows unique (month, category) | **PASS** | 144 rows |
| Industry folio unique month | **PASS** | 21 snapshots |
| Scheme performance unique amfi_code | **PASS** | 40 schemes |
| Portfolio holdings unique (amfi_code, stock_symbol, portfolio_date) | **PASS** | 322 holdings |
| Benchmark indices unique (date, index_name) | **PASS** | 8050 rows |
| Standard ISO date/month formats | **PASS** | All date columns match YYYY-MM-DD and month columns match YYYY-MM |
| Positive NAV values (nav > 0) | **PASS** | min=26.1366, max=4268.5497 |
| Positive transaction amounts (amount_inr > 0) | **PASS** | min=400, max=597498 |
| Expense ratio bounds (0.1..2.5%) | **PASS** | min=0.55%, max=1.64% |
| Morningstar ratings valid (1..5) | **PASS** | values=[3, 4, 5] |
| Benchmark close values positive | **PASS** | min=1444.13, max=79075.39 |
| Cross-dataset AMFI code referential integrity | **PASS** | orphans -> nav:0, perf:0, tx:0, holdings:0 |
| Fund house consistency (AUM vs Fund Master) | **PASS** | orphan fund houses: 0 |

## 4. Observed Domain Anomalies & Preserved Warnings

- **`04_monthly_sip_inflows`**: 12 rows have NULL yoy_growth_pct (expected 2022 baseline without 2021 history)
- **`04_monthly_sip_inflows`**: Preserved upper outlier(s) in new_sip_accounts_lakh (> 11.92) at month(s): 2025-04
- **`06_industry_folio_count`**: 11/21 rows show source 2-decimal rounding variance (max 0.0100 cr) vs component sum
- **`07_scheme_performance`**: Column `category` in 07_scheme_performance stores sub-categories matching 01_fund_master.sub_category
- **`08_investor_transactions`**: 880 SIP transactions have amount_inr below fund_master.min_sip_amount (preserved as valid positive cashflows; soft rule alert)
- **`08_investor_transactions`**: City mapped to multiple states (NCR/border): ['Gurugram']
- **`09_portfolio_holdings`**: 9 holdings exceed 25% single-stock weight (preserved authentic source values)
- **`09_portfolio_holdings`**: Covers 34 Equity schemes; 6 Debt schemes (`100025`, `101208`, `118636`, `119120`, `120507`, `120844`) hold no equity stocks as expected.
- **Live MFAPI Cross-Validation (Day 1)**: All 6 live-fetched target AMFI codes exhibit scheme/plan mismatches against static `01_fund_master.csv` (`5 SCHEME_MISMATCH`, `1 PLAN_MISMATCH`) and are kept isolated from `fact_nav_history`.
