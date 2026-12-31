# Bluestock Mutual Fund Analytics — Power BI Dashboard Implementation Guide

## 1. Blocker Documentation (Why `bluestock_mf.pbix` Cannot Be Generated Headlessly)

- **Verified Machine Environment:** Microsoft Power BI Desktop (`2.161.851.0` Store package, `PBIDesktop.exe`) is installed on Windows, **but no existing `.pbix` file was present in the repository**, and Power BI Desktop does **not** expose a supported CLI or COM automation interface (`CoCreateInstance` UI/COM automation is blocked in the headless execution environment, `pbi-tools` is absent, and `.pbix` embeds proprietary binary Tabular Analysis Services `DataModel` ABF snapshots).
- **Honest Compliance:** In accordance with capstone audit rules, **no synthetic or non-PBIX artifact is mislabeled as `dashboard/bluestock_mf.pbix`**, and no static Matplotlib charts are falsely placed in `reports/dashboard_screenshots/`.
- **Complete Prepared Toolkit:** All star-schema dimension/fact datasets, analytical model tables (`dashboard/prepared_data/`), Power Query M scripts (`dashboard/power_query_m.pq`), DAX Measure Library (`dashboard/dax_measures.dax`), relationship specs, and page blueprints below allow `dashboard/bluestock_mf.pbix` to be assembled directly in Power BI Desktop in under 20 minutes.

---

## 2. Data Preparation Command

Generate all Power BI-ready star schema and aggregated CSV tables into `dashboard/prepared_data/`:

```bash
python dashboard/prepare_powerbi_data.py
```

---

## 3. Star Schema Relationship Specification

Create these **Many-to-One (`*:1`), Single Cross-Filter Direction** relationships in Power BI **Model View**:

| Fact / Aggregate Table | Foreign Key Column | Dimension Table | Primary Key Column | Cardinality |
|---|---|---|---|---|
| `dim_funds` | `fund_house` | `dim_fund_houses` | `fund_house` | `*:1` (Single) |
| `fact_nav_history` | `amfi_code` | `dim_funds` | `amfi_code` | `*:1` (Single) |
| `fact_nav_history` | `date` | `dim_date` | `date` | `*:1` (Single) |
| `fact_aum_by_fund_house` | `fund_house` | `dim_fund_houses` | `fund_house` | `*:1` (Single) |
| `fact_aum_by_fund_house` | `date` | `dim_date` | `date` | `*:1` (Single) |
| `fact_monthly_sip_inflows` | `month` | `dim_months` | `month` | `*:1` (Single) |
| `fact_category_inflows` | `month` | `dim_months` | `month` | `*:1` (Single) |
| `fact_industry_folio_count` | `month` | `dim_months` | `month` | `*:1` (Single) |
| `fact_scheme_performance` | `amfi_code` | `dim_funds` | `amfi_code` | `1:1` (Single) |
| `fact_investor_transactions` | `amfi_code` | `dim_funds` | `amfi_code` | `*:1` (Single) |
| `fact_investor_transactions` | `investor_id` | `dim_investors` | `investor_id` | `*:1` (Single) |
| `fact_investor_transactions` | `transaction_date` | `dim_date` | `date` | `*:1` (Single) |
| `fact_portfolio_holdings` | `amfi_code` | `dim_funds` | `amfi_code` | `*:1` (Single) |
| `agg_fund_scorecard_risk` | `Scheme Code` | `dim_funds` | `amfi_code` | `1:1` (Single) |
| `agg_sip_continuity` | `Investor ID` | `dim_investors` | `investor_id` | `1:1` (Single) |
| `agg_sector_hhi` | `AMFI Code` | `dim_funds` | `amfi_code` | `1:1` (Single) |

*Note:* Mark `dim_date` as the **Date Table** using `dim_date[date]`. Also ensure AMC-level AUM (`[Total AMC AUM (Crore)]`, SBI ₹12.50 lakh crore) is never confused with tracked 40-scheme AUM (`[Total Scheme AUM (Crore)]`).

---

## 4. Visual Theme & Page-by-Page Blueprint

### Recommended Financial Palette
- **Primary Navy:** `#0F2744` | **Accent Teal:** `#0D9488` | **Amber Highlight:** `#D97706` | **Positive Green:** `#16A34A` | **Negative Red:** `#DC2626` | **Surface Canvas:** `#F8FAFC`
- **Typography:** `Segoe UI` (KPI Values: `26pt Bold`, Titles: `13pt Semibold`, Axis Labels: `10pt`)

