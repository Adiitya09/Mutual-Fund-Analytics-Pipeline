"""Cleaning and validation logic for `07_scheme_performance.csv`."""

from __future__ import annotations

import pandas as pd

from src.cleaning.other_cleaners import (
    CleaningResult,
    coerce_amfi_code,
    collect_rejections,
    deduplicate_dataframe,
    finalize_cleaning_result,
    strip_string_columns,
)


def clean_scheme_performance(
    df: pd.DataFrame,
    valid_amfi_codes: set[int] | None = None,
    fund_master_df: pd.DataFrame | None = None,
) -> CleaningResult:
    """Clean and validate scheme performance metrics, expense ratios, ratings, and risk bounds."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)

    work["amfi_code"] = coerce_amfi_code(work["amfi_code"])
    work["plan"] = work["plan"].str.title()

    numeric_cols = [
        "return_1yr_pct",
        "return_3yr_pct",
        "return_5yr_pct",
        "benchmark_3yr_pct",
        "alpha",
        "beta",
        "sharpe_ratio",
        "sortino_ratio",
        "std_dev_ann_pct",
        "max_drawdown_pct",
        "aum_crore",
        "expense_ratio_pct",
        "morningstar_rating",
    ]
    for col in numeric_cols:
        work[col] = pd.to_numeric(work[col], errors="coerce")

    return_cols = ("return_1yr_pct", "return_3yr_pct", "return_5yr_pct", "benchmark_3yr_pct", "alpha", "beta", "sharpe_ratio", "sortino_ratio")
    masks = [
        (work["amfi_code"].isna(), "Invalid or missing amfi_code"),
        (work["scheme_name"].isna() | work["fund_house"].isna(), "Missing scheme_name or fund_house"),
        (~work["plan"].isin(["Regular", "Direct"]), "Invalid plan type"),
        (
            work[list(return_cols)].isna().any(axis=1),
            "Missing or non-numeric return/risk metrics",
        ),
        (
            work["expense_ratio_pct"].isna() | (work["expense_ratio_pct"] < 0.1) | (work["expense_ratio_pct"] > 2.5),
            "Invalid expense_ratio_pct (must be 0.1..2.5)",
        ),
        (work["std_dev_ann_pct"].isna() | (work["std_dev_ann_pct"] <= 0), "Non-positive std_dev_ann_pct"),
        (work["aum_crore"].isna() | (work["aum_crore"] <= 0), "Non-positive aum_crore"),
        (work["max_drawdown_pct"].isna() | (work["max_drawdown_pct"] > 0), "Invalid max_drawdown_pct (> 0)"),
        (
            work["morningstar_rating"].isna() | (~work["morningstar_rating"].isin([1, 2, 3, 4, 5])),
            "Invalid morningstar_rating (must be 1..5)",
        ),
    ]
    if valid_amfi_codes is not None:
        masks.append((~work["amfi_code"].isin(valid_amfi_codes), "Orphan amfi_code not in fund_master"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df["amfi_code"] = valid_df["amfi_code"].astype("int64")
    valid_df["aum_crore"] = valid_df["aum_crore"].round().astype("int64")
    valid_df["morningstar_rating"] = valid_df["morningstar_rating"].astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values("amfi_code"),
        subset=["amfi_code"],
        reason_label="Duplicate amfi_code in scheme_performance",
    )
    if dup_cnt:
        reason_counts["Duplicate amfi_code"] = dup_cnt

    warnings: list[str] = []
    if fund_master_df is not None and not valid_df.empty:
        merged = valid_df.merge(
            fund_master_df[["amfi_code", "category", "sub_category", "expense_ratio_pct"]],
            on="amfi_code",
            suffixes=("_perf", "_master"),
        )
        if not merged.empty:
            subcat_mismatch = int((merged["category_perf"] != merged["sub_category"]).sum())
            if subcat_mismatch == 0 and (merged["category_perf"] != merged["category_master"]).any():
                warnings.append(
                    "Column `category` in 07_scheme_performance stores sub-categories matching 01_fund_master.sub_category"
                )
            exp_diff = int((merged["expense_ratio_pct_perf"] != merged["expense_ratio_pct_master"]).sum())
            if exp_diff:
                warnings.append(f"{exp_diff} schemes have expense_ratio_pct diffs vs fund_master")

    return finalize_cleaning_result(
        "07_scheme_performance",
        raw_rows,
        valid_df,
        [invalid_df, dup_df],
        reason_counts,
        dup_cnt,
        warnings,
        nulls_detected,
    )
