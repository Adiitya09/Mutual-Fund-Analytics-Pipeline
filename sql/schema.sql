-- ============================================================================
-- Bluestock Mutual Fund Analytics - SQLite Star Schema DDL
-- ============================================================================
PRAGMA foreign_keys = ON;

-- Drop views first so table recreation is cleanly idempotent
DROP VIEW IF EXISTS vw_scheme_summary;
DROP VIEW IF EXISTS vw_investor_flow_summary;
DROP VIEW IF EXISTS vw_fund_house_aum_share;

-- Drop fact tables before dimension tables to respect foreign key order
DROP TABLE IF EXISTS fact_benchmark_indices;
DROP TABLE IF EXISTS fact_portfolio_holdings;
DROP TABLE IF EXISTS fact_investor_transactions;
DROP TABLE IF EXISTS fact_scheme_performance;
DROP TABLE IF EXISTS fact_industry_folio_count;
DROP TABLE IF EXISTS fact_category_inflows;
DROP TABLE IF EXISTS fact_monthly_sip_inflows;
DROP TABLE IF EXISTS fact_aum_by_fund_house;
DROP TABLE IF EXISTS fact_nav_history;

DROP TABLE IF EXISTS dim_funds;
DROP TABLE IF EXISTS dim_fund_houses;
DROP TABLE IF EXISTS dim_investors;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_months;

-- ============================================================================
-- DIMENSION TABLES
-- ============================================================================

CREATE TABLE dim_fund_houses (
    fund_house TEXT PRIMARY KEY
);

CREATE TABLE dim_funds (
    amfi_code           INTEGER PRIMARY KEY,
    fund_house          TEXT NOT NULL REFERENCES dim_fund_houses(fund_house),
    scheme_name         TEXT NOT NULL,
    category            TEXT NOT NULL CHECK (category IN ('Equity', 'Debt', 'Hybrid', 'Other')),
    sub_category        TEXT NOT NULL,
    plan                TEXT NOT NULL CHECK (plan IN ('Regular', 'Direct')),
    launch_date         TEXT NOT NULL,
    benchmark           TEXT NOT NULL,
    expense_ratio_pct   REAL NOT NULL CHECK (expense_ratio_pct >= 0.1 AND expense_ratio_pct <= 2.5),
    exit_load_pct       REAL NOT NULL CHECK (exit_load_pct >= 0),
    min_sip_amount      INTEGER NOT NULL CHECK (min_sip_amount > 0),
    min_lumpsum_amount  INTEGER NOT NULL CHECK (min_lumpsum_amount > 0),
    fund_manager        TEXT NOT NULL,
    risk_category       TEXT NOT NULL,
    sebi_category_code  TEXT NOT NULL
);

CREATE TABLE dim_investors (
    investor_id         TEXT PRIMARY KEY,
    state               TEXT NOT NULL,
    city                TEXT NOT NULL,
    city_tier           TEXT NOT NULL CHECK (city_tier IN ('T30', 'B30')),
    age_group           TEXT NOT NULL,
    gender              TEXT NOT NULL,
    annual_income_lakh  REAL NOT NULL CHECK (annual_income_lakh > 0)
);

CREATE TABLE dim_date (
    date        TEXT PRIMARY KEY,
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    day         INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    quarter     INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month_key   TEXT NOT NULL,
    day_of_week TEXT NOT NULL,
    is_weekend  INTEGER NOT NULL CHECK (is_weekend IN (0, 1))
);

CREATE TABLE dim_months (
    month       TEXT PRIMARY KEY,
    year        INTEGER NOT NULL,
    month_num   INTEGER NOT NULL CHECK (month_num BETWEEN 1 AND 12),
    quarter     TEXT NOT NULL,
    indian_fy   TEXT NOT NULL
);

-- ============================================================================
-- FACT TABLES
-- ============================================================================

CREATE TABLE fact_nav_history (
    amfi_code   INTEGER NOT NULL REFERENCES dim_funds(amfi_code),
    date        TEXT NOT NULL REFERENCES dim_date(date),
    nav         REAL NOT NULL CHECK (nav > 0),
    PRIMARY KEY (amfi_code, date)
);

CREATE TABLE fact_aum_by_fund_house (
    date            TEXT NOT NULL REFERENCES dim_date(date),
    fund_house      TEXT NOT NULL REFERENCES dim_fund_houses(fund_house),
    aum_lakh_crore  REAL NOT NULL CHECK (aum_lakh_crore >= 0),
    aum_crore       INTEGER NOT NULL CHECK (aum_crore >= 0),
    num_schemes     INTEGER NOT NULL CHECK (num_schemes > 0),
    PRIMARY KEY (date, fund_house)
);

