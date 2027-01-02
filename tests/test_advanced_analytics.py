"""Unit and integration tests for Advanced Mutual Fund Analytics."""

from __future__ import annotations

import json
import numpy as np
import pandas as pd
import pytest

from src.analytics.advanced import (
    classify_hhi_concentration,
    compute_historical_var_cvar,
    compute_investor_cohorts,
    compute_rolling_sharpe,
    compute_sector_hhi,
    compute_sip_continuity,
)
from src.analytics.recommender import (
    RISK_APPETITE_MAPPING,
    recommend_funds,
)
from src.config.settings import (
    ADVANCED_ANALYTICS_SUMMARY_PATH,
    NOTEBOOKS_DIR,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    ROLLING_SHARPE_CHART_PATH,
    SIP_CONTINUITY_REPORT_PATH,
    VAR_CVAR_REPORT_PATH,
)


def _sample_fund_master(codes: list[int], risk_cats: list[str] | None = None) -> pd.DataFrame:
    risk_cats = risk_cats or ["Moderate"] * len(codes)
    return pd.DataFrame(
        {
            "amfi_code": codes,
            "fund_house": ["Test AMC"] * len(codes),
            "scheme_name": [f"Test Fund {c}" for c in codes],
            "category": ["Equity"] * len(codes),
            "sub_category": ["Large Cap"] * len(codes),
            "plan": ["Regular"] * len(codes),
            "expense_ratio_pct": [1.0] * len(codes),
            "risk_category": risk_cats,
        }
    )


def test_var_cvar_exact_percentile_and_conventions() -> None:
    """Verify 5th percentile VaR, conditional mean CVaR, and return/loss sign conventions."""
    # 100 returns: five severe losses (-0.10, -0.08, -0.06, -0.05, -0.04) and 95 gains (+0.01)
    sample_returns = [-0.10, -0.08, -0.06, -0.05, -0.04] + [0.01] * 95
    dates = pd.date_range("2024-01-01", periods=100, freq="B")
    ret_df = pd.DataFrame(
        {
            "amfi_code": [1001] * 100,
            "date": dates,
            "daily_return": sample_returns,
        }
    )
    fm = _sample_fund_master([1001], ["High"])

    expected_var = float(np.quantile(sample_returns, 0.05))
    tail = [r for r in sample_returns if r <= expected_var]
    expected_cvar = float(np.mean(tail))

    res = compute_historical_var_cvar(ret_df, fm, confidence_level=0.95, min_obs=30)
    assert len(res) == 1
    row = res.iloc[0]
    assert row["Observation Count"] == 100
    assert row["VaR 95% (Daily Return)"] == pytest.approx(expected_var)
    assert row["CVaR 95% (Daily Return)"] == pytest.approx(expected_cvar)
    assert row["VaR 95% (Positive Loss)"] == pytest.approx(-expected_var)
    assert row["CVaR 95% (Positive Loss)"] == pytest.approx(-expected_cvar)
    assert row["CVaR 95% (Daily Return)"] <= row["VaR 95% (Daily Return)"]


def test_var_cvar_insufficient_observations_and_nans() -> None:
    """Verify insufficient non-null observations produce NaN VaR/CVaR safely."""
    ret_df = pd.DataFrame(
        {
            "amfi_code": [1001] * 15,
            "date": pd.date_range("2024-01-01", periods=15, freq="B"),
            "daily_return": [np.nan, np.inf] + [-0.01] * 13,
        }
    )
    fm = _sample_fund_master([1001], ["Moderate"])
    res = compute_historical_var_cvar(ret_df, fm, min_obs=30)
    assert len(res) == 1
    assert pd.isna(res.loc[0, "VaR 95% (Daily Return)"])
    assert pd.isna(res.loc[0, "CVaR 95% (Daily Return)"])


