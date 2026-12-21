"""Cleaning and validation logic for `08_investor_transactions.csv`."""

from __future__ import annotations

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

VALID_TRANSACTION_TYPES = {"SIP", "Lumpsum", "Redemption"}
VALID_CITY_TIERS = {"T30", "B30"}
VALID_KYC_STATUSES = {"Verified", "Pending"}


def _normalize_tx_type(value: object) -> object:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip().lower()
    mapping = {"sip": "SIP", "lumpsum": "Lumpsum", "redemption": "Redemption"}
    return mapping.get(text, str(value).strip())


def clean_transactions(
    df: pd.DataFrame,
    valid_amfi_codes: set[int] | None = None,
    fund_master_df: pd.DataFrame | None = None,
) -> CleaningResult:
    """Clean investor transactions: dates, AMFI FK, positive amounts, enums, and exact duplicates."""
    raw_rows = len(df)
    nulls_detected = int(df.isna().sum().sum())
    work = strip_string_columns(df)

    work["amfi_code"] = coerce_amfi_code(work["amfi_code"])
    work["transaction_date"] = parse_standard_dates(work["transaction_date"])
    work["transaction_type"] = work["transaction_type"].apply(_normalize_tx_type)
    work["amount_inr"] = pd.to_numeric(work["amount_inr"], errors="coerce")
    work["annual_income_lakh"] = pd.to_numeric(work["annual_income_lakh"], errors="coerce")
    work["city_tier"] = work["city_tier"].str.upper()
    work["kyc_status"] = work["kyc_status"].str.title()

    masks = [
        (work["investor_id"].isna(), "Missing investor_id"),
        (work["transaction_date"].isna(), "Invalid or missing transaction_date"),
        (work["amfi_code"].isna(), "Invalid or missing amfi_code"),
        (~work["transaction_type"].isin(VALID_TRANSACTION_TYPES), "Invalid transaction_type"),
        (work["amount_inr"].isna() | (work["amount_inr"] <= 0), "Non-positive or missing amount_inr"),
        (work["annual_income_lakh"].isna() | (work["annual_income_lakh"] <= 0), "Invalid annual_income_lakh"),
        (~work["city_tier"].isin(VALID_CITY_TIERS), "Invalid city_tier"),
        (~work["kyc_status"].isin(VALID_KYC_STATUSES), "Invalid kyc_status"),
        (
            work["state"].isna() | work["city"].isna() | work["age_group"].isna() | work["gender"].isna() | work["payment_mode"].isna(),
            "Missing investor demographic or payment metadata",
        ),
    ]
    if valid_amfi_codes is not None:
        masks.append((~work["amfi_code"].isin(valid_amfi_codes), "Orphan amfi_code not in fund_master"))

    valid_df, invalid_df, reason_counts = collect_rejections(work, masks)
    valid_df["amfi_code"] = valid_df["amfi_code"].astype("int64")
    if (valid_df["amount_inr"] % 1 == 0).all():
        valid_df["amount_inr"] = valid_df["amount_inr"].astype("int64")

    valid_df, dup_df, dup_cnt = deduplicate_dataframe(
        valid_df.sort_values(["transaction_date", "investor_id", "amfi_code"]),
        subset=None,
        reason_label="Exact duplicate transaction row",
    )
    if dup_cnt:
        reason_counts["Exact duplicate row"] = dup_cnt

    warnings: list[str] = []
    if fund_master_df is not None and not valid_df.empty and "min_sip_amount" in fund_master_df.columns:
        merged = valid_df.merge(
            fund_master_df[["amfi_code", "min_sip_amount", "min_lumpsum_amount"]],
            on="amfi_code",
            how="left",
        )
        sip_below = int(((merged["transaction_type"] == "SIP") & (merged["amount_inr"] < merged["min_sip_amount"])).sum())
        lump_below = int(((merged["transaction_type"] == "Lumpsum") & (merged["amount_inr"] < merged["min_lumpsum_amount"])).sum())
        if sip_below:
            warnings.append(
                f"{sip_below} SIP transactions have amount_inr below fund_master.min_sip_amount (preserved as valid positive cashflows; soft rule alert)"
            )
        if lump_below:
            warnings.append(f"{lump_below} Lumpsum transactions below min_lumpsum_amount")

    if not valid_df.empty:
        multi_state_cities = valid_df.groupby("city")["state"].nunique()
        ambig_cities = multi_state_cities[multi_state_cities > 1].index.tolist()
        if ambig_cities:
            warnings.append(f"City mapped to multiple states (NCR/border): {ambig_cities}")

    return finalize_cleaning_result(
        "08_investor_transactions",
        raw_rows,
        valid_df,
        [invalid_df, dup_df],
        reason_counts,
        dup_cnt,
        warnings,
        nulls_detected,
    )
