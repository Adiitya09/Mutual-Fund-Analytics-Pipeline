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