def test_rolling_90_day_sharpe_and_zero_std_safety() -> None:
    """Verify simplified rolling 90-day Sharpe (no Rf), min_periods=90, and zero-std guard."""
    dates = pd.date_range("2024-01-01", periods=100, freq="B")
    rng = np.random.default_rng(7)
    r_active = rng.normal(0.001, 0.01, size=100)
    r_const = np.full(100, 0.0005)  # Zero std -> should safely yield NaN

    ret_df = pd.DataFrame(
        {
            "amfi_code": [2001] * 100 + [2002] * 100,
            "date": list(dates) + list(dates),
            "daily_return": list(r_active) + list(r_const),
        }
    )
    selected = pd.DataFrame(
        {
            "amfi_code": [2001, 2002],
            "scheme_name": ["Active Fund", "Flat Fund"],
            "category": ["Equity", "Debt"],
            "sub_category": ["Large Cap", "Liquid"],
            "risk_grade": ["Moderate", "Low"],
        }
    )
    series_df, summary_df = compute_rolling_sharpe(ret_df, selected, window=90, trading_days=252)

    s_active = series_df[series_df["amfi_code"] == 2001].sort_values("date").reset_index(drop=True)
    # First 89 windows must be NaN
    assert s_active.loc[:88, "rolling_sharpe"].isna().all()
    # 90th point equals exact simplified rolling formula (mean/std * sqrt(252))
    expected_90 = (np.mean(r_active[:90]) / np.std(r_active[:90], ddof=1)) * np.sqrt(252)
    assert s_active.loc[89, "rolling_sharpe"] == pytest.approx(expected_90)

    s_flat = series_df[series_df["amfi_code"] == 2002]
    assert s_flat["rolling_sharpe"].isna().all()
    assert not np.isinf(series_df["rolling_sharpe"].dropna()).any()
    assert summary_df.loc[summary_df["AMFI Code"] == 2001, "Valid Rolling Windows"].iloc[0] == 11


def test_investor_cohort_assignment_and_redemption_exclusion() -> None:
    """Verify cohort assignment uses earliest tx year and redemptions are excluded from invested amount."""
    tx = pd.DataFrame(
        {
            "investor_id": ["I1", "I1", "I1", "I2", "I3"],
            "transaction_date": [
                "2024-02-01",
                "2024-05-01",
                "2025-02-01",
                "2025-01-15",
                "2025-03-01",
            ],
            "amfi_code": [1001, 1001, 1002, 1001, 1002],
            "transaction_type": ["Redemption", "SIP", "Lumpsum", "Lumpsum", "SIP"],
            "amount_inr": [50000.0, 5000.0, 10000.0, 20000.0, 8000.0],
        }
    )
    fm = _sample_fund_master([1001, 1002])
    out = compute_investor_cohorts(tx, fm)
    summary = out["cohort_summary"].set_index("Cohort Year")

    # I1 started in 2024 despite having a 2025 Lumpsum -> never double-counted
    assert summary["Unique Investors"].sum() == 3
    assert summary.loc[2024, "Unique Investors"] == 1
    assert summary.loc[2024, "SIP Investors"] == 1
    assert summary.loc[2024, "Non-SIP Investors"] == 0
    # Total invested for 2024 excludes 50,000 Redemption -> 5,000 + 10,000 = 15,000
    assert summary.loc[2024, "Total Invested Amount (INR)"] == pytest.approx(15000.0)
    assert summary.loc[2024, "Total Redemption Amount (INR)"] == pytest.approx(50000.0)
    assert summary.loc[2024, "Average SIP Amount (INR)"] == pytest.approx(5000.0)

    # 2025 cohort has I2 (Lumpsum-only, non-SIP) and I3 (SIP)
    assert summary.loc[2025, "Unique Investors"] == 2
    assert summary.loc[2025, "SIP Investors"] == 1
    assert summary.loc[2025, "Non-SIP Investors"] == 1
    assert summary.loc[2025, "Total Invested Amount (INR)"] == pytest.approx(28000.0)
    assert summary.loc[2025, "Average SIP Amount (INR)"] == pytest.approx(8000.0)


