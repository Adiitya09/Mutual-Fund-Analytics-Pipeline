"""Shared cleaning primitives and cleaners for fund master and macro/holdings datasets."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.config.settings import PROCESSED_DATA_DIR, REJECTED_DATA_DIR
from src.utils.logger import get_logger

_NULL_STRINGS = {"", "nan", "none", "null", "na", "n/a"}


@dataclass
class CleaningResult:
    """Container holding cleaned data, quarantined rows, and audit metrics."""

    dataset_name: str
    clean_df: pd.DataFrame
    rejected_df: pd.DataFrame
    stats: dict[str, Any] = field(default_factory=dict)


def strip_string_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace on object/string columns and normalize null placeholders."""
    cleaned = df.copy()
    for col in cleaned.select_dtypes(include=["object", "string"]).columns:
        series = cleaned[col].astype(object)
        mask = series.notna()
        stripped = series.loc[mask].astype(str).str.strip()
        is_placeholder = stripped.str.lower().isin(_NULL_STRINGS)
        cleaned.loc[mask, col] = stripped.where(~is_placeholder, None)
    return cleaned


def parse_standard_dates(
    series: pd.Series,
    fmt: str | None = "%Y-%m-%d",
    dayfirst: bool = False,
) -> pd.Series:
    """Parse a date series into normalized `YYYY-MM-DD` strings (`NaN` for invalid dates)."""
    if fmt:
        parsed = pd.to_datetime(series, format=fmt, errors="coerce")
        fallback_mask = series.notna() & parsed.isna()
        if fallback_mask.any():
            parsed.loc[fallback_mask] = pd.to_datetime(
                series.loc[fallback_mask],
                errors="coerce",
                dayfirst=dayfirst,
            )
    else:
        parsed = pd.to_datetime(series, errors="coerce", dayfirst=dayfirst)
    return parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), None)


def coerce_amfi_code(series: pd.Series) -> pd.Series:
    """Coerce AMFI scheme codes to nullable `Int64`, setting invalid values to `<NA>`."""
    numeric = pd.to_numeric(series, errors="coerce")
    valid_int = numeric.notna() & (numeric > 0) & (numeric % 1 == 0)
    result = pd.Series(pd.NA, index=series.index, dtype="Int64")
    result.loc[valid_int] = numeric.loc[valid_int].astype("int64")
    return result