CREATE TABLE fact_monthly_sip_inflows (
    month                       TEXT PRIMARY KEY REFERENCES dim_months(month),
    sip_inflow_crore            REAL NOT NULL CHECK (sip_inflow_crore >= 0),
    active_sip_accounts_crore   REAL NOT NULL CHECK (active_sip_accounts_crore >= 0),
    new_sip_accounts_lakh       REAL NOT NULL CHECK (new_sip_accounts_lakh >= 0),
    sip_aum_lakh_crore          REAL NOT NULL CHECK (sip_aum_lakh_crore >= 0),
    yoy_growth_pct              REAL
);

CREATE TABLE fact_category_inflows (
    month               TEXT NOT NULL REFERENCES dim_months(month),
    category            TEXT NOT NULL,
    net_inflow_crore    REAL NOT NULL,
    PRIMARY KEY (month, category)
);

CREATE TABLE fact_industry_folio_count (
    month               TEXT PRIMARY KEY REFERENCES dim_months(month),
    total_folios_crore  REAL NOT NULL CHECK (total_folios_crore >= 0),
    equity_folios_crore REAL NOT NULL CHECK (equity_folios_crore >= 0),
    debt_folios_crore   REAL NOT NULL CHECK (debt_folios_crore >= 0),
    hybrid_folios_crore REAL NOT NULL CHECK (hybrid_folios_crore >= 0),
    others_folios_crore REAL NOT NULL CHECK (others_folios_crore >= 0)
);

CREATE TABLE fact_scheme_performance (
    amfi_code           INTEGER PRIMARY KEY REFERENCES dim_funds(amfi_code),
    sub_category        TEXT NOT NULL,
    return_1yr_pct      REAL NOT NULL,
    return_3yr_pct      REAL NOT NULL,
    return_5yr_pct      REAL NOT NULL,
    benchmark_3yr_pct   REAL NOT NULL,
    alpha               REAL NOT NULL,
    beta                REAL NOT NULL,
    sharpe_ratio        REAL NOT NULL,
    sortino_ratio       REAL NOT NULL,
    std_dev_ann_pct     REAL NOT NULL CHECK (std_dev_ann_pct > 0),
    max_drawdown_pct    REAL NOT NULL CHECK (max_drawdown_pct <= 0),
    aum_crore           INTEGER NOT NULL CHECK (aum_crore > 0),
    expense_ratio_pct   REAL NOT NULL CHECK (expense_ratio_pct >= 0.1 AND expense_ratio_pct <= 2.5),
    morningstar_rating  INTEGER NOT NULL CHECK (morningstar_rating BETWEEN 1 AND 5),
    risk_grade          TEXT NOT NULL
);

CREATE TABLE fact_investor_transactions (
    transaction_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    investor_id         TEXT NOT NULL REFERENCES dim_investors(investor_id),
    transaction_date    TEXT NOT NULL REFERENCES dim_date(date),
    amfi_code           INTEGER NOT NULL REFERENCES dim_funds(amfi_code),
    transaction_type    TEXT NOT NULL CHECK (transaction_type IN ('SIP', 'Lumpsum', 'Redemption')),
    amount_inr          REAL NOT NULL CHECK (amount_inr > 0),
    payment_mode        TEXT NOT NULL,
    kyc_status          TEXT NOT NULL CHECK (kyc_status IN ('Verified', 'Pending'))
);

CREATE TABLE fact_portfolio_holdings (
    holding_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    amfi_code           INTEGER NOT NULL REFERENCES dim_funds(amfi_code),
    stock_symbol        TEXT NOT NULL,
    stock_name          TEXT NOT NULL,
    sector              TEXT NOT NULL,
    weight_pct          REAL NOT NULL CHECK (weight_pct > 0 AND weight_pct <= 100),
    market_value_cr     REAL NOT NULL CHECK (market_value_cr > 0),
    current_price_inr   REAL NOT NULL CHECK (current_price_inr > 0),
    portfolio_date      TEXT NOT NULL REFERENCES dim_date(date),
    UNIQUE (amfi_code, stock_symbol, portfolio_date)
);

