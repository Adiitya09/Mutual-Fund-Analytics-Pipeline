"""Unit and integration tests for Day 3 Exploratory Data Analysis (EDA)."""

from __future__ import annotations

from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
import pytest

from src.analytics.eda import (
    compute_return_correlation,
    export_sector_charts,
    load_eda_datasets,
    prepare_aum_analysis,
    prepare_category_inflows,
    prepare_demographics,
    prepare_folio_growth,
    prepare_geography,
    prepare_nav_trends,
    prepare_sector_allocation,
    prepare_sip_analysis,
)
from src.config.settings import (
    EDA_CHARTS_DIR,
    EDA_FINDINGS_PATH,
    EDA_SUMMARY_PATH,
    NOTEBOOKS_DIR,
)


def test_nav_date_parsing_and_scheme_grouping() -> None:
    """Verify NAV dates parse cleanly and Base-100 normalization groups independently by scheme."""
    fm = pd.DataFrame(
        {
            "amfi_code": [1001, 1002],
            "scheme_name": ["Fund A", "Fund B"],
            "fund_house": ["AMC 1", "AMC 2"],
            "category": ["Equity", "Debt"],
            "sub_category": ["Large Cap", "Liquid"],
            "plan": ["Direct", "Regular"],
        }
    )
    nav = pd.DataFrame(
        {
            "amfi_code": [1002, 1001, 1001, 1002],
            "date": ["2023-01-03", "2023-01-02", "2023-01-03", "2023-01-02"],
            "nav": [55.0, 100.0, 120.0, 50.0],
        }
    )
    trends, period_ret = prepare_nav_trends(nav, fm)
    assert pd.api.types.is_datetime64_any_dtype(trends["date_dt"])
    f1 = trends.loc[trends["amfi_code"] == 1001].reset_index(drop=True)
    f2 = trends.loc[trends["amfi_code"] == 1002].reset_index(drop=True)
    assert f1["normalized_nav"].tolist() == pytest.approx([100.0, 120.0])
    assert f2["normalized_nav"].tolist() == pytest.approx([100.0, 110.0])
    assert period_ret.loc[period_ret["amfi_code"] == 1001, "ret_2023_pct"].iloc[0] == pytest.approx(20.0)


def test_aum_aggregation_uses_latest_per_year() -> None:
    """Verify AUM aggregation selects latest snapshot per year without double-counting."""
    aum = pd.DataFrame(
        {
            "date": ["2022-03-31", "2022-09-30", "2023-09-30"],
            "fund_house": ["SBI Mutual Fund"] * 3,
            "aum_lakh_crore": [6.0, 6.5, 8.0],
            "aum_crore": [600000, 650000, 800000],
            "num_schemes": [180, 180, 185],
        }
    )
    info = prepare_aum_analysis(aum)
    assert len(info["annual"]) == 2
    assert info["annual"].loc[info["annual"]["year"] == 2022, "aum_crore"].iloc[0] == 650000
    assert info["latest"]["total_growth_pct"].iloc[0] == pytest.approx((800000 - 600000) / 600000 * 100.0)


def test_sip_monthly_aggregation_and_ticket_size() -> None:
    """Verify SIP monthly sorting, implied ticket size, and peak/spike detection."""
    sip = pd.DataFrame(
        {
            "month": ["2025-12", "2025-04", "2022-01"],
            "sip_inflow_crore": [31002, 26632, 11517],
            "active_sip_accounts_crore": [9.35, 8.38, 4.91],
            "new_sip_accounts_lakh": [9.8, 46.0, 9.1],
            "sip_aum_lakh_crore": [15.9, 13.55, 4.8],
            "yoy_growth_pct": [17.17, 30.73, np.nan],
        }
    )
    info = prepare_sip_analysis(sip)
    assert info["monthly"]["month"].tolist() == ["2022-01", "2025-04", "2025-12"]
    assert info["ath_month"] == "2025-12"
    assert info["ath_inflow_crore"] == 31002.0
    assert info["reg_spike_month"] == "2025-04"
    assert info["monthly"].loc[info["monthly"]["month"] == "2025-12", "implied_ticket_inr"].iloc[0] == pytest.approx(31002 / 9.35)


def test_category_month_pivot_aggregates_duplicates_chronologically() -> None:
    """Verify category inflow pivot sums duplicate entries and sorts months chronologically."""
    cat = pd.DataFrame(
        {
            "month": ["2025-01", "2024-04", "2024-04", "2025-01"],
            "category": ["Liquid", "Liquid", "Liquid", "ELSS"],
            "net_inflow_crore": [30000.0, 15000.0, 5000.0, 500.0],
        }
    )
    pivot, totals = prepare_category_inflows(cat)
    assert list(pivot.columns) == ["2024-04", "2025-01"]
    assert pivot.loc["Liquid", "2024-04"] == pytest.approx(20000.0)
    assert totals.iloc[0]["category"] == "Liquid"


