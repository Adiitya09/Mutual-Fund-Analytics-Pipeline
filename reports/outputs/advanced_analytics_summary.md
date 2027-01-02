# Advanced Mutual Fund Analytics — Executive Summary

- **Schemes Evaluated (VaR/CVaR):** 40 / 40
- **Equity Schemes Evaluated (Sector HHI):** 34 / 34 equity schemes (6 debt schemes hold no equities)
- **Eligible SIP Continuity Investors (`>= 6` SIPs):** 1,362 (out of 4,762 total SIP investors)

## 1. Key Findings

1. **Downside Risk (VaR & CVaR 95%):** `ABSL Small Cap Fund - Regular - Growth` (101207) recorded the highest tail risk (`VaR 95% loss = 2.60%`, `CVaR 95% loss = 3.25%`), while `ICICI Pru Liquid Fund - Regular - Growth` (120507) had the lowest tail risk (`VaR 95% loss = 0.02%`, `CVaR 95% loss = 0.04%`).
2. **Investor Cohorts (`2024` vs. `2025`):** Cohort `2024` accounted for `₹225.81 crore` across `4,803` investors (excluding redemptions), while Cohort `2025` recorded an average SIP of `₹13,505.21`.
3. **SIP Continuity (`>= 6` SIPs, `> 35` day threshold):** Out of `1,362` eligible investors, `30` (`2.20%`) are `Regular` and `1,332` (`97.80%`) are flagged `At-Risk`, with an overall average SIP gap of `64.89` days across the 17-month transaction window.
4. **Risk-Based Recommendations (`Low` / `Moderate` / `High`):**
   - **Low Risk #1:** `ICICI Pru Liquid Fund - Regular - Growth` (`120507`, Sharpe `0.9042`, 3Y CAGR `7.39%`)
   - **Moderate Risk #1:** `Mirae Asset Large Cap Fund - Regular - Growth` (`148567`, Sharpe `1.4625`, 3Y CAGR `33.99%`)
   - **High Risk #1:** `Mirae Asset Tax Saver Fund - Regular - Growth` (`148569`, Sharpe `1.2463`, 3Y CAGR `29.17%`)
5. **Portfolio Sector Concentration (HHI):** `Axis Bluechip Fund - Regular - Growth` (119092) is the most concentrated equity scheme (`HHI = 0.2968`, `2968.28` / `High Concentration`), whereas `UTI Mid Cap Fund - Regular - Growth` (102886) is the most diversified (`HHI = 0.1241`, `1240.70` / `Low Concentration`).

## 2. Generated Artifacts

- `reports/outputs/var_cvar_report.csv`
- `reports/outputs/rolling_sharpe_chart.png`
- `reports/outputs/sip_continuity_report.csv`
- `reports/outputs/advanced_analytics_summary.md`
- `src/analytics/recommender.py`
- `notebooks/05_advanced_analytics.ipynb`