CREATE TABLE fact_benchmark_indices (
    date        TEXT NOT NULL REFERENCES dim_date(date),
    index_name  TEXT NOT NULL,
    close_value REAL NOT NULL CHECK (close_value > 0),
    PRIMARY KEY (date, index_name)
);

-- ============================================================================
-- INDEXES FOR ANALYTICAL PERFORMANCE
-- ============================================================================

CREATE INDEX idx_funds_house_cat ON dim_funds(fund_house, category, sub_category);
CREATE INDEX idx_nav_date ON fact_nav_history(date);
CREATE INDEX idx_tx_date ON fact_investor_transactions(transaction_date);
CREATE INDEX idx_tx_investor ON fact_investor_transactions(investor_id);
CREATE INDEX idx_tx_amfi ON fact_investor_transactions(amfi_code);
CREATE INDEX idx_holdings_sector ON fact_portfolio_holdings(sector);
CREATE INDEX idx_bmk_index ON fact_benchmark_indices(index_name);

-- ============================================================================
-- ANALYTICAL VIEWS
-- ============================================================================

-- Analytical View: Fund House AUM Market Share Over Reporting Periods
CREATE VIEW IF NOT EXISTS vw_fund_house_aum_share AS
SELECT
    a.date,
    a.fund_house,
    a.aum_crore,
    a.aum_lakh_crore,
    a.num_schemes,
    ROUND(
        100.0 * a.aum_crore / SUM(a.aum_crore) OVER (PARTITION BY a.date),
        2
    ) AS market_share_pct
FROM fact_aum_by_fund_house a;

-- Analytical View: Investor Flows by Geography, Tier & Demographics
CREATE VIEW IF NOT EXISTS vw_investor_flow_summary AS
SELECT
    i.state,
    i.city_tier,
    i.age_group,
    f.category AS fund_category,
    t.transaction_type,
    COUNT(*) AS tx_count,
    COUNT(DISTINCT t.investor_id) AS unique_investors,
    ROUND(SUM(t.amount_inr), 2) AS total_amount_inr,
    ROUND(AVG(t.amount_inr), 2) AS avg_ticket_inr
FROM fact_investor_transactions t
INNER JOIN dim_investors i ON t.investor_id = i.investor_id
INNER JOIN dim_funds f ON t.amfi_code = f.amfi_code
GROUP BY i.state, i.city_tier, i.age_group, f.category, t.transaction_type;

-- Analytical View: Scheme Performance, Latest NAV & Transaction Summary
CREATE VIEW IF NOT EXISTS vw_scheme_summary AS
WITH latest_nav AS (
    SELECT
        nh.amfi_code,
        nh.date AS latest_nav_date,
        nh.nav AS latest_nav
    FROM fact_nav_history nh
    INNER JOIN (
        SELECT amfi_code, MAX(date) AS max_date
        FROM fact_nav_history
        GROUP BY amfi_code
    ) m ON nh.amfi_code = m.amfi_code AND nh.date = m.max_date
),
tx_agg AS (
    SELECT
        amfi_code,
        COUNT(*) AS total_transactions,
        COUNT(DISTINCT investor_id) AS unique_investors,
        ROUND(SUM(CASE WHEN transaction_type IN ('SIP', 'Lumpsum') THEN amount_inr ELSE 0 END), 2) AS gross_inflow_inr,
        ROUND(SUM(CASE WHEN transaction_type = 'Redemption' THEN amount_inr ELSE 0 END), 2) AS redemption_inr
    FROM fact_investor_transactions
    GROUP BY amfi_code
)
SELECT
    f.amfi_code,
    f.scheme_name,
    f.fund_house,
    f.category,
    f.sub_category,
    f.plan,
    f.risk_category,
    f.expense_ratio_pct,
    p.aum_crore,
    p.return_1yr_pct,
    p.return_3yr_pct,
    p.return_5yr_pct,
    p.alpha,
    p.sharpe_ratio,
    p.morningstar_rating,
    ln.latest_nav_date,
    ln.latest_nav,
    COALESCE(t.total_transactions, 0) AS total_transactions,
    COALESCE(t.unique_investors, 0) AS unique_investors,
    ROUND(COALESCE(t.gross_inflow_inr, 0) - COALESCE(t.redemption_inr, 0), 2) AS net_investor_flow_inr
FROM dim_funds f
LEFT JOIN fact_scheme_performance p ON f.amfi_code = p.amfi_code
LEFT JOIN latest_nav ln ON f.amfi_code = ln.amfi_code
LEFT JOIN tx_agg t ON f.amfi_code = t.amfi_code;
