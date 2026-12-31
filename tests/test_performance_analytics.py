"""Unit and integration tests for Day 3 mutual fund performance analytics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analytics.benchmark_analysis import (
    align_top_funds_and_benchmarks,
    compute_tracking_error,
)
from src.analytics.drawdown import compute_drawdowns
from src.analytics.fund_scoring import build_fund_scorecard, normalize_rank_score
from src.analytics.regression import compute_alpha_beta
from src.analytics.returns import (
    compute_cagr_table,
    compute_daily_returns,
    validate_daily_returns,
)
from src.analytics.risk_metrics import compute_risk_metrics, daily_risk_free_rate
from src.config.settings import (
    ALPHA_BETA_PATH,
    BENCHMARK_COMPARISON_PNG_PATH,
    CAGR_COMPARISON_PATH,
    FUND_SCORECARD_PATH,
)


def _sample_fund_master(codes: list[int] | None = None) -> pd.DataFrame:
    codes = codes or [1001, 1002]
    return pd.DataFrame(
        {
            "amfi_code": codes,
            "fund_house": ["House A"] * len(codes),
            "scheme_name": [f"Fund {c}" for c in codes],
            "category": ["Equity"] * len(codes),
            "sub_category": ["Large Cap"] * len(codes),
            "plan": ["Direct"] * len(codes),
            "expense_ratio_pct": [0.5 + 0.3 * i for i in range(len(codes))],
        }
    )


def test_daily_return_calculation_and_per_fund_isolation() -> None:
    """Verify daily returns match (NAV_t / NAV_t-1 - 1) and never bleed across schemes."""
    nav = pd.DataFrame(
        {
            "amfi_code": [1002, 1001, 1001, 1002, 1001],
            "date": ["2024-01-02", "2024-01-02", "2024-01-03", "2024-01-03", "2024-01-04"],
            "nav": [200.0, 100.0, 110.0, 180.0, 99.0],
        }
    )
    ret_df, meta = compute_daily_returns(nav)
    assert meta["schemes_count"] == 2
    assert meta["valid_return_rows"] == 3

    f1 = ret_df[ret_df["amfi_code"] == 1001].reset_index(drop=True)
    f2 = ret_df[ret_df["amfi_code"] == 1002].reset_index(drop=True)
    assert pd.isna(f1.loc[0, "daily_return"])
    assert f1.loc[1, "daily_return"] == pytest.approx(0.10)
    assert f1.loc[2, "daily_return"] == pytest.approx(-0.10)
    assert pd.isna(f2.loc[0, "daily_return"])
    assert f2.loc[1, "daily_return"] == pytest.approx(-0.10)

    val = validate_daily_returns(ret_df)
    assert val["stats"]["is_numeric"] is True
    assert val["stats"]["inf_count"] == 0


def test_missing_and_non_positive_nav_not_forward_filled() -> None:
    """Verify missing/non-positive NAVs are excluded without silent forward-filling."""
    nav = pd.DataFrame(
        {
            "amfi_code": [1001, 1001, 1001, 1001],
            "date": ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
            "nav": [100.0, np.nan, 0.0, 120.0],
        }
    )
    ret_df, meta = compute_daily_returns(nav)
    assert meta["invalid_nav_rows_excluded"] == 2
    assert len(ret_df) == 2
    assert ret_df["daily_return"].iloc[1] == pytest.approx(0.20)


def test_cagr_calculation_and_insufficient_history_handling() -> None:
    """Verify exact CAGR math and that <5 years of data leaves 5Y CAGR as NaN."""
    fm = _sample_fund_master([1001, 1002])
    # Fund 1001: 3.5 years of history -> 1Y & 3Y valid, 5Y must be NaN
    # Fund 1002: 0.5 years of history -> 1Y, 3Y, 5Y must all be NaN
    nav = pd.DataFrame(
        {
            "amfi_code": [1001, 1001, 1001, 1001, 1002, 1002],
            "date": [
                "2022-11-01",
                "2023-05-29",
                "2025-05-29",
                "2026-05-29",
                "2025-12-01",
                "2026-05-29",
            ],
            "nav": [90.0, 100.0, 120.0, 144.0, 50.0, 55.0],
        }
    )
    cagr_df, _ = compute_cagr_table(nav, fm)
    r1 = cagr_df.loc[cagr_df["Scheme Code"] == 1001].iloc[0]
    r2 = cagr_df.loc[cagr_df["Scheme Code"] == 1002].iloc[0]

    assert r1["1Y CAGR"] == pytest.approx((144.0 / 120.0) ** (365.25 / 365.0) - 1.0, rel=1e-4)
    assert r1["3Y CAGR"] == pytest.approx((144.0 / 100.0) ** (365.25 / 1096.0) - 1.0, rel=1e-4)
    assert pd.isna(r1["5Y CAGR"])
    assert pd.isna(r2["1Y CAGR"])
    assert pd.isna(r2["3Y CAGR"])
    assert pd.isna(r2["5Y CAGR"])


def test_sharpe_and_sortino_ratios_and_zero_volatility_safety() -> None:
    """Verify Sharpe, Sortino, and zero-volatility/no-downside safe NaN handling."""
    fm = _sample_fund_master([1001, 1002])
    dates = pd.date_range("2025-01-01", periods=40, freq="B").strftime("%Y-%m-%d").tolist()
    # Fund 1001: alternating positive and negative returns
    r1 = [0.012 if i % 2 == 0 else -0.006 for i in range(40)]
    # Fund 1002: constant positive return -> zero volatility & zero downside obs
    r2 = [0.001] * 40

    returns_df = pd.DataFrame(
        {
            "amfi_code": [1001] * 40 + [1002] * 40,
            "date": dates + dates,
            "daily_return": r1 + r2,
        }
    )
    risk_df = compute_risk_metrics(returns_df, fm, annual_rf=0.065, trading_days=252, min_obs=30)

    row1 = risk_df.loc[risk_df["Scheme Code"] == 1001].iloc[0]
    rf_d = daily_risk_free_rate(0.065, 252)
    excess = np.array(r1) - rf_d
    expected_sharpe = (excess.mean() / np.std(r1, ddof=1)) * np.sqrt(252)
    expected_dd = np.sqrt(np.sum(np.square(excess[excess < 0])) / len(excess))
    expected_sortino = (excess.mean() / expected_dd) * np.sqrt(252)

    assert row1["Sharpe Ratio"] == pytest.approx(expected_sharpe)
    assert row1["Sortino Ratio"] == pytest.approx(expected_sortino)

    row2 = risk_df.loc[risk_df["Scheme Code"] == 1002].iloc[0]
    assert pd.isna(row2["Sharpe Ratio"])
    assert pd.isna(row2["Sortino Ratio"])


def test_alpha_beta_regression_and_date_alignment() -> None:
    """Verify linregress Alpha/Beta matches exact paired Nifty 100 dates."""
    fm = _sample_fund_master([1001, 1002])
    dates = pd.date_range("2025-01-01", periods=50, freq="B").strftime("%Y-%m-%d").tolist()

    bmk_levels = [1000.0]
    for i in range(49):
        step = 0.01 if i % 2 == 0 else -0.005
        bmk_levels.append(bmk_levels[-1] * (1.0 + step))
    bmk_df = pd.DataFrame({"date": dates, "index_name": ["NIFTY100"] * 50, "close_value": bmk_levels})

    bmk_rets = pd.Series(bmk_levels).pct_change().dropna().to_numpy()
    # Fund 1001 follows exact linear relation: fund_ret = 0.0005 + 1.5 * bmk_ret
    f1_rets = 0.0005 + 1.5 * bmk_rets
    # Fund 1002 has only 5 matching observations -> below min_obs=30
    ret_df = pd.DataFrame(
        {
            "amfi_code": [1001] * 49 + [1002] * 5,
            "date": dates[1:] + dates[1:6],
            "daily_return": list(f1_rets) + [0.001] * 5,
        }
    )

    ab = compute_alpha_beta(ret_df, bmk_df, fm, benchmark_name="NIFTY100", min_obs=30, trading_days=252)
    r1 = ab.loc[ab["Scheme Code"] == 1001].iloc[0]
    r2 = ab.loc[ab["Scheme Code"] == 1002].iloc[0]

    assert r1["Beta"] == pytest.approx(1.5, rel=1e-6)
    assert r1["Daily Alpha"] == pytest.approx(0.0005, rel=1e-6)
    assert r1["Annualized Alpha"] == pytest.approx(0.0005 * 252, rel=1e-6)
    assert r1["R-Squared"] == pytest.approx(1.0, rel=1e-6)
    assert r1["Observation Count"] == 49
    assert pd.isna(r2["Beta"])


def test_maximum_drawdown_peak_trough_and_recovery() -> None:
    """Verify running peak, max drawdown, peak/trough/recovery dates, and unrecovered case."""
    fm = _sample_fund_master([1001, 1002])
    nav = pd.DataFrame(
        {
            "amfi_code": [1001] * 5 + [1002] * 4,
            "date": [
                "2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05",
                "2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04",
            ],
            "nav": [100.0, 120.0, 90.0, 110.0, 125.0, 100.0, 80.0, 60.0, 70.0],
        }
    )
    dd, _ = compute_drawdowns(nav, fm)
    r1 = dd.loc[dd["Scheme Code"] == 1001].iloc[0]
    r2 = dd.loc[dd["Scheme Code"] == 1002].iloc[0]

    assert r1["Maximum Drawdown"] == pytest.approx(-0.25)
    assert r1["Peak Date"] == "2024-01-02"
    assert r1["Trough Date"] == "2024-01-03"
    assert r1["Recovery Date"] == "2024-01-05"

    assert r2["Maximum Drawdown"] == pytest.approx(-0.40)
    assert r2["Peak Date"] == "2024-01-01"
    assert r2["Trough Date"] == "2024-01-03"
    assert pd.isna(r2["Recovery Date"])


def test_fund_scorecard_bounds_and_missing_metric_handling() -> None:
    """Verify scores stay in [0, 100], rank 1 gets 100, and missing metrics remain NaN."""
    s = pd.Series([10.0, 20.0, np.nan, 30.0])
    scores = normalize_rank_score(s, higher_is_better=True)
    assert scores.iloc[3] == pytest.approx(100.0)
    assert scores.iloc[0] == pytest.approx(0.0)
    assert pd.isna(scores.iloc[2])

    fm = _sample_fund_master([1001, 1002, 1003])
    cagr = pd.DataFrame({"Scheme Code": [1001, 1002, 1003], "1Y CAGR": [0.1, 0.2, 0.3], "3Y CAGR": [0.15, 0.25, np.nan], "5Y CAGR": [np.nan] * 3})
    risk = pd.DataFrame({"Scheme Code": [1001, 1002, 1003], "Sharpe Ratio": [1.0, 1.5, 0.8], "Sortino Ratio": [1.2, 1.8, 1.0]})
    ab = pd.DataFrame({"Scheme Code": [1001, 1002, 1003], "Annualized Alpha": [0.05, 0.10, 0.02], "Beta": [0.9, 1.0, 0.8]})
    dd = pd.DataFrame({"Scheme Code": [1001, 1002, 1003], "Maximum Drawdown": [-0.20, -0.10, -0.15]})

    sc = build_fund_scorecard(fm, cagr, risk, ab, dd)
    valid_scores = sc["Composite Score"].dropna()
    assert valid_scores.between(0.0, 100.0).all()
    assert pd.isna(sc.loc[sc["Scheme Code"] == 1003, "Composite Score"].iloc[0])


def test_benchmark_alignment_and_tracking_error() -> None:
    """Verify common date alignment, Base=100 normalization, and non-negative tracking error."""
    dates = pd.date_range("2024-01-01", periods=10, freq="B").strftime("%Y-%m-%d").tolist()
    scorecard = pd.DataFrame({"Scheme Code": [1001], "Fund Name": ["Fund 1001"], "Composite Score": [90.0]})
    nav = pd.DataFrame({"amfi_code": [1001] * 10, "date": dates, "nav": [100 * (1.01 ** i) for i in range(10)]})
    bmk = pd.DataFrame(
        {
            "date": dates + dates,
            "index_name": ["NIFTY50"] * 10 + ["NIFTY100"] * 10,
            "close_value": [1000 * (1.005 ** i) for i in range(10)] + [2000 * (1.006 ** i) for i in range(10)],
        }
    )

    aligned, norm, code_map = align_top_funds_and_benchmarks(scorecard, nav, bmk, top_n=1, years=3)
    assert len(aligned) == 10
    assert norm.iloc[0, 0] == pytest.approx(100.0)
    assert norm["NIFTY50"].iloc[0] == pytest.approx(100.0)

    te = compute_tracking_error(aligned, code_map)
    assert len(te) == 2
    assert (te["Tracking Error"] >= 0.0).all()


def test_generated_day3_deliverables_exist_and_valid() -> None:
    """Verify all Day 3 output CSVs and PNG chart exist, are non-empty, and cover 40 funds."""
    for path in (CAGR_COMPARISON_PATH, ALPHA_BETA_PATH, FUND_SCORECARD_PATH, BENCHMARK_COMPARISON_PNG_PATH):
        assert path.exists(), f"Missing Day 3 deliverable: {path}"
        assert path.stat().st_size > 0, f"Empty Day 3 deliverable: {path}"

    cagr = pd.read_csv(CAGR_COMPARISON_PATH)
    alpha_beta = pd.read_csv(ALPHA_BETA_PATH)
    scorecard = pd.read_csv(FUND_SCORECARD_PATH)

    assert len(cagr) == 40
    assert len(alpha_beta) == 40
    assert len(scorecard) == 40
    assert scorecard["Composite Score"].between(0.0, 100.0).all()
    assert (scorecard["Maximum Drawdown"] <= 0.0).all()
    assert "3Y CAGR (Trading 252d)" in cagr.columns
    assert "CAPM Jensen Alpha (Annualized)" in alpha_beta.columns


def test_trading_day_cagr_and_capm_jensen_alpha_consistency() -> None:
    """Verify exact (NAV_end/NAV_start)**(252/trading_days)-1 and Rf-adjusted CAPM Jensen Alpha."""
    fm = _sample_fund_master([1001])
    # Full 1-calendar-year weekday span (2025-01-01 to 2026-01-01 = 262 weekdays -> 261 trading steps)
    dates = pd.date_range("2025-01-01", "2026-01-01", freq="B").strftime("%Y-%m-%d").tolist()
    navs = np.linspace(100.0, 121.0, len(dates))
    nav = pd.DataFrame({"amfi_code": [1001] * len(dates), "date": dates, "nav": navs})
    cagr_df, _ = compute_cagr_table(nav, fm)
    periods = len(dates) - 1
    expected_trading_cagr = (121.0 / 100.0) ** (252.0 / periods) - 1.0
    assert cagr_df.loc[0, "1Y CAGR (Trading 252d)"] == pytest.approx(expected_trading_cagr, rel=1e-4)

    # Zero-beta fund returning exact risk-free rate daily should yield CAPM Jensen Alpha ~= 0
    rf_d = daily_risk_free_rate(0.065, 252)
    bmk_levels = [1000.0]
    for i in range(1, 60):
        bmk_levels.append(bmk_levels[i - 1] * (1.0 + (0.01 if i % 2 == 0 else -0.005)))
    bmk_df = pd.DataFrame({"date": dates[:60], "index_name": ["NIFTY100"] * 60, "close_value": bmk_levels})
    ret_df = pd.DataFrame({"amfi_code": [1001] * 59, "date": dates[1:60], "daily_return": [rf_d] * 59})
    ab = compute_alpha_beta(ret_df, bmk_df, fm, benchmark_name="NIFTY100", min_obs=30, annual_rf=0.065, trading_days=252)
    assert ab.loc[0, "Beta"] == pytest.approx(0.0, abs=1e-9)
    assert ab.loc[0, "Annualized Alpha"] == pytest.approx(rf_d * 252, rel=1e-6)
    assert ab.loc[0, "CAPM Jensen Alpha (Annualized)"] == pytest.approx(0.0, abs=1e-9)
