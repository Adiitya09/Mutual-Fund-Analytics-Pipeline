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
