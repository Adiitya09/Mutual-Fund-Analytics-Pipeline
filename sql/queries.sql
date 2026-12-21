-- ============================================================================
-- Bluestock Mutual Fund Analytics - 10 Analytical SQL Queries (SQLite)
-- ============================================================================

-- Query 1: Top 5 Funds by AUM with Risk-Adjusted Performance Metrics
SELECT
    f.amfi_code,
    f.scheme_name,
    f.fund_house,
    f.category,
    f.sub_category,
    f.plan,
    p.aum_crore,
    f.expense_ratio_pct,
    p.return_1yr_pct,
    p.return_3yr_pct,
    p.return_5yr_pct,
    p.alpha,
    p.sharpe_ratio,
    p.morningstar_rating
FROM dim_funds f
INNER JOIN fact_scheme_performance p ON f.amfi_code = p.amfi_code
ORDER BY p.aum_crore DESC
LIMIT 5;

-- Query 2: Funds with Expense Ratio Below 1%
SELECT
    f.amfi_code,
    f.scheme_name,
    f.fund_house,
    f.category,
    f.sub_category,
    f.plan,
    f.expense_ratio_pct,
    p.return_1yr_pct,
    p.return_3yr_pct,
    p.return_5yr_pct,
    p.sharpe_ratio,
    p.aum_crore
FROM dim_funds f
INNER JOIN fact_scheme_performance p ON f.amfi_code = p.amfi_code
WHERE f.expense_ratio_pct < 1.0
ORDER BY f.expense_ratio_pct ASC, p.return_3yr_pct DESC;

-- Query 3: Fund House AUM Growth and Market Share Evolution (2022 vs. 2025)
WITH bounds AS (
    SELECT MIN(date) AS start_date, MAX(date) AS end_date
    FROM fact_aum_by_fund_house
),
shares AS (
    SELECT
        a.date,
        a.fund_house,
        a.aum_crore,
        a.num_schemes,
        ROUND(100.0 * a.aum_crore / SUM(a.aum_crore) OVER (PARTITION BY a.date), 2) AS market_share_pct
    FROM fact_aum_by_fund_house a
)
SELECT
    fh.fund_house,
    s_start.aum_crore AS start_aum_crore,
    s_start.market_share_pct AS start_share_pct,
    s_end.aum_crore AS latest_aum_crore,
    s_end.market_share_pct AS latest_share_pct,
    s_end.num_schemes AS latest_num_schemes,
    (s_end.aum_crore - s_start.aum_crore) AS aum_change_crore,
    ROUND(100.0 * (s_end.aum_crore - s_start.aum_crore) / NULLIF(s_start.aum_crore, 0), 2) AS aum_growth_pct
FROM dim_fund_houses fh
CROSS JOIN bounds b
INNER JOIN shares s_start ON fh.fund_house = s_start.fund_house AND s_start.date = b.start_date
INNER JOIN shares s_end ON fh.fund_house = s_end.fund_house AND s_end.date = b.end_date
ORDER BY latest_aum_crore DESC;

-- Query 4: Average NAV per Month by Scheme and Category
SELECT
    d.month_key AS month,
    f.amfi_code,
    f.scheme_name,
    f.category,
    f.sub_category,
    COUNT(*) AS trading_days,
    ROUND(AVG(n.nav), 4) AS avg_monthly_nav,
    ROUND(MIN(n.nav), 4) AS min_monthly_nav,
    ROUND(MAX(n.nav), 4) AS max_monthly_nav
FROM fact_nav_history n
INNER JOIN dim_funds f ON n.amfi_code = f.amfi_code
INNER JOIN dim_date d ON n.date = d.date
GROUP BY d.month_key, f.amfi_code, f.scheme_name, f.category, f.sub_category
ORDER BY d.month_key, f.amfi_code;

