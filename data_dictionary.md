# Bluestock Mutual Fund Analytics — Data Dictionary

This document describes the canonical raw CSV datasets (`data/raw/`), cleaned datasets (`data/processed/`), quarantined records (`data/rejected/`), and SQLite star schema tables (`data/db/bluestock_mf.db`).

---

## 1. Source & Processed CSV Datasets (10 Core + Live NAV Audit)

| # | Raw CSV (`data/raw/`) | Cleaned CSV (`data/processed/`) | Target DB Table(s) | Grain |
|---|---|---|---|---|
| 1 | `01_fund_master.csv` | `01_fund_master_clean.csv` | `dim_funds`, `dim_fund_houses` | 1 row per scheme (`amfi_code`) |
| 2 | `02_nav_history.csv` | `02_nav_history_clean.csv` | `fact_nav_history`, `dim_date` | 1 row per `(amfi_code, date)` |
| 3 | `03_aum_by_fund_house.csv` | `03_aum_by_fund_house_clean.csv` | `fact_aum_by_fund_house` | 1 row per `(date, fund_house)` |
| 4 | `04_monthly_sip_inflows.csv` | `04_monthly_sip_inflows_clean.csv` | `fact_monthly_sip_inflows`, `dim_months` | 1 row per `month` (`YYYY-MM`) |
| 5 | `05_category_inflows.csv` | `05_category_inflows_clean.csv` | `fact_category_inflows` | 1 row per `(month, category)` |
| 6 | `06_industry_folio_count.csv` | `06_industry_folio_count_clean.csv` | `fact_industry_folio_count` | 1 row per `month` (`YYYY-MM`) |
| 7 | `07_scheme_performance.csv` | `07_scheme_performance_clean.csv` | `fact_scheme_performance` | 1 row per `amfi_code` |
| 8 | `08_investor_transactions.csv` | `08_investor_transactions_clean.csv` | `dim_investors`, `fact_investor_transactions` | 1 row per transaction |
| 9 | `09_portfolio_holdings.csv` | `09_portfolio_holdings_clean.csv` | `fact_portfolio_holdings` | 1 row per `(amfi_code, stock_symbol, portfolio_date)` |
| 10 | `10_benchmark_indices.csv` | `10_benchmark_indices_clean.csv` | `fact_benchmark_indices` | 1 row per `(date, index_name)` |

### Day 1 Live MFAPI Datasets (Preserved Separately)
- `data/raw/live_nav_<amfi_code>_raw.csv` & `data/processed/live_nav_<amfi_code>_clean.csv` (6 target schemes: `118632`, `119092`, `119551`, `120503`, `120841`, `125497`).
- `data/processed/amfi_code_validation.csv`: Cross-validation log comparing static `01_fund_master.csv`, `02_nav_history.csv`, and live MFAPI metadata.
- **Data Integrity Limitation:** All 6 live-fetched AMFI codes exhibit scheme or plan mismatches vs. static `01_fund_master.csv` (`5 SCHEME_MISMATCH`, `1 PLAN_MISMATCH`). They are preserved in `data/processed/` and excluded from `fact_nav_history` to prevent invalid joins.
- `data/rejected/live_nav_rejected.csv`: Captures quarantined live NAV anomalies (specifically `scheme_code=120503`, `date=2013-04-07`, `nav=0.0`).

---

## 2. SQLite Star Schema (`data/db/bluestock_mf.db`)

### Dimension Tables

#### `dim_fund_houses`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `fund_house` | TEXT | PRIMARY KEY | Asset Management Company (AMC) name (10 AMCs) |

#### `dim_funds`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `amfi_code` | INTEGER | PRIMARY KEY | Unique 6-digit AMFI scheme code (40 schemes) |
| `fund_house` | TEXT | NOT NULL, FK -> `dim_fund_houses` | AMC offering the scheme |
| `scheme_name` | TEXT | NOT NULL | Full mutual fund scheme name with plan & option |
| `category` | TEXT | NOT NULL, CHECK IN (`Equity`, `Debt`, `Hybrid`, `Other`) | Broad asset class |
| `sub_category` | TEXT | NOT NULL | SEBI sub-category (`Large Cap`, `Mid Cap`, `Small Cap`, `Liquid`, `Gilt`, etc.) |
| `plan` | TEXT | NOT NULL, CHECK IN (`Regular`, `Direct`) | Distribution plan |
| `launch_date` | TEXT | NOT NULL | Scheme inception date (`YYYY-MM-DD`) |
| `benchmark` | TEXT | NOT NULL | Assigned benchmark index name (e.g., `NIFTY 100 TRI`) |
| `expense_ratio_pct` | REAL | NOT NULL, CHECK (`0.1..2.5`) | Annual Total Expense Ratio (%) |
| `exit_load_pct` | REAL | NOT NULL, CHECK (`>= 0`) | Exit load percentage |
| `min_sip_amount` | INTEGER | NOT NULL, CHECK (`> 0`) | Minimum SIP amount (INR) |
| `min_lumpsum_amount` | INTEGER | NOT NULL, CHECK (`> 0`) | Minimum lumpsum investment (INR) |
| `fund_manager` | TEXT | NOT NULL | Primary fund manager name |
| `risk_category` | TEXT | NOT NULL | SEBI Riskometer label (`Low`..`Very High`) |
| `sebi_category_code` | TEXT | NOT NULL | Internal SEBI category code (`EC01`, `DC01`, etc.) |

