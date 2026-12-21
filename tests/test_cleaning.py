"""Unit tests for CSV ingestion and data cleaning modules."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src.cleaning.nav_cleaner import clean_nav_history
from src.cleaning.other_cleaners import clean_fund_master, parse_standard_dates
from src.cleaning.performance_cleaner import clean_scheme_performance
from src.cleaning.transaction_cleaner import clean_transactions
from src.config.settings import CORE_DATASET_FILES, RAW_DATA_DIR
from src.ingestion.read_csv import load_core_raw_datasets, read_csv_dataset


def test_csv_reading_core_datasets() -> None:
    """Verify all 10 raw CSV datasets exist and load cleanly."""
    datasets = load_core_raw_datasets(raw_dir=RAW_DATA_DIR)
    assert set(datasets.keys()) == set(CORE_DATASET_FILES.keys())
    assert len(datasets["fund_master"]) == 40
    assert len(datasets["nav_history"]) == 46000


def test_csv_reading_missing_file_raises(tmp_path: Path) -> None:
    """Verify reading a missing CSV raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        read_csv_dataset(tmp_path / "does_not_exist.csv")


def test_date_conversion_standard_and_invalid() -> None:
    """Verify ISO and DD-MM-YYYY date parsing and invalid date coercion."""
    raw_dates = pd.Series(["2024-01-15", "18-12-2026", "not-a-date", None])
    parsed = parse_standard_dates(raw_dates, fmt="%Y-%m-%d", dayfirst=True)
    assert parsed.iloc[0] == "2024-01-15"
    assert parsed.iloc[1] == "2026-12-18"
    assert pd.isna(parsed.iloc[2])
    assert pd.isna(parsed.iloc[3])


def test_nav_validation_and_duplicate_removal() -> None:
    """Verify NAV cleaner removes duplicates and rejects non-positive/invalid/orphan rows."""
    raw_nav = pd.DataFrame(
        {
            "amfi_code": [119551, 119551, 119551, 119551, 999999],
            "date": ["2024-01-02", "2024-01-02", "2024-01-03", "bad-date", "2024-01-04"],
            "nav": [55.10, 55.10, 0.0, 56.0, 42.5],
        }
    )
    result = clean_nav_history(raw_nav, valid_amfi_codes={119551})
    assert len(result.clean_df) == 1
    assert result.clean_df["nav"].iloc[0] == pytest.approx(55.10)
    assert result.stats["duplicates_removed"] == 1
    assert result.stats["rejected_rows"] == 4


def test_transaction_amount_and_duplicate_validation() -> None:
    """Verify transaction cleaner rejects amount <= 0, invalid types, and exact duplicates."""
    raw_tx = pd.DataFrame(
        {
            "investor_id": ["INV000001", "INV000001", "INV000002", "INV000003"],
            "transaction_date": ["2024-05-01", "2024-05-01", "2024-05-02", "2024-05-03"],
            "amfi_code": [119551, 119551, 119551, 119551],
            "transaction_type": ["sip", "sip", "Lumpsum", "InvalidType"],
            "amount_inr": [1000, 1000, -500, 2000],
            "state": ["Maharashtra", "Maharashtra", "Delhi", "Karnataka"],
            "city": ["Mumbai", "Mumbai", "New Delhi", "Bangalore"],
            "city_tier": ["t30", "t30", "T30", "T30"],
            "age_group": ["26-35", "26-35", "36-45", "26-35"],
            "gender": ["Male", "Male", "Female", "Male"],
            "annual_income_lakh": [12.0, 12.0, 18.0, 15.0],
            "payment_mode": ["UPI", "UPI", "Net Banking", "Mandate"],
            "kyc_status": ["verified", "verified", "Pending", "Verified"],
        }
    )
    result = clean_transactions(raw_tx, valid_amfi_codes={119551})
    assert len(result.clean_df) == 1
    assert result.clean_df["transaction_type"].iloc[0] == "SIP"
    assert result.clean_df["city_tier"].iloc[0] == "T30"
    assert result.clean_df["kyc_status"].iloc[0] == "Verified"
    assert result.stats["duplicates_removed"] == 1
    assert result.stats["rejected_rows"] == 3


def test_expense_ratio_validation() -> None:
    """Verify expense ratio bounds (0.1%..2.5%) are enforced in fund master and performance cleaners."""
    raw_fm = pd.DataFrame(
        {
            "amfi_code": [119551, 119552, 119553, 119554],
            "fund_house": ["SBI Mutual Fund"] * 4,
            "scheme_name": ["Scheme A", "Scheme B", "Scheme C", "Scheme D"],
            "category": ["Equity"] * 4,
            "sub_category": ["Large Cap"] * 4,
            "plan": ["Direct", "Regular", "Direct", "Regular"],
            "launch_date": ["2013-01-01"] * 4,
            "benchmark": ["NIFTY 100 TRI"] * 4,
            "expense_ratio_pct": [0.66, 0.05, -0.10, 2.80],
            "exit_load_pct": [1.0, 1.0, 1.0, 1.0],
            "min_sip_amount": [500, 500, 500, 500],
            "min_lumpsum_amount": [1000, 1000, 1000, 1000],
            "fund_manager": ["Manager A"] * 4,
            "risk_category": ["Moderate"] * 4,
            "sebi_category_code": ["EC01"] * 4,
        }
    )
    fm_res = clean_fund_master(raw_fm)
    assert len(fm_res.clean_df) == 1
    assert fm_res.clean_df["amfi_code"].iloc[0] == 119551
    assert fm_res.stats["rejected_rows"] == 3

    raw_perf = pd.DataFrame(
        {
            "amfi_code": [119551, 119552, 119553],
            "scheme_name": ["Scheme A", "Scheme B", "Scheme C"],
            "fund_house": ["SBI Mutual Fund"] * 3,
            "category": ["Large Cap"] * 3,
            "plan": ["Direct", "Regular", "Direct"],
            "return_1yr_pct": [15.0, 12.0, 11.0],
            "return_3yr_pct": [14.0, 11.0, 10.0],
            "return_5yr_pct": [13.0, 10.0, 9.0],
            "benchmark_3yr_pct": [12.0, 10.0, 9.0],
            "alpha": [1.5, 0.8, 0.5],
            "beta": [0.9, 0.9, 0.9],
            "sharpe_ratio": [1.1, 0.9, 0.8],
            "sortino_ratio": [1.4, 1.1, 1.0],
            "std_dev_ann_pct": [14.0, 15.0, 15.0],
            "max_drawdown_pct": [-18.0, -20.0, -21.0],
            "aum_crore": [5000, 3000, 2500],
            "expense_ratio_pct": [0.66, 0.08, 2.75],
            "morningstar_rating": [4, 3, 3],
            "risk_grade": ["Moderate", "Moderate", "Moderate"],
        }
    )
    perf_res = clean_scheme_performance(raw_perf)
    assert len(perf_res.clean_df) == 1
    assert perf_res.clean_df["amfi_code"].iloc[0] == 119551
    assert perf_res.stats["rejected_rows"] == 2