-- Query 5: Scheme Return vs. Matched Benchmark Index Outperformance
WITH scheme_bmk_map AS (
    SELECT
        amfi_code,
        scheme_name,
        sub_category,
        benchmark,
        CASE benchmark
            WHEN 'NIFTY 100 TRI' THEN 'NIFTY100'
            WHEN 'NIFTY 50 TRI' THEN 'NIFTY50'
            WHEN 'NIFTY Midcap 150 TRI' THEN 'NIFTY_MIDCAP150'
            WHEN 'BSE 250 SmallCap TRI' THEN 'BSE_SMALLCAP'
            WHEN 'NIFTY 500 TRI' THEN 'NIFTY500'
            WHEN 'CRISIL Liquid Fund AI Index' THEN 'CRISIL_LIQUID'
            WHEN 'CRISIL Dynamic Gilt Index' THEN 'CRISIL_GILT'
            ELSE NULL
        END AS index_name
    FROM dim_funds
),
date_span AS (
    SELECT MIN(date) AS min_date, MAX(date) AS max_date FROM fact_nav_history
),
scheme_ret AS (
    SELECT
        nh.amfi_code,
        100.0 * (n_end.nav - n_start.nav) / NULLIF(n_start.nav, 0) AS scheme_cum_return_pct
    FROM (SELECT DISTINCT amfi_code FROM fact_nav_history) nh
    CROSS JOIN date_span ds
    INNER JOIN fact_nav_history n_start ON nh.amfi_code = n_start.amfi_code AND n_start.date = ds.min_date
    INNER JOIN fact_nav_history n_end ON nh.amfi_code = n_end.amfi_code AND n_end.date = ds.max_date
),
bmk_ret AS (
    SELECT
        b_start.index_name,
        100.0 * (b_end.close_value - b_start.close_value) / NULLIF(b_start.close_value, 0) AS bmk_cum_return_pct
    FROM date_span ds
    INNER JOIN fact_benchmark_indices b_start ON b_start.date = ds.min_date
    INNER JOIN fact_benchmark_indices b_end ON b_end.date = ds.max_date AND b_end.index_name = b_start.index_name
)
SELECT
    m.amfi_code,
    m.scheme_name,
    m.sub_category,
    m.benchmark,
    b.index_name,
    ROUND(s.scheme_cum_return_pct, 2) AS scheme_cum_return_pct,
    ROUND(b.bmk_cum_return_pct, 2) AS benchmark_cum_return_pct,
    ROUND(s.scheme_cum_return_pct - b.bmk_cum_return_pct, 2) AS excess_return_pct
FROM scheme_bmk_map m
INNER JOIN scheme_ret s ON m.amfi_code = s.amfi_code
INNER JOIN bmk_ret b ON m.index_name = b.index_name
ORDER BY excess_return_pct DESC;

-- Query 6: Monthly SIP Inflows and Year-over-Year (YoY) Growth
SELECT
    s.month,
    dm.year,
    dm.indian_fy,
    s.sip_inflow_crore,
    s.active_sip_accounts_crore,
    s.new_sip_accounts_lakh,
    s.sip_aum_lakh_crore,
    ROUND(s.sip_inflow_crore / NULLIF(s.active_sip_accounts_crore, 0), 2) AS implied_avg_ticket_inr,
    s.yoy_growth_pct
FROM fact_monthly_sip_inflows s
INNER JOIN dim_months dm ON s.month = dm.month
ORDER BY s.month;

-- Query 7: Category-Wise Net Inflows and Ranking (FY 2024-25)
WITH cat_totals AS (
    SELECT
        ci.category,
        COUNT(*) AS months_covered,
        ROUND(SUM(ci.net_inflow_crore), 2) AS total_net_inflow_crore,
        ROUND(AVG(ci.net_inflow_crore), 2) AS avg_monthly_inflow_crore,
        ROUND(MIN(ci.net_inflow_crore), 2) AS min_monthly_inflow_crore,
        ROUND(MAX(ci.net_inflow_crore), 2) AS max_monthly_inflow_crore
    FROM fact_category_inflows ci
    GROUP BY ci.category
)
SELECT
    category,
    months_covered,
    total_net_inflow_crore,
    avg_monthly_inflow_crore,
    min_monthly_inflow_crore,
    max_monthly_inflow_crore,
    ROUND(100.0 * total_net_inflow_crore / SUM(total_net_inflow_crore) OVER (), 2) AS share_of_total_pct,
    RANK() OVER (ORDER BY total_net_inflow_crore DESC) AS inflow_rank
