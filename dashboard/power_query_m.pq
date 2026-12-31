// ============================================================================
// Bluestock Mutual Fund Analytics - Power Query M Ingestion Script
// Parameterize `pPreparedDataDir` in Power BI Desktop -> Manage Parameters
// Example: "<repo_root>\dashboard\prepared_data\"
// ============================================================================

// Parameter: pPreparedDataDir
// Text value pointing cleanly to the local `dashboard\prepared_data\` directory

// Query: dim_fund_houses
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "dim_fund_houses.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {{"fund_house", type text}})
in
    ChangedType

// Query: dim_funds
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "dim_funds.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"amfi_code", Int64.Type}, {"fund_house", type text}, {"scheme_name", type text},
        {"category", type text}, {"sub_category", type text}, {"plan", type text},
        {"launch_date", type date}, {"benchmark", type text}, {"expense_ratio_pct", type number},
        {"exit_load_pct", type number}, {"min_sip_amount", Int64.Type}, {"min_lumpsum_amount", Int64.Type},
        {"fund_manager", type text}, {"risk_category", type text}, {"sebi_category_code", type text}
    })
in
    ChangedType

// Query: dim_investors
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "dim_investors.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"investor_id", type text}, {"state", type text}, {"city", type text},
        {"city_tier", type text}, {"age_group", type text}, {"gender", type text},
        {"annual_income_lakh", type number}
    })
in
    ChangedType

// Query: dim_date
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "dim_date.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"date", type date}, {"year", Int64.Type}, {"month", Int64.Type},
        {"day", Int64.Type}, {"quarter", Int64.Type}, {"month_key", type text},
        {"day_of_week", type text}, {"is_weekend", Int64.Type}
    })
in
    ChangedType

// Query: dim_months
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "dim_months.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"month", type text}, {"year", Int64.Type}, {"month_num", Int64.Type},
        {"quarter", type text}, {"indian_fy", type text}
    })
in
    ChangedType

// Query: fact_nav_history
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_nav_history.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"amfi_code", Int64.Type}, {"date", type date}, {"nav", type number}
    })
in
    ChangedType

// Query: fact_aum_by_fund_house
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_aum_by_fund_house.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"date", type date}, {"fund_house", type text}, {"aum_lakh_crore", type number},
        {"aum_crore", Int64.Type}, {"num_schemes", Int64.Type}
    })
in
    ChangedType

// Query: fact_monthly_sip_inflows
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_monthly_sip_inflows.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"month", type text}, {"sip_inflow_crore", type number},
        {"active_sip_accounts_crore", type number}, {"new_sip_accounts_lakh", type number},
        {"sip_aum_lakh_crore", type number}, {"yoy_growth_pct", type number}
    })
in
    ChangedType

// Query: fact_category_inflows
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_category_inflows.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"month", type text}, {"category", type text}, {"net_inflow_crore", type number}
    })
in
    ChangedType

// Query: fact_industry_folio_count
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_industry_folio_count.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"month", type text}, {"total_folios_crore", type number}, {"equity_folios_crore", type number},
        {"debt_folios_crore", type number}, {"hybrid_folios_crore", type number}, {"others_folios_crore", type number}
    })
in
    ChangedType

// Query: fact_scheme_performance
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_scheme_performance.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"amfi_code", Int64.Type}, {"sub_category", type text}, {"return_1yr_pct", type number},
        {"return_3yr_pct", type number}, {"return_5yr_pct", type number}, {"benchmark_3yr_pct", type number},
        {"alpha", type number}, {"beta", type number}, {"sharpe_ratio", type number},
        {"sortino_ratio", type number}, {"std_dev_ann_pct", type number}, {"max_drawdown_pct", type number},
        {"aum_crore", Int64.Type}, {"expense_ratio_pct", type number},
        {"morningstar_rating", Int64.Type}, {"risk_grade", type text}
    })
in
    ChangedType

// Query: fact_investor_transactions
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_investor_transactions.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"investor_id", type text}, {"transaction_date", type date}, {"amfi_code", Int64.Type},
        {"transaction_type", type text}, {"amount_inr", type number},
        {"payment_mode", type text}, {"kyc_status", type text}
    })
in
    ChangedType

// Query: fact_portfolio_holdings
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "fact_portfolio_holdings.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"amfi_code", Int64.Type}, {"stock_symbol", type text}, {"stock_name", type text},
        {"sector", type text}, {"weight_pct", type number}, {"market_value_cr", type number},
        {"current_price_inr", type number}, {"portfolio_date", type date}
    })
in
    ChangedType

// Query: agg_fund_scorecard_risk
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "agg_fund_scorecard_risk.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"Scheme Code", Int64.Type}, {"Rank", Int64.Type}, {"1Y CAGR", type number},
        {"3Y CAGR", type number}, {"3Y CAGR (Trading 252d)", type number}, {"Sharpe Ratio", type number},
        {"Sortino Ratio", type number}, {"Annualized Alpha", type number},
        {"CAPM Jensen Alpha (Annualized)", type number}, {"Beta", type number},
        {"Maximum Drawdown", type number}, {"Composite Score", type number},
        {"VaR 95% (Positive Loss)", type number}, {"CVaR 95% (Positive Loss)", type number},
        {"Risk Grade", type text}
    })
in
    ChangedType

// Query: agg_investor_cohorts
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "agg_investor_cohorts.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"Cohort Year", Int64.Type}, {"Unique Investors", Int64.Type},
        {"SIP Investors", Int64.Type}, {"Non-SIP Investors", Int64.Type},
        {"Total Invested (INR Crore)", type number}, {"Average SIP Amount (INR)", type number}
    })
in
    ChangedType

// Query: agg_sip_continuity
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "agg_sip_continuity.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"Investor ID", type text}, {"Number of SIP Transactions", Int64.Type},
        {"First SIP Date", type date}, {"Latest SIP Date", type date},
        {"Average SIP Gap (Days)", type number}, {"Maximum SIP Gap (Days)", type number},
        {"Continuity Status", type text}
    })
in
    ChangedType

// Query: agg_sector_hhi
let
    Source = Csv.Document(File.Contents(pPreparedDataDir & "agg_sector_hhi.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    ChangedType = Table.TransformColumnTypes(PromotedHeaders, {
        {"AMFI Code", Int64.Type}, {"Number of Sectors", Int64.Type},
        {"HHI", type number}, {"HHI (0-10,000 Scale)", type number},
        {"Concentration Classification", type text}
    })
in
    ChangedType