### Page 1 — Executive Overview
- **Mandatory Slicers (Top Bar):** `dim_date[year]` (Dropdown/Between), `dim_fund_houses[fund_house]`, `dim_funds[category]`
- **KPI Cards (Row 1):** `[Total AMC AUM (Lakh Crore)]`, `[Total SIP Inflows (Crore)]`, `[Latest Total Industry Folios (Crore)]`, `[Total Schemes]` (`40`)
- **Visuals:**
  - *Line Chart:* `fact_aum_by_fund_house` AUM trajectory by Year & Fund House (`[Total AMC AUM (Crore)]`)
  - *Clustered Bar Chart:* Latest AMC AUM Comparison (`dim_fund_houses[fund_house]` vs `[Total AMC AUM (Crore)]` + `[Fund House AUM Share (%)]`)
  - *Donut Chart:* Scheme Count Distribution (`dim_funds[category]` / `sub_category`)

### Page 2 — Fund Performance
- **Mandatory Slicers:** `dim_date[date]` (Between slider), `dim_funds[scheme_name]`, `dim_funds[category]`, `fact_scheme_performance[risk_grade]`
- **KPI Cards:** `[Avg 1Y CAGR (%)]`, `[Avg 3Y CAGR (Calendar %)]`, `[Avg 3Y CAGR (252d Trading %)]`, `[Avg Sharpe Ratio]`, `[Worst Maximum Drawdown]`
- **Visuals:**
  - *Line Chart:* `[Normalized NAV (Base 100)]` across selected schemes over `dim_date[date]`
  - *Grouped Bar / Scatter:* `1Y` vs `3Y CAGR` (`5Y CAGR` labeled unavailable `< 5Y`) & `Sharpe` vs `Sortino` by scheme
  - *Scatter Plot:* `[Avg Portfolio Beta (vs Nifty 100)]` (X) vs `[Avg CAPM Jensen Alpha (Rf=6.5%)]` (Y)
  - *Performance Matrix:* Top 10 & Bottom 10 funds with `Rank`, `1Y/3Y CAGR`, `Sharpe`, `Beta`, `Max Drawdown`, and `Composite Score`

### Page 3 — Investor Analytics
- **Mandatory Slicers:** Cohort Year (`agg_investor_cohorts[Cohort Year]` / `dim_date[year]`), `dim_investors[city_tier]`, `dim_investors[gender]`
- **KPI Cards:** `[Unique Active Investors]` (`5,000`), `[Gross Investor Purchases (INR)]`, `[Avg SIP Ticket Size (INR)]`, `[SIP Continuity Rate (%)]` (`2.20%`)
- **Visuals:**
  - *Line & Column Chart:* Industry monthly SIP inflows vs New SIP Accounts (`fact_monthly_sip_inflows`)
  - *Bar / Donut Charts:* Investor Age Group & Gender distributions (`dim_investors[age_group]`, `gender`)
  - *Filled/Clustered Bar Chart:* Top States by `[Total SIP Inflow Investor Tx (INR)]` & T30 vs B30 city-tier pie (`[T30 SIP Share (%)]`)
  - *Comparison Matrix:* Cohort `2024` vs `2025` (`agg_investor_cohorts`) + SIP Continuity Breakdown (`Regular` vs `At-Risk`, `>= 6` SIP rule)

### Page 4 — Risk & Advanced Analytics
- **Mandatory Slicers:** `fact_scheme_performance[risk_grade]`, `dim_funds[category]`, `dim_funds[sub_category]`
- **KPI Cards:** `[Avg VaR 95% Daily Loss (%)]`, `[Avg CVaR 95% Daily Loss (%)]`, `[Avg Equity Sector HHI (0-10000)]`, `[Composite Fund Score (0-100)]`
- **Visuals:**
  - *Clustered Bar Chart:* Scheme VaR 95% vs CVaR 95% Positive Loss sorted descending
  - *Box / Column Summary:* Risk Grade comparison (`Low`, `Moderate`, `Moderately High`, `High`, `Very High`)
  - *Line Chart:* 90-Day Rolling Sharpe trends across 5 representative schemes (imported from `rolling_sharpe_series.csv` generated by `prepare_powerbi_data.py`)
  - *Horizontal Bar Chart:* Equity Fund Sector HHI (`0–10,000` scale) colored by `Concentration Classification`
  - *Table Visual:* Composite Fund Scorecard + Rule-Based Recommender filter view (`Low` / `Moderate` / `High` Top 3 per grade)

### Page Navigation
Add **Page Navigator** (`Insert -> Buttons -> Navigator -> Page navigator`) anchored cleanly in the top header ribbon across all 4 pages, then save the built workbook as `dashboard/bluestock_mf.pbix` and export all 4 page screenshots into `reports/dashboard_screenshots/`.