def test_demographics_and_state_sip_aggregation() -> None:
    """Verify age group ordering, valid SIP filtering, state totals, and city tier share."""
    tx = pd.DataFrame(
        {
            "investor_id": ["I1", "I1", "I2", "I3", "I4"],
            "transaction_type": ["SIP", "Redemption", "SIP", "SIP", "SIP"],
            "amount_inr": [5000, 10000, 3000, -100, 2000],
            "age_group": ["26-35", "26-35", "18-25", "36-45", "56+"],
            "gender": ["Male", "Male", "Female", "Male", "Female"],
            "state": ["Maharashtra", "Maharashtra", "Punjab", "Punjab", "Delhi"],
            "city_tier": ["T30", "T30", "B30", "B30", "T30"],
        }
    )
    demo = prepare_demographics(tx)
    assert demo["unique_investors"] == 3  # I3 has invalid negative amount excluded
    assert demo["age_counts"]["age_group"].tolist() == ["18-25", "26-35", "56+"]
    assert len(demo["sip_tx"]) == 3

    geo = prepare_geography(tx)
    assert geo["by_state"].iloc[0]["state"] == "Maharashtra"
    assert geo["by_state"].iloc[0]["total_sip_inr"] == 5000
    assert geo["by_tier"]["tx_share_pct"].sum() == pytest.approx(100.0)


def test_folio_growth_calculations() -> None:
    """Verify folio absolute and percentage growth math across endpoints."""
    fol = pd.DataFrame(
        {
            "month": ["2025-12", "2022-01", "2024-01"],
            "total_folios_crore": [26.12, 13.26, 17.78],
            "equity_folios_crore": [18.28, 9.28, 12.45],
            "debt_folios_crore": [3.66, 1.86, 2.49],
            "hybrid_folios_crore": [1.57, 0.80, 1.07],
            "others_folios_crore": [2.61, 1.33, 1.78],
        }
    )
    info = prepare_folio_growth(fol)
    assert info["start_folios_crore"] == pytest.approx(13.26)
    assert info["end_folios_crore"] == pytest.approx(26.12)
    assert info["abs_growth_crore"] == pytest.approx(12.86)
    assert info["pct_growth"] == pytest.approx((26.12 - 13.26) / 13.26 * 100.0)


def test_return_correlation_matrix_structure() -> None:
    """Verify Pearson correlation matrix is square with 1.0 diagonal across selected schemes."""
    datasets = load_eda_datasets()
    corr_info = compute_return_correlation(
        datasets["nav_history"],
        datasets["fund_master"],
        datasets["scheme_performance"],
        n_funds=10,
    )
    corr = corr_info["corr_matrix"]
    assert corr.shape == (10, 10)
    assert np.allclose(np.diag(corr.to_numpy()), 1.0)
    assert np.allclose(corr.to_numpy(), corr.to_numpy().T)


def test_sector_allocation_aum_normalization_and_png_export(tmp_path: Path) -> None:
    """Verify AUM-weighted sector allocation sums to 100% and exports valid PNGs."""
    holdings = pd.DataFrame(
        {
            "amfi_code": [1, 1, 2, 2],
            "stock_symbol": ["A", "B", "C", "D"],
            "sector": ["Banking", "IT", "Banking", "Pharma"],
            "weight_pct": [60.0, 40.0, 50.0, 50.0],
        }
    )
    perf = pd.DataFrame({"amfi_code": [1, 2], "aum_crore": [3000, 1000]})
    info = prepare_sector_allocation(holdings, perf)
    sdf = info["sector_df"]
    assert sdf["allocation_pct"].sum() == pytest.approx(100.0)
    # Banking = 0.6*3000 + 0.5*1000 = 2300 / 4000 = 57.5%
    assert sdf.loc[sdf["sector"] == "Banking", "allocation_pct"].iloc[0] == pytest.approx(57.5)

    p1, p2 = export_sector_charts(info, charts_dir=tmp_path)
    assert p1.exists() and p1.stat().st_size > 1000
    assert p2.exists() and p2.stat().st_size > 1000


def test_eda_deliverables_15_plus_pngs_notebook_and_findings() -> None:
    """Verify all mandatory Day 3 EDA deliverables, 15+ PNGs, 10 findings, and clean notebook."""
    expected_pngs = [
        "01_nav_trends.png",
        "01b_nav_normalized_comparison.png",
        "02_aum_growth.png",
        "02b_top_fund_houses.png",
        "03_sip_inflows.png",
        "03b_sip_yearly_comparison.png",
        "04_category_inflows_heatmap.png",
        "04b_category_total_inflows.png",
        "05_age_distribution.png",
        "05b_sip_amount_by_age.png",
        "05c_gender_distribution.png",
        "06_state_wise_sip.png",
        "06b_t30_b30_distribution.png",
        "07_folio_growth.png",
        "07b_folio_growth_pct.png",
        "08_return_correlation.png",
        "09_sector_allocation.png",
        "09b_top_sectors.png",
        "10_fund_volatility_and_categories.png",
    ]
    png_files = sorted(EDA_CHARTS_DIR.glob("*.png"))
    assert len(png_files) >= 15
    for name in expected_pngs:
        p = EDA_CHARTS_DIR / name
        assert p.exists(), f"Missing EDA chart: {p}"
        assert p.stat().st_size > 10_000, f"Chart appears unexpectedly small/empty: {p}"

    assert EDA_FINDINGS_PATH.exists()
    findings_text = EDA_FINDINGS_PATH.read_text(encoding="utf-8")
    assert findings_text.count("### Finding ") == 10
    assert EDA_SUMMARY_PATH.exists()

    nb_path = NOTEBOOKS_DIR / "03_eda_analysis.ipynb"
    assert nb_path.exists()
    nb = nbformat.read(nb_path, as_version=4)
    errors = [
        out
        for cell in nb.cells
        if cell.cell_type == "code"
        for out in cell.get("outputs", [])
        if out.get("output_type") == "error"
    ]
    assert len(errors) == 0
    md_text = "\n".join(c.source for c in nb.cells if c.cell_type == "markdown")
    assert md_text.count("### Finding ") == 10