def test_sip_continuity_eligibility_gap_and_at_risk_classification() -> None:
    """Verify >=6 SIP eligibility, sorted gap math, >35 day At-Risk rule, and continuity rate."""
    # Inv A: 6 SIPs every 30 days -> avg gap 30.0 -> Regular
    dates_a = pd.date_range("2024-01-01", periods=6, freq="30D")
    # Inv B: 6 SIPs with exact boundary avg gap 35.0 -> Regular (rule is > 35)
    dates_b = pd.date_range("2024-01-01", periods=6, freq="35D")
    # Inv C: 6 SIPs unsort-ordered with avg gap 40.0 (> 35) -> At-Risk
    dates_c = list(reversed(pd.date_range("2024-01-01", periods=6, freq="40D")))
    # Inv D: 5 SIPs (< 6) every 120 days -> Ineligible, MUST NOT be marked At-Risk
    dates_d = pd.date_range("2024-01-01", periods=5, freq="120D")
    # Inv E: 1 SIP + 6 Redemptions -> Ineligible (redemptions ignored)
    dates_e = pd.date_range("2024-01-01", periods=7, freq="20D")

    rows = []
    for inv, dlist, ttype in [
        ("INV_A", dates_a, "SIP"),
        ("INV_B", dates_b, "SIP"),
        ("INV_C", dates_c, "SIP"),
        ("INV_D", dates_d, "SIP"),
    ]:
        for d in dlist:
            rows.append((inv, d.strftime("%Y-%m-%d"), ttype))
    rows.append(("INV_E", dates_e[0].strftime("%Y-%m-%d"), "SIP"))
    for d in dates_e[1:]:
        rows.append(("INV_E", d.strftime("%Y-%m-%d"), "Redemption"))

    tx = pd.DataFrame(rows, columns=["investor_id", "transaction_date", "transaction_type"])
    tx["amfi_code"] = 1001
    tx["amount_inr"] = 5000.0

    report_df, meta = compute_sip_continuity(tx, min_sip_tx=6, at_risk_gap_days=35.0)
    assert meta["total_sip_investors"] == 5
    assert meta["ineligible_lt_min_sip"] == 2
    assert meta["eligible_investors"] == 3
    assert meta["regular_investors"] == 2
    assert meta["at_risk_investors"] == 1
    assert meta["continuity_rate_pct"] == pytest.approx((2 / 3) * 100)

    by_inv = report_df.set_index("Investor ID")
    assert "INV_D" not in by_inv.index
    assert "INV_E" not in by_inv.index
    assert by_inv.loc["INV_A", "Average SIP Gap (Days)"] == pytest.approx(30.0)
    assert by_inv.loc["INV_A", "Continuity Status"] == "Regular"
    assert by_inv.loc["INV_B", "Continuity Status"] == "Regular"
    assert by_inv.loc["INV_C", "Average SIP Gap (Days)"] == pytest.approx(40.0)
    assert by_inv.loc["INV_C", "Maximum SIP Gap (Days)"] == pytest.approx(40.0)
    assert by_inv.loc["INV_C", "Continuity Status"] == "At-Risk"


def test_recommender_filtering_ranking_and_edge_cases() -> None:
    """Verify recommender strictly filters by risk grade, ranks by Sharpe, and handles edge cases."""
    mock_df = pd.DataFrame(
        {
            "amfi_code": [1, 2, 3, 4, 5, 6, 7],
            "scheme_name": ["L1", "M1", "M2", "M3", "M_NAN", "H1", "VH1"],
            "category": ["Debt", "Equity", "Equity", "Equity", "Equity", "Equity", "Equity"],
            "risk_grade": ["Low", "Moderate", "Moderate", "Moderate", "Moderate", "High", "Very High"],
            "Sharpe Ratio": [0.9, 1.1, 1.5, 0.8, np.nan, 1.3, 2.5],
            "3Y CAGR": [0.07, 0.14, 0.18, 0.12, 0.20, 0.19, 0.25],
            "VaR 95% (Daily Return)": [-0.001, -0.01, -0.012, -0.009, -0.015, -0.02, -0.03],
            "CVaR 95% (Daily Return)": [-0.002, -0.014, -0.016, -0.012, -0.02, -0.025, -0.04],
        }
    )

    mod_rec = recommend_funds("Moderate", top_n=3, metrics_df=mock_df)
    assert len(mod_rec) == 3
    assert set(mod_rec["Risk grade"]) == {"Moderate"}
    assert list(mod_rec["Scheme name"]) == ["M2", "M1", "M3"]  # Sorted descending by Sharpe, NaN excluded
    assert list(mod_rec["Rank"]) == [1, 2, 3]

    # Case with fewer than 3 matching schemes
    low_rec = recommend_funds("low", top_n=3, metrics_df=mock_df)
    assert len(low_rec) == 1
    assert low_rec.loc[0, "Scheme name"] == "L1"
    assert low_rec.loc[0, "Risk grade"] == "Low"

    # Never leak Very High into High
    high_rec = recommend_funds("High", top_n=3, metrics_df=mock_df)
    assert len(high_rec) == 1
    assert "VH1" not in set(high_rec["Scheme name"])

    with pytest.raises(ValueError, match="Unsupported risk_appetite"):
        recommend_funds("Extreme", metrics_df=mock_df)


