# Database Validation Report

**Generated:** 2026-12-21 19:25:07  
**Overall Status:** PASS

## 1. Connectivity & Integrity Checks

- SQLite Connection & `PRAGMA foreign_keys = ON`: **PASS**
- Missing Tables: **None**
- Missing Views: **None**
- Foreign Key Violations (`PRAGMA foreign_key_check`): **0**
- Row Count Mismatches vs Cleaned CSVs: **None**

## 2. Star Schema Table Row Counts

| Table Name | Role | Row Count |
|---|---|---:|
| `dim_fund_houses` | Dimension | 10 |
| `dim_funds` | Dimension | 40 |
| `dim_investors` | Dimension | 5,000 |
| `dim_date` | Dimension | 1,297 |
| `dim_months` | Dimension | 48 |
| `fact_nav_history` | Fact | 46,000 |
| `fact_aum_by_fund_house` | Fact | 90 |
| `fact_monthly_sip_inflows` | Fact | 48 |
| `fact_category_inflows` | Fact | 144 |
| `fact_industry_folio_count` | Fact | 21 |
| `fact_scheme_performance` | Fact | 40 |
| `fact_investor_transactions` | Fact | 32,778 |
| `fact_portfolio_holdings` | Fact | 322 |
| `fact_benchmark_indices` | Fact | 8,050 |

## 3. Analytical SQL Queries Verification (`sql/queries.sql`)

| Query | Status | Rows Returned |
|---|---|---:|
| Query 1: Top 5 Funds by AUM with Risk-Adjusted Performance Metrics | **PASS** | 5 |
| Query 2: Funds with Expense Ratio Below 1% | **PASS** | 14 |
| Query 3: Fund House AUM Growth and Market Share Evolution (2022 vs. 2025) | **PASS** | 10 |
| Query 4: Average NAV per Month by Scheme and Category | **PASS** | 2,120 |
| Query 5: Scheme Return vs. Matched Benchmark Index Outperformance | **PASS** | 37 |
| Query 6: Monthly SIP Inflows and Year-over-Year (YoY) Growth | **PASS** | 48 |
| Query 7: Category-Wise Net Inflows and Ranking (FY 2024-25) | **PASS** | 12 |
| Query 8: Investor Transactions, Net Flows and KYC Status by State | **PASS** | 12 |
| Query 9: Investor Age Group & Payment Mode Investment Behavior | **PASS** | 20 |
| Query 10: Equity Portfolio Sector Concentration & Industry Equity Folio Share Context | **PASS** | 14 |