def collect_rejections(
    df: pd.DataFrame,
    invalid_masks: list[tuple[pd.Series, str]],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Split a DataFrame into valid and rejected rows using boolean failure masks.

    Args:
        df: Source DataFrame.
        invalid_masks: List of `(boolean_failure_mask, reason_label)` tuples.

    Returns:
        Tuple of `(valid_df, rejected_df_with_reason, reason_counts)`.
    """
    reasons: dict[int, list[str]] = {idx: [] for idx in df.index}
    reason_counts: dict[str, int] = {}

    for mask, label in invalid_masks:
        aligned = mask.fillna(True).astype(bool)
        count = int(aligned.sum())
        if count > 0:
            reason_counts[label] = count
            for idx in df.index[aligned]:
                reasons[idx].append(label)

    failed_indices = [idx for idx, r in reasons.items() if r]
    if not failed_indices:
        empty_rejected = df.iloc[0:0].copy()
        empty_rejected["rejection_reason"] = pd.Series(dtype="object")
        return df.copy(), empty_rejected, {}

    failed_mask = df.index.isin(failed_indices)
    valid_df = df.loc[~failed_mask].copy()
    rejected_df = df.loc[failed_mask].copy()
    rejected_df["rejection_reason"] = [
        "; ".join(reasons[idx]) for idx in rejected_df.index
    ]
    return valid_df, rejected_df, reason_counts


def deduplicate_dataframe(
    df: pd.DataFrame,
    subset: list[str] | None,
    reason_label: str = "Duplicate record",
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Remove duplicate rows and return removed duplicates tagged with a rejection reason."""
    dup_mask = df.duplicated(subset=subset, keep="first")
    dup_count = int(dup_mask.sum())
    if dup_count == 0:
        empty_dups = df.iloc[0:0].copy()
        empty_dups["rejection_reason"] = pd.Series(dtype="object")
        return df.copy(), empty_dups, 0

    clean_df = df.loc[~dup_mask].copy()
    dup_df = df.loc[dup_mask].copy()
    dup_df["rejection_reason"] = reason_label
    return clean_df, dup_df, dup_count


def finalize_cleaning_result(
    dataset_name: str,
    raw_rows: int,
    valid_df: pd.DataFrame,
    rejected_frames: list[pd.DataFrame],
    reason_counts: dict[str, int],
    duplicates_removed: int,
    warnings: list[str] | None = None,
    nulls_detected: int = 0,
) -> CleaningResult:
    """Assemble a uniform CleaningResult with summary metrics."""
    non_empty = [f for f in rejected_frames if not f.empty]
    if non_empty:
        rejected_df = pd.concat(non_empty, ignore_index=True)
    else:
        rejected_df = valid_df.iloc[0:0].copy()
        rejected_df["rejection_reason"] = pd.Series(dtype="object")

    clean_df = valid_df.reset_index(drop=True)
    stats = {
        "dataset": dataset_name,
        "raw_rows": int(raw_rows),
        "clean_rows": int(len(clean_df)),
        "rejected_rows": int(len(rejected_df)),
        "duplicates_removed": int(duplicates_removed),
        "nulls_detected": int(nulls_detected),
        "rejection_breakdown": reason_counts,
        "warnings": warnings or [],
    }
    return CleaningResult(
        dataset_name=dataset_name,
        clean_df=clean_df,
        rejected_df=rejected_df,
        stats=stats,
    )


def save_cleaning_result(
    result: CleaningResult,
    processed_filename: str,
    processed_dir: Path = PROCESSED_DATA_DIR,
    rejected_dir: Path = REJECTED_DATA_DIR,
    rejected_filename: str | None = None,
    logger: logging.Logger | None = None,
) -> tuple[Path, Path | None]:
    """Persist cleaned CSV to `data/processed/` and quarantined rows (if any) to `data/rejected/`."""
    log = logger or get_logger("src.cleaning")
    processed_dir.mkdir(parents=True, exist_ok=True)
    out_path = processed_dir / processed_filename
    result.clean_df.to_csv(out_path, index=False)

    rej_path: Path | None = None
    if not result.rejected_df.empty:
        rejected_dir.mkdir(parents=True, exist_ok=True)
        rej_name = rejected_filename or processed_filename.replace("_clean.csv", "_rejected.csv")
        rej_path = rejected_dir / rej_name
        result.rejected_df.to_csv(rej_path, index=False)
        log.warning(
            "Saved %d rejected rows for %s -> %s",
            len(result.rejected_df),
            result.dataset_name,
            rej_path,
        )

    log.info(
        "Cleaned %-24s | raw=%d, clean=%d, rejected=%d, dups=%d -> %s",
        result.dataset_name,
        result.stats["raw_rows"],
        result.stats["clean_rows"],
        result.stats["rejected_rows"],
        result.stats["duplicates_removed"],
        out_path.name,
    )
    return out_path, rej_path


def clean_fund_master(df: pd.DataFrame) -> CleaningResult:
    """Clean and validate `01_fund_master.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)

    work["amfi_code"] = coerce_amfi_code(work["amfi_code"])
    work["launch_date"] = parse_standard_dates(work["launch_date"])
    for num_col in ("expense_ratio_pct", "exit_load_pct"):
        work[num_col] = pd.to_numeric(work[num_col], errors="coerce")
    for int_col in ("min_sip_amount", "min_lumpsum_amount"):
        work[int_col] = pd.to_numeric(work[int_col], errors="coerce")

    work["plan"] = work["plan"].str.title()
    work["category"] = work["category"].str.title()

    masks = [
        (work["amfi_code"].isna(), "Invalid or missing amfi_code"),
        (work["fund_house"].isna() | work["scheme_name"].isna(), "Missing fund_house or scheme_name"),
        (work["category"].isna() | work["sub_category"].isna(), "Missing category or sub_category"),
        (~work["plan"].isin(["Regular", "Direct"]), "Invalid plan type"),
        (work["launch_date"].isna(), "Invalid launch_date"),
        (
            work["expense_ratio_pct"].isna() | (work["expense_ratio_pct"] < 0.1) | (work["expense_ratio_pct"] > 2.5),
            "Invalid expense_ratio_pct (must be 0.1..2.5)",
        ),
        (work["exit_load_pct"].isna() | (work["exit_load_pct"] < 0), "Negative or missing exit_load_pct"),
        (work["min_sip_amount"].isna() | (work["min_sip_amount"] <= 0), "Non-positive min_sip_amount"),
        (work["min_lumpsum_amount"].isna() | (work["min_lumpsum_amount"] <= 0), "Non-positive min_lumpsum_amount"),
    ]

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df["amfi_code"] = valid_df["amfi_code"].astype("int64")
    valid_df["min_sip_amount"] = valid_df["min_sip_amount"].astype("int64")
    valid_df["min_lumpsum_amount"] = valid_df["min_lumpsum_amount"].astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values("amfi_code"),
        subset=["amfi_code"],
        reason_label="Duplicate amfi_code in fund_master",
    )
    if dup_cnt:
        reason_counts["Duplicate amfi_code"] = dup_cnt

    return finalize_cleaning_result(
        "01_fund_master", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, nulls_detected=nulls_detected
    )


def clean_aum_by_fund_house(
    df: pd.DataFrame,
    valid_fund_houses: set[str] | None = None,
) -> CleaningResult:
    """Clean and validate `03_aum_by_fund_house.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    work["date"] = parse_standard_dates(work["date"])
    work["aum_lakh_crore"] = pd.to_numeric(work["aum_lakh_crore"], errors="coerce")
    work["aum_crore"] = pd.to_numeric(work["aum_crore"], errors="coerce")
    work["num_schemes"] = pd.to_numeric(work["num_schemes"], errors="coerce")

    masks = [
        (work["date"].isna(), "Invalid date"),
        (work["fund_house"].isna(), "Missing fund_house"),
        (work["aum_lakh_crore"].isna() | (work["aum_lakh_crore"] < 0), "Invalid aum_lakh_crore"),
        (work["aum_crore"].isna() | (work["aum_crore"] < 0), "Invalid aum_crore"),
        (work["num_schemes"].isna() | (work["num_schemes"] <= 0), "Non-positive num_schemes"),
    ]
    if valid_fund_houses:
        masks.append((~work["fund_house"].isin(valid_fund_houses), "Unknown fund_house not in fund_master"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df["aum_crore"] = valid_df["aum_crore"].round().astype("int64")
    valid_df["num_schemes"] = valid_df["num_schemes"].round().astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values(["date", "fund_house"]),
        subset=["date", "fund_house"],
        reason_label="Duplicate (date, fund_house)",
    )
    if dup_cnt:
        reason_counts["Duplicate (date, fund_house)"] = dup_cnt

    warnings: list[str] = []
    if not valid_df.empty:
        diff = (valid_df["aum_lakh_crore"] * 100000.0 - valid_df["aum_crore"]).abs()
        mismatch = int((diff > 100.0).sum())
        if mismatch:
            warnings.append(f"{mismatch} rows have aum_lakh_crore*1e5 vs aum_crore diff > 100")

    return finalize_cleaning_result(
        "03_aum_by_fund_house", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, warnings, nulls_detected
    )


def clean_monthly_sip_inflows(df: pd.DataFrame) -> CleaningResult:
    """Clean and validate `04_monthly_sip_inflows.csv`, preserving 2022 null YoY rows."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    parsed_month = pd.to_datetime(work["month"], format="%Y-%m", errors="coerce")
    work["month"] = parsed_month.dt.strftime("%Y-%m").where(parsed_month.notna(), None)

    for col in ("sip_inflow_crore", "active_sip_accounts_crore", "new_sip_accounts_lakh", "sip_aum_lakh_crore", "yoy_growth_pct"):
        work[col] = pd.to_numeric(work[col], errors="coerce")

    masks = [
        (work["month"].isna(), "Invalid YYYY-MM month"),
        (work["sip_inflow_crore"].isna() | (work["sip_inflow_crore"] < 0), "Invalid sip_inflow_crore"),
        (work["active_sip_accounts_crore"].isna() | (work["active_sip_accounts_crore"] < 0), "Invalid active_sip_accounts_crore"),
        (work["new_sip_accounts_lakh"].isna() | (work["new_sip_accounts_lakh"] < 0), "Invalid new_sip_accounts_lakh"),
        (work["sip_aum_lakh_crore"].isna() | (work["sip_aum_lakh_crore"] < 0), "Invalid sip_aum_lakh_crore"),
    ]
    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values("month"),
        subset=["month"],
        reason_label="Duplicate month",
    )
    if dup_cnt:
        reason_counts["Duplicate month"] = dup_cnt

    warnings: list[str] = []
    null_yoy = int(valid_df["yoy_growth_pct"].isna().sum())
    if null_yoy:
        warnings.append(f"{null_yoy} rows have NULL yoy_growth_pct (expected 2022 baseline without 2021 history)")
    if not valid_df.empty:
        q1, q3 = valid_df["new_sip_accounts_lakh"].quantile([0.25, 0.75])
        upper = float(q3 + 3.0 * (q3 - q1))
        outliers = valid_df[valid_df["new_sip_accounts_lakh"] > upper]
        if not outliers.empty:
            months = ", ".join(outliers["month"].tolist())
            warnings.append(f"Preserved upper outlier(s) in new_sip_accounts_lakh (> {upper:.2f}) at month(s): {months}")

    return finalize_cleaning_result(
        "04_monthly_sip_inflows", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, warnings, nulls_detected
    )


def clean_category_inflows(df: pd.DataFrame) -> CleaningResult:
    """Clean and validate `05_category_inflows.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    parsed_month = pd.to_datetime(work["month"], format="%Y-%m", errors="coerce")
    work["month"] = parsed_month.dt.strftime("%Y-%m").where(parsed_month.notna(), None)
    work["net_inflow_crore"] = pd.to_numeric(work["net_inflow_crore"], errors="coerce")

    masks = [
        (work["month"].isna(), "Invalid YYYY-MM month"),
        (work["category"].isna(), "Missing category"),
        (work["net_inflow_crore"].isna(), "Missing or non-numeric net_inflow_crore"),
    ]
    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values(["month", "category"]),
        subset=["month", "category"],
        reason_label="Duplicate (month, category)",
    )
    if dup_cnt:
        reason_counts["Duplicate (month, category)"] = dup_cnt

    return finalize_cleaning_result(
        "05_category_inflows", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, nulls_detected=nulls_detected
    )