FROM cat_totals
ORDER BY inflow_rank;

-- Query 8: Investor Transactions, Net Flows and KYC Status by State
SELECT
    i.state,
    COUNT(DISTINCT t.investor_id) AS unique_investors,
    COUNT(*) AS total_transactions,
    SUM(CASE WHEN i.city_tier = 'T30' THEN 1 ELSE 0 END) AS t30_transactions,
    SUM(CASE WHEN i.city_tier = 'B30' THEN 1 ELSE 0 END) AS b30_transactions,
    ROUND(SUM(CASE WHEN t.transaction_type = 'SIP' THEN t.amount_inr ELSE 0 END), 2) AS sip_inflow_inr,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Lumpsum' THEN t.amount_inr ELSE 0 END), 2) AS lumpsum_inflow_inr,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Redemption' THEN t.amount_inr ELSE 0 END), 2) AS redemption_outflow_inr,
    ROUND(
        SUM(CASE WHEN t.transaction_type IN ('SIP', 'Lumpsum') THEN t.amount_inr ELSE -t.amount_inr END),
        2
    ) AS net_flow_inr,
    ROUND(100.0 * SUM(CASE WHEN t.kyc_status = 'Verified' THEN 1 ELSE 0 END) / COUNT(*), 2) AS kyc_verified_pct
FROM fact_investor_transactions t
INNER JOIN dim_investors i ON t.investor_id = i.investor_id
GROUP BY i.state
ORDER BY total_transactions DESC, net_flow_inr DESC;

-- Query 9: Investor Age Group & Payment Mode Investment Behavior
SELECT
    i.age_group,
    t.payment_mode,
    COUNT(*) AS tx_count,
    COUNT(DISTINCT t.investor_id) AS unique_investors,
    ROUND(AVG(i.annual_income_lakh), 2) AS avg_annual_income_lakh,
    ROUND(SUM(CASE WHEN t.transaction_type IN ('SIP', 'Lumpsum') THEN t.amount_inr ELSE 0 END), 2) AS gross_inflow_inr,
    ROUND(AVG(t.amount_inr), 2) AS avg_tx_amount_inr,
    ROUND(100.0 * SUM(CASE WHEN f.category = 'Equity' THEN t.amount_inr ELSE 0 END) / NULLIF(SUM(t.amount_inr), 0), 2) AS equity_volume_share_pct
FROM fact_investor_transactions t
INNER JOIN dim_investors i ON t.investor_id = i.investor_id
INNER JOIN dim_funds f ON t.amfi_code = f.amfi_code
GROUP BY i.age_group, t.payment_mode
ORDER BY i.age_group, gross_inflow_inr DESC;

-- Query 10: Equity Portfolio Sector Concentration & Industry Equity Folio Share Context
WITH latest_folios AS (
    SELECT
        month AS latest_folio_month,
        total_folios_crore,
        equity_folios_crore,
        ROUND(100.0 * equity_folios_crore / NULLIF(total_folios_crore, 0), 2) AS industry_equity_folio_share_pct
    FROM fact_industry_folio_count
    ORDER BY month DESC
    LIMIT 1
)
SELECT
    h.sector,
    COUNT(DISTINCT h.amfi_code) AS schemes_holding,
    COUNT(DISTINCT h.stock_symbol) AS unique_stocks,
    ROUND(SUM(h.market_value_cr), 2) AS total_market_value_cr,
    ROUND(AVG(h.weight_pct), 2) AS avg_holding_weight_pct,
    ROUND(MAX(h.weight_pct), 2) AS max_single_stock_weight_pct,
    lf.latest_folio_month,
    lf.industry_equity_folio_share_pct
FROM fact_portfolio_holdings h
INNER JOIN dim_funds f ON h.amfi_code = f.amfi_code
CROSS JOIN latest_folios lf
GROUP BY h.sector, lf.latest_folio_month, lf.industry_equity_folio_share_pct
ORDER BY total_market_value_cr DESC;
