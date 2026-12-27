# Mutual Fund Exploratory Data Analysis — 10 Key Findings

**Datasets Analyzed:** 10 cleaned CSVs (`data/processed/`) | **Schemes:** 40 | **Charts Exported:** 19

### Finding 1 — NAV Movement & Regime Dispersion (2023 vs. 2024)

Equity mutual funds recorded broad gains in 2023 before median performance cooled sharply with wide cross-fund dispersion in 2024, while Debt funds delivered steady single-digit progression across both windows.

- **Evidence:** Across 34 Equity schemes, 2023 annual return averaged +21.72% (median +19.21%, range -19.48% to +55.74%), whereas 2024 median return fell to +8.21% (mean +15.05%, range -14.85% to +74.56%).
- **Supporting chart(s):** `01_nav_trends.png`, `01b_nav_normalized_comparison.png`

### Finding 2 — Fund House AUM Concentration

Industry assets remain concentrated among the top three AMCs, led decisively by SBI Mutual Fund at ₹12.50 lakh crore as of December 2025.

- **Evidence:** SBI Mutual Fund reached ₹1,250,000 crore (₹12.50 lakh crore, 19.92% market share across the 10 AMCs) on 2025-12-31, up +106.61% from 2022-03-31.
- **Supporting chart(s):** `02_aum_growth.png`, `02b_top_fund_houses.png`

### Finding 3 — Sustained SIP Inflow Expansion & Registration Anomaly

Monthly SIP inflows climbed persistently from early 2022 to an all-time peak of ₹31,002 crore in December 2025, even as new account registrations exhibited an isolated spike in April 2025.

- **Evidence:** Monthly SIP inflows rose from ₹11,517 crore (2022-01) to a record ₹31,002 crore in 2025-12 (+169.2%), while new SIP accounts spiked to 46.00 lakh in 2025-04 (vs. 7.5–10.5 lakh in other months).
- **Supporting chart(s):** `03_sip_inflows.png`, `03b_sip_yearly_comparison.png`

### Finding 4 — Category Net Inflow Dominance

Liquid funds captured nearly half of all FY 2024–25 industry category net inflows, with all 12 tracked categories remaining net-positive every month.

- **Evidence:** Liquid led with ₹451,275 crore (48.41% of the ₹932,239 crore total across all 12 categories in 2024-04..2025-03; zero negative monthly cells).
- **Supporting chart(s):** `04_category_inflows_heatmap.png`, `04b_category_total_inflows.png`

### Finding 5 — Young-Adult Investor Concentration (Age Distribution)

Investors aged 26–35 form the largest demographic cohort by account share, while median SIP ticket sizes remain tightly clustered across age buckets.

- **Evidence:** Among 5,000 unique investors, `26-35` accounts for 2,033 investors (40.66%). (Note: Source data uses pre-binned `age_group` labels `18-25`..`56+` rather than raw numeric ages.)
- **Supporting chart(s):** `05_age_distribution.png`, `05b_sip_amount_by_age.png`

### Finding 6 — Investor Gender Skew

Participation in the transaction dataset is skewed roughly 2:1 toward male investors in both investor headcount and total SIP capital deployed.

- **Evidence:** Male investors represent 3,337 of 5,000 unique investors (66.74%), compared with 1,663 Female investors (33.26%); zero 'Other/Unspecified' records exist.
- **Supporting chart(s):** `05c_gender_distribution.png`

### Finding 7 — Geographic & City-Tier (T30 vs. B30) SIP Distribution

T30 cities generate roughly two-thirds of SIP transactions and SIP volume, while state-level SIP inflows are distributed fairly evenly across the 12 represented states.

- **Evidence:** Top state `Madhya Pradesh` contributed ₹2.07 crore across 1,796 SIPs (9.52% of SIP total); `T30` accounts for 66.56% of SIP counts (66.72% of SIP INR) vs. `B30` at 33.44%.
- **Supporting chart(s):** `06_state_wise_sip.png`, `06b_t30_b30_distribution.png`

### Finding 8 — Industry Folio Count Nearly Doubled (2022–2025)

Total industry mutual fund folios nearly doubled between January 2022 and December 2025, driven primarily by sustained Equity folio expansion.

- **Evidence:** Folios grew from 13.26 crore (2022-01) to 26.12 crore (2025-12), an absolute gain of +12.86 crore (+96.98%); largest single-snapshot jump occurred at 2024-10 (+8.21%).
- **Supporting chart(s):** `07_folio_growth.png`, `07b_folio_growth_pct.png`

### Finding 9 — Low Cross-Scheme Daily Return Correlation

Pairwise daily return correlations across the 10 representative multi-category schemes stay tightly clustered near zero, indicating independent daily NAV trajectories in the synthetic dataset.

- **Evidence:** Across 1,149 common trading dates, pairwise Pearson correlations ranged from -0.0467 (ICICI Pru Liquid Fund (Liquid) vs. Nippon India ETF Nifty 50 BeES (Index/ETF)) to +0.0427 (Nippon India Small Cap Fund (Small Cap) vs. Mirae Asset Emerging Bluechip Fund (Large & Mid Cap)). Correlation reflects historical co-movement only and does not guarantee future diversification.
- **Supporting chart(s):** `08_return_correlation.png`

### Finding 10 — AUM-Weighted Equity Sector Concentration

Banking, IT, and Pharma form the core of equity mutual fund portfolios, representing nearly half of AUM-weighted holdings across the 34 equity schemes.

- **Evidence:** `Banking` leads at 19.31% (₹165,299 crore across 30 equity schemes), and the top 3 sectors combined account for 43.48% of total equity AUM (₹855,846 crore).
- **Supporting chart(s):** `09_sector_allocation.png`, `09b_top_sectors.png`