def clean_industry_folio_count(df: pd.DataFrame) -> CleaningResult:
    """Clean and validate `06_industry_folio_count.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    parsed_month = pd.to_datetime(work["month"], format="%Y-%m", errors="coerce")
    work["month"] = parsed_month.dt.strftime("%Y-%m").where(parsed_month.notna(), None)

    folio_cols = [
        "total_folios_crore",
        "equity_folios_crore",
        "debt_folios_crore",
        "hybrid_folios_crore",
        "others_folios_crore",
    ]
    for col in folio_cols:
        work[col] = pd.to_numeric(work[col], errors="coerce")

    masks = [(work["month"].isna(), "Invalid YYYY-MM month")]
    for col in folio_cols:
        masks.append((work[col].isna() | (work[col] < 0), f"Invalid or negative {col}"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values("month"),
        subset=["month"],
        reason_label="Duplicate month",
    )
    if dup_cnt:
        reason_counts["Duplicate month"] = dup_cnt

    warnings: list[str] = []
    if not valid_df.empty:
        part_sum = (
            valid_df["equity_folios_crore"]
            + valid_df["debt_folios_crore"]
            + valid_df["hybrid_folios_crore"]
            + valid_df["others_folios_crore"]
        )
        diff = (valid_df["total_folios_crore"] - part_sum).abs()
        rounding_diffs = int((diff > 1e-6).sum())
        if rounding_diffs:
            warnings.append(
                f"{rounding_diffs}/{len(valid_df)} rows show source 2-decimal rounding variance (max {diff.max():.4f} cr) vs component sum"
            )

    return finalize_cleaning_result(
        "06_industry_folio_count", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, warnings, nulls_detected
    )


def clean_portfolio_holdings(
    df: pd.DataFrame,
    valid_amfi_codes: set[int] | None = None,
) -> CleaningResult:
    """Clean and validate `09_portfolio_holdings.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    work["amfi_code"] = coerce_amfi_code(work["amfi_code"])
    work["portfolio_date"] = parse_standard_dates(work["portfolio_date"])
    for col in ("weight_pct", "market_value_cr", "current_price_inr"):
        work[col] = pd.to_numeric(work[col], errors="coerce")

    masks = [
        (work["amfi_code"].isna(), "Invalid or missing amfi_code"),
        (work["stock_symbol"].isna() | work["stock_name"].isna() | work["sector"].isna(), "Missing stock metadata"),
        (work["portfolio_date"].isna(), "Invalid portfolio_date"),
        (work["weight_pct"].isna() | (work["weight_pct"] <= 0) | (work["weight_pct"] > 100), "Invalid weight_pct"),
        (work["market_value_cr"].isna() | (work["market_value_cr"] <= 0), "Non-positive market_value_cr"),
        (work["current_price_inr"].isna() | (work["current_price_inr"] <= 0), "Non-positive current_price_inr"),
    ]
    if valid_amfi_codes:
        masks.append((~work["amfi_code"].isin(valid_amfi_codes), "Orphan amfi_code not in fund_master"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df["amfi_code"] = valid_df["amfi_code"].astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values(["amfi_code", "weight_pct"], ascending=[True, False]),
        subset=["amfi_code", "stock_symbol", "portfolio_date"],
        reason_label="Duplicate (amfi_code, stock_symbol, portfolio_date)",
    )
    if dup_cnt:
        reason_counts["Duplicate holding key"] = dup_cnt

    warnings: list[str] = []
    if not valid_df.empty:
        high_weight = int((valid_df["weight_pct"] > 25.0).sum())
        if high_weight:
            warnings.append(f"{high_weight} holdings exceed 25% single-stock weight (preserved authentic source values)")

    return finalize_cleaning_result(
        "09_portfolio_holdings", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, warnings, nulls_detected
    )


def clean_benchmark_indices(df: pd.DataFrame) -> CleaningResult:
    """Clean and validate `10_benchmark_indices.csv`."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)
    work["date"] = parse_standard_dates(work["date"])
    work["close_value"] = pd.to_numeric(work["close_value"], errors="coerce")

    masks = [
        (work["date"].isna(), "Invalid date"),
        (work["index_name"].isna(), "Missing index_name"),
        (work["close_value"].isna() | (work["close_value"] <= 0), "Non-positive close_value"),
    ]
    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values(["index_name", "date"]),
        subset=["date", "index_name"],
        reason_label="Duplicate (date, index_name)",
    )
    if dup_cnt:
        reason_counts["Duplicate (date, index_name)"] = dup_cnt

    return finalize_cleaning_result(
        "10_benchmark_indices", raw_rows, valid_df, [invalid_df, dup_df], reason_counts, dup_cnt, nulls_detected=nulls_detected
    )