#### `dim_investors`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `investor_id` | TEXT | PRIMARY KEY | Unique investor identifier (`INV000001`..`INV005000`) |
| `state` | TEXT | NOT NULL | Investor state |
| `city` | TEXT | NOT NULL | Investor city |
| `city_tier` | TEXT | NOT NULL, CHECK IN (`T30`, `B30`) | Top 30 vs Beyond 30 cities classification |
| `age_group` | TEXT | NOT NULL | Age bracket (`18-25`, `26-35`, `36-45`, `46-55`, `56+`) |
| `gender` | TEXT | NOT NULL | Investor gender (`Male`, `Female`) |
| `annual_income_lakh` | REAL | NOT NULL, CHECK (`> 0`) | Reported annual income (INR Lakhs) |

*Note:* `kyc_status` varies across transactions over time for 1,974 investors, so it is stored at transaction grain in `fact_investor_transactions` rather than in `dim_investors`. Also, `Gurugram` appears under both `Delhi` (NCR) and `Haryana` in the source transactions.

#### `dim_date`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `date` | TEXT | PRIMARY KEY | Calendar date (`YYYY-MM-DD`) spanning all date-keyed facts |
| `year` | INTEGER | NOT NULL | Calendar year |
| `month` | INTEGER | NOT NULL, CHECK (`1..12`) | Month number |
| `day` | INTEGER | NOT NULL, CHECK (`1..31`) | Day of month |
| `quarter` | INTEGER | NOT NULL, CHECK (`1..4`) | Calendar quarter |
| `month_key` | TEXT | NOT NULL | `YYYY-MM` period key |
| `day_of_week` | TEXT | NOT NULL | Weekday name |
| `is_weekend` | INTEGER | NOT NULL, CHECK (`0..1`) | Weekend flag (`1` for Saturday/Sunday) |

#### `dim_months`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `month` | TEXT | PRIMARY KEY | Month identifier (`YYYY-MM`) |
| `year` | INTEGER | NOT NULL | Calendar year |
| `month_num` | INTEGER | NOT NULL, CHECK (`1..12`) | Month number |
| `quarter` | TEXT | NOT NULL | Quarter label (`Q1`..`Q4`) |
| `indian_fy` | TEXT | NOT NULL | Indian fiscal year (`FY2024-25`, etc.) |

---

### Fact Tables

#### `fact_nav_history`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `amfi_code` | INTEGER | PK (composite), FK -> `dim_funds` | AMFI scheme identifier |
| `date` | TEXT | PK (composite), FK -> `dim_date` | Trading date (`2022-01-03` to `2026-05-29`) |
| `nav` | REAL | NOT NULL, CHECK (`> 0`) | Net Asset Value per unit (INR) |

#### `fact_aum_by_fund_house`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `date` | TEXT | PK (composite), FK -> `dim_date` | Reporting snapshot date |
| `fund_house` | TEXT | PK (composite), FK -> `dim_fund_houses` | AMC name |
| `aum_lakh_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Assets Under Management (INR Lakh Crore) |
| `aum_crore` | INTEGER | NOT NULL, CHECK (`>= 0`) | Assets Under Management (INR Crore) |
| `num_schemes` | INTEGER | NOT NULL, CHECK (`> 0`) | Active schemes offered by AMC |

#### `fact_monthly_sip_inflows`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `month` | TEXT | PRIMARY KEY, FK -> `dim_months` | Month (`2022-01` to `2025-12`) |
| `sip_inflow_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Total industry monthly SIP inflow (INR Crore) |
| `active_sip_accounts_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Active SIP accounts (Crores) |
| `new_sip_accounts_lakh` | REAL | NOT NULL, CHECK (`>= 0`) | Newly registered SIP accounts (Lakhs); spike of `46.00` in `2025-04` preserved |
| `sip_aum_lakh_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Total SIP AUM (INR Lakh Crore) |
| `yoy_growth_pct` | REAL | NULLABLE | Year-over-Year inflow growth % (`NULL` for 2022 due to missing 2021 baseline) |

#### `fact_category_inflows`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `month` | TEXT | PK (composite), FK -> `dim_months` | Month (`2024-04` to `2025-03`) |
| `category` | TEXT | PK (composite) | Industry fund category (12 AMFI categories including `Hybrid`, `Sectoral/Thematic`) |
| `net_inflow_crore` | REAL | NOT NULL | Monthly net inflow (INR Crore) |