def test_sector_hhi_normalization_and_edge_cases() -> None:
    """Verify sector aggregation, weight normalization, HHI formula, and zero-weight handling."""
    holdings = pd.DataFrame(
        {
            # Fund 1: IT (15 + 15 = 30), Financials (30), Pharma (20) -> raw sum 80
            # Normalized weights: 0.375, 0.375, 0.25 -> HHI = 0.375^2 + 0.375^2 + 0.25^2 = 0.34375
            # Fund 2: zero total weight -> handled safely (excluded / unavailable)
            # Fund 3: 5 equal sectors (20 each) -> HHI = 5 * 0.2^2 = 0.20 (2000)
            "amfi_code": [101, 101, 101, 101, 102, 103, 103, 103, 103, 103],
            "sector": [
                "IT",
                "IT",
                "Financials",
                "Pharma",
                "IT",
                "IT",
                "Financials",
                "Pharma",
                "Auto",
                "Energy",
            ],
            "weight_pct": [15.0, 15.0, 30.0, 20.0, 0.0, 20.0, 20.0, 20.0, 20.0, 20.0],
        }
    )
    fm = _sample_fund_master([101, 102, 103])
    hhi = compute_sector_hhi(holdings, fm).set_index("AMFI Code")

    assert 102 not in hhi.index  # zero-weight holdings safely dropped before normalizing
    assert hhi.loc[101, "Number of Sectors"] == 3
    assert hhi.loc[101, "Raw Weight Sum (%)"] == pytest.approx(80.0)
    assert hhi.loc[101, "HHI"] == pytest.approx(0.34375)
    assert hhi.loc[101, "HHI (0-10,000 Scale)"] == pytest.approx(3437.5)
    assert hhi.loc[101, "Concentration Classification"] == "High Concentration"

    assert hhi.loc[103, "HHI"] == pytest.approx(0.20)
    assert hhi.loc[103, "HHI (0-10,000 Scale)"] == pytest.approx(2000.0)
    assert hhi.loc[103, "Concentration Classification"] == "Moderate Concentration"
    assert classify_hhi_concentration(1200.0) == "Low Concentration"
    assert classify_hhi_concentration(np.nan) == "Unavailable"


def test_generated_deliverables_and_production_integrity() -> None:
    """Verify all executed deliverables exist, match dataset bounds, and pass audit rules."""
    # 1. VaR/CVaR covers all 40 schemes
    assert VAR_CVAR_REPORT_PATH.exists() and VAR_CVAR_REPORT_PATH.stat().st_size > 0
    var_df = pd.read_csv(VAR_CVAR_REPORT_PATH)
    assert len(var_df) == 40
    assert (var_df["CVaR 95% (Positive Loss)"] >= var_df["VaR 95% (Positive Loss)"]).all()
    assert (var_df["VaR 95% (Positive Loss)"] >= 0).all()

    # 2. Rolling Sharpe chart
    assert ROLLING_SHARPE_CHART_PATH.exists() and ROLLING_SHARPE_CHART_PATH.stat().st_size > 10_000

    # 3. SIP continuity report
    assert SIP_CONTINUITY_REPORT_PATH.exists() and SIP_CONTINUITY_REPORT_PATH.stat().st_size > 0
    sip_df = pd.read_csv(SIP_CONTINUITY_REPORT_PATH)
    assert len(sip_df) > 0
    assert (sip_df["Number of SIP Transactions"] >= 6).all()
    at_risk_mask = sip_df["Continuity Status"] == "At-Risk"
    assert (sip_df.loc[at_risk_mask, "Average SIP Gap (Days)"] > 35.0).all()
    assert (sip_df.loc[~at_risk_mask, "Average SIP Gap (Days)"] <= 35.0).all()

    # 4. Recommender returns strictly bounded profiles on production data
    for appetite, allowed in RISK_APPETITE_MAPPING.items():
        rec = recommend_funds(appetite, top_n=3)
        assert len(rec) == 3
        assert set(rec["Risk grade"]).issubset(set(allowed))
        assert rec["Sharpe ratio"].is_monotonic_decreasing

    # 5. Summary & executed notebook verification
    assert ADVANCED_ANALYTICS_SUMMARY_PATH.exists() and ADVANCED_ANALYTICS_SUMMARY_PATH.stat().st_size > 0
    nb_path = NOTEBOOKS_DIR / "05_advanced_analytics.ipynb"
    assert nb_path.exists()
    nb_data = json.loads(nb_path.read_text(encoding="utf-8"))
    all_text = "\n".join("".join(c.get("source", [])) for c in nb_data["cells"])
    assert "Advanced Analytics – Key Findings" in all_text
    for cell in nb_data["cells"]:
        if cell.get("cell_type") == "code":
            assert cell.get("execution_count") is not None
            for out in cell.get("outputs", []):
                assert out.get("output_type") != "error"

    # 6. Sector HHI production check on 34 equity schemes
    holdings = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["portfolio_holdings"])
    fund_master = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["fund_master"])
    hhi_prod = compute_sector_hhi(holdings, fund_master)
    assert len(hhi_prod) == 34
    assert ((hhi_prod["HHI"] > 0) & (hhi_prod["HHI"] <= 1.0)).all()
