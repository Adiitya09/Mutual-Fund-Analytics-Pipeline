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