#### `fact_industry_folio_count`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `month` | TEXT | PRIMARY KEY, FK -> `dim_months` | Reporting month (`2022-01` to `2025-12`, 21 snapshots) |
| `total_folios_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Total folios (Crores; ±0.01 rounding diff vs component sum in 11/21 rows) |
| `equity_folios_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Equity folios (Crores) |
| `debt_folios_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Debt folios (Crores) |
| `hybrid_folios_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Hybrid folios (Crores) |
| `others_folios_crore` | REAL | NOT NULL, CHECK (`>= 0`) | Other/ETF/Solution folios (Crores) |

#### `fact_scheme_performance`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `amfi_code` | INTEGER | PRIMARY KEY, FK -> `dim_funds` | AMFI scheme identifier |
| `sub_category` | TEXT | NOT NULL | Sub-category (mapped from raw `07_scheme_performance.category`) |
| `return_1yr_pct` | REAL | NOT NULL | 1-year trailing annualized return (%) |
| `return_3yr_pct` | REAL | NOT NULL | 3-year trailing annualized return (%) |
| `return_5yr_pct` | REAL | NOT NULL | 5-year trailing annualized return (%) |
| `benchmark_3yr_pct` | REAL | NOT NULL | 3-year benchmark annualized return (%) |
| `alpha` | REAL | NOT NULL | Jensen's Alpha |
| `beta` | REAL | NOT NULL | Portfolio Beta |
| `sharpe_ratio` | REAL | NOT NULL | Risk-adjusted Sharpe ratio |
| `sortino_ratio` | REAL | NOT NULL | Downside-risk Sortino ratio |
| `std_dev_ann_pct` | REAL | NOT NULL, CHECK (`> 0`) | Annualized standard deviation (%) |
| `max_drawdown_pct` | REAL | NOT NULL, CHECK (`<= 0`) | Maximum historical drawdown (%) |
| `aum_crore` | INTEGER | NOT NULL, CHECK (`> 0`) | Scheme AUM (INR Crore) |
| `expense_ratio_pct` | REAL | NOT NULL, CHECK (`0.1..2.5`) | Expense ratio (%) |
| `morningstar_rating` | INTEGER | NOT NULL, CHECK (`1..5`) | Rating (1–5 stars) |
| `risk_grade` | TEXT | NOT NULL | Riskometer classification |

#### `fact_investor_transactions`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `transaction_id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Surrogate transaction key |
| `investor_id` | TEXT | NOT NULL, FK -> `dim_investors` | Investor ID |
| `transaction_date` | TEXT | NOT NULL, FK -> `dim_date` | Transaction date (`2024-01-01` to `2025-05-30`) |
| `amfi_code` | INTEGER | NOT NULL, FK -> `dim_funds` | Scheme code |
| `transaction_type` | TEXT | NOT NULL, CHECK IN (`SIP`, `Lumpsum`, `Redemption`) | Transaction classification |
| `amount_inr` | REAL | NOT NULL, CHECK (`> 0`) | Transaction amount in INR (880 SIP rows in `400..499` INR fall below `min_sip_amount=500`; preserved with warning) |
| `payment_mode` | TEXT | NOT NULL | `UPI`, `Net Banking`, `Mandate`, `Cheque` |
| `kyc_status` | TEXT | NOT NULL, CHECK IN (`Verified`, `Pending`) | KYC verification state at transaction time |

#### `fact_portfolio_holdings`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `holding_id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Surrogate holding key |
| `amfi_code` | INTEGER | NOT NULL, FK -> `dim_funds` | Equity scheme code (34 schemes; 6 debt schemes have no equity holdings) |
| `stock_symbol` | TEXT | NOT NULL | NSE/BSE ticker symbol |
| `stock_name` | TEXT | NOT NULL | Company name |
| `sector` | TEXT | NOT NULL | Sector classification |
| `weight_pct` | REAL | NOT NULL, CHECK (`0 < w <= 100`) | Portfolio weight percentage |
| `market_value_cr` | REAL | NOT NULL, CHECK (`> 0`) | Holding value (INR Crore) |
| `current_price_inr` | REAL | NOT NULL, CHECK (`> 0`) | Reference stock price (INR) |
| `portfolio_date` | TEXT | NOT NULL, FK -> `dim_date` | Disclosure date (`2025-12-31`) |

#### `fact_benchmark_indices`
| Column | Type | Constraints | Description |
|---|---|---|---|
| `date` | TEXT | PK (composite), FK -> `dim_date` | Trading date (`2022-01-03` to `2026-05-29`) |
| `index_name` | TEXT | PK (composite) | Benchmark code (`NIFTY50`, `NIFTY100`, `NIFTY_MIDCAP150`, `BSE_SMALLCAP`, `NIFTY500`, `CRISIL_LIQUID`, `CRISIL_GILT`) |
| `close_value` | REAL | NOT NULL, CHECK (`> 0`) | Index closing level |

*Note on Benchmark Coverage:* 3 schemes in `dim_funds` reference benchmarks (`CRISIL Short Term Bond Index`, `NIFTY Midcap 50 TRI`, `NIFTY Large Midcap 250 TRI`) not included in the 7 series of `10_benchmark_indices.csv`; Query 5 evaluates the 37 schemes with exact benchmark matches.
