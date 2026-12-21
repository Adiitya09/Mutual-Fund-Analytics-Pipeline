"""Cleaning and validation logic for NAV history and live NAV audit files."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from src.cleaning.other_cleaners import (
    CleaningResult,
    coerce_amfi_code,
    collect_rejections,
    deduplicate_dataframe,
    finalize_cleaning_result,
    parse_standard_dates,
    strip_string_columns,
)
from src.config.settings import RAW_DATA_DIR, REJECTED_DATA_DIR
from src.utils.logger import get_logger


def clean_nav_history(
    df: pd.DataFrame,
    valid_amfi_codes: set[int] | None = None,
    date_format: str | None = "%Y-%m-%d",
    dayfirst: bool = False,
) -> CleaningResult:
    """Clean historical NAV data: validate AMFI codes, dates, positive NAVs, and deduplicate."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)

    code_col = "amfi_code" if "amfi_code" in work.columns else "scheme_code"
    work[code_col] = coerce_amfi_code(work[code_col])
    work["date"] = parse_standard_dates(work["date"], fmt=date_format, dayfirst=dayfirst)
    work["nav"] = pd.to_numeric(work["nav"], errors="coerce")

    masks = [
        (work[code_col].isna(), f"Invalid or missing {code_col}"),
        (work["date"].isna(), "Invalid or missing date"),
        (work["nav"].isna() | (work["nav"] <= 0), "Invalid or non-positive NAV (<= 0)"),
    ]
    if valid_amfi_codes is not None:
        masks.append((~work[code_col].isin(valid_amfi_codes), "Orphan amfi_code not in fund_master"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df[code_col] = valid_df[code_col].astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values([code_col, "date"]),
        subset=[code_col, "date"],
        reason_label=f"Duplicate ({code_col}, date)",
    )
    if dup_cnt:
        reason_counts[f"Duplicate ({code_col}, date)"] = dup_cnt

    return finalize_cleaning_result(
        "02_nav_history",
        raw_rows,
        valid_df,
        [invalid_df, dup_df],
        reason_counts,
        dup_cnt,
        nulls_detected=nulls_detected,
    )


def audit_live_nav_rejections(
    raw_dir: Path = RAW_DATA_DIR,
    rejected_dir: Path = REJECTED_DATA_DIR,
    logger: logging.Logger | None = None,
) -> pd.DataFrame:
    """Audit raw live MFAPI NAV CSVs and quarantine invalid rows (`nav <= 0` / bad dates).

    Preserves Day 1's existing `data/processed/live_nav_*_clean.csv` files unaltered while
    capturing invalid live records (such as zero-NAV rows) into `data/rejected/live_nav_rejected.csv`.
    """
    log = logger or get_logger("src.cleaning.nav_cleaner")
    live_files = sorted(raw_dir.glob("live_nav_*_raw.csv"))
    rejected_parts: list[pd.DataFrame] = []

    for csv_path in live_files:
        raw_df = pd.read_csv(csv_path)
        res = clean_nav_history(raw_df, valid_amfi_codes=None, date_format="%d-%m-%Y", dayfirst=True)
        if not res.rejected_df.empty:
            rej = res.rejected_df.copy()
            rej.insert(0, "source_file", csv_path.name)
            rejected_parts.append(rej)

    if rejected_parts:
        combined = pd.concat(rejected_parts, ignore_index=True)
        rejected_dir.mkdir(parents=True, exist_ok=True)
        out_path = rejected_dir / "live_nav_rejected.csv"
        combined.to_csv(out_path, index=False)
        log.warning("Quarantined %d invalid live NAV row(s) -> %s", len(combined), out_path.name)
        return combined

    return pd.DataFrame()
