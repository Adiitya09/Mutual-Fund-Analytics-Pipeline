"""Fetch, validate, clean, and persist live mutual fund NAV history from MFAPI.

This script retrieves daily NAV histories for target AMFI scheme codes from
https://api.mfapi.in/mf/<scheme_code>, saves the raw API records under
`data/raw/`, saves cleaned time-series datasets under `data/processed/`,
and outputs a per-scheme and overall request summary.
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API_BASE_URL = "https://api.mfapi.in/mf"
DEFAULT_TIMEOUT_SECONDS = 30

# Relative directories resolved from the project root containing this script.
PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"


@dataclass(frozen=True)
class SchemeTarget:
    """Configuration entry describing a mutual fund scheme to fetch."""

    amfi_code: str
    requested_label: str


TARGET_SCHEMES: tuple[SchemeTarget, ...] = (
    SchemeTarget(amfi_code="125497", requested_label="HDFC Top 100 Direct"),
    SchemeTarget(amfi_code="119551", requested_label="SBI Bluechip"),
    SchemeTarget(amfi_code="120503", requested_label="ICICI Bluechip"),
    SchemeTarget(amfi_code="118632", requested_label="Nippon Large Cap"),
    SchemeTarget(amfi_code="119092", requested_label="Axis Bluechip"),
    SchemeTarget(amfi_code="120841", requested_label="Kotak Bluechip"),
)


class MFAPIError(RuntimeError):
    """Raised when the MFAPI endpoint returns an unusable or invalid payload."""


def configure_logger() -> logging.Logger:
    """Create and configure a concise console logger."""
    logger = logging.getLogger("live_nav_fetch")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(levelname)s | %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


def build_http_session() -> requests.Session:
    """Create a Requests session configured with transient HTTP retries."""
    session = requests.Session()
    retry_strategy = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(
        {
            "Accept": "application/json",
            "User-Agent": "MutualFundAnalyticsPipeline/1.0",
        }
    )
    return session


def fetch_scheme_payload(
    amfi_code: str,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Fetch raw JSON payload for a single AMFI scheme code from MFAPI.

    Args:
        amfi_code: AMFI numeric scheme identifier.
        session: Optional reusable Requests session.
        timeout: Request timeout in seconds.

    Returns:
        Parsed JSON dictionary containing `meta` and `data`.

    Raises:
        MFAPIError: On HTTP errors, connection failures, invalid JSON, or empty data.
    """
    url = f"{API_BASE_URL}/{amfi_code}"
    client = session or build_http_session()

    try:
        response = client.get(url, timeout=timeout)
        response.raise_for_status()
    except requests.exceptions.Timeout as exc:
        raise MFAPIError(f"Request timed out for AMFI code {amfi_code} ({url}): {exc}") from exc
    except requests.exceptions.ConnectionError as exc:
        raise MFAPIError(f"Connection error for AMFI code {amfi_code} ({url}): {exc}") from exc
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise MFAPIError(
            f"HTTP {status_code} error for AMFI code {amfi_code} ({url}): {exc}"
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise MFAPIError(f"Request failed for AMFI code {amfi_code} ({url}): {exc}") from exc

    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError) as exc:
        raise MFAPIError(f"Invalid JSON received for AMFI code {amfi_code}: {exc}") from exc

    if not isinstance(payload, dict):
        raise MFAPIError(f"Unexpected JSON root type for AMFI code {amfi_code}: {type(payload).__name__}")

    api_status = str(payload.get("status", "")).upper()
    if api_status == "FAIL":
        raise MFAPIError(f"MFAPI returned FAIL status for AMFI code {amfi_code}")

    meta = payload.get("meta")
    records = payload.get("data")
    if not isinstance(meta, dict) or not isinstance(records, list) or len(records) == 0:
        raise MFAPIError(
            f"Missing or empty 'meta'/'data' fields in API response for AMFI code {amfi_code}"
        )

    return payload


def parse_scheme_response(
    payload: dict[str, Any],
    requested_code: str,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Extract scheme metadata and raw NAV history records into a DataFrame.

    Args:
        payload: JSON dictionary returned by MFAPI.
        requested_code: Requested AMFI scheme code used as fallback metadata.

    Returns:
        Tuple of (metadata dictionary, raw DataFrame preserving raw API strings).
    """
    raw_meta = payload.get("meta", {})
    scheme_code = str(raw_meta.get("scheme_code") or requested_code).strip()
    scheme_name = str(raw_meta.get("scheme_name") or "").strip()
    fund_house = str(raw_meta.get("fund_house") or "").strip()
    scheme_category = str(raw_meta.get("scheme_category") or "").strip()
    scheme_type = str(raw_meta.get("scheme_type") or "").strip()

    metadata = {
        "scheme_code": scheme_code,
        "scheme_name": scheme_name,
        "fund_house": fund_house,
        "scheme_category": scheme_category,
        "scheme_type": scheme_type,
        "isin_growth": raw_meta.get("isin_growth"),
        "isin_div_reinvestment": raw_meta.get("isin_div_reinvestment"),
    }

    records = payload.get("data", [])
    raw_df = pd.DataFrame(records)
    if raw_df.empty or "date" not in raw_df.columns or "nav" not in raw_df.columns:
        raise MFAPIError(f"API 'data' payload lacks required 'date'/'nav' columns for {scheme_code}")

    raw_df = raw_df[["date", "nav"]].copy()
    raw_df.insert(0, "scheme_name", scheme_name)
    raw_df.insert(0, "scheme_code", scheme_code)
    raw_df["fund_house"] = fund_house
    raw_df["scheme_category"] = scheme_category
    raw_df["scheme_type"] = scheme_type
    raw_df["isin_growth"] = metadata["isin_growth"]
    raw_df["isin_div_reinvestment"] = metadata["isin_div_reinvestment"]

    return metadata, raw_df


def clean_nav_dataframe(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Parse dates and numeric NAV values, inspect anomalies, and deduplicate.

    Args:
        raw_df: Raw NAV DataFrame extracted from the API payload.

    Returns:
        Tuple of (cleaned chronological DataFrame, data quality statistics dict).
    """
    df = raw_df.copy()

    raw_null_dates = int(df["date"].isna().sum())
    raw_null_navs = int(df["nav"].isna().sum())

    # MFAPI returns DD-MM-YYYY strings; fallback handles mixed formats cleanly.
    parsed_dates = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    if parsed_dates.isna().all() and not df["date"].isna().all():
        parsed_dates = pd.to_datetime(df["date"], errors="coerce", dayfirst=True)

    df["date"] = parsed_dates
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")

    invalid_dates_after_parse = int(df["date"].isna().sum())
    invalid_navs_after_parse = int(df["nav"].isna().sum())
    non_positive_navs = int((df["nav"] <= 0).sum())

    valid_mask = df["date"].notna() & df["nav"].notna()
    dropped_invalid_rows = int((~valid_mask).sum())
    df = df.loc[valid_mask].copy()

    duplicate_date_count = int(df.duplicated(subset=["scheme_code", "date"]).sum())
    if duplicate_date_count > 0:
        df = df.drop_duplicates(subset=["scheme_code", "date"], keep="first")

    df = df.sort_values(by="date", ascending=True).reset_index(drop=True)
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")

    stats = {
        "raw_records": int(len(raw_df)),
        "raw_null_dates": raw_null_dates,
        "raw_null_navs": raw_null_navs,
        "invalid_dates_total": invalid_dates_after_parse,
        "invalid_navs_total": invalid_navs_after_parse,
        "non_positive_navs": non_positive_navs,
        "dropped_invalid_rows": dropped_invalid_rows,
        "duplicates_removed": duplicate_date_count,
        "clean_records": int(len(df)),
    }
    return df, stats


def process_scheme(
    target: SchemeTarget,
    raw_dir: Path,
    processed_dir: Path,
    session: requests.Session,
    logger: logging.Logger,
) -> dict[str, Any]:
    """Fetch, validate, clean, and save raw and processed CSVs for one scheme."""
    raw_path = raw_dir / f"live_nav_{target.amfi_code}_raw.csv"
    clean_path = processed_dir / f"live_nav_{target.amfi_code}_clean.csv"

    try:
        payload = fetch_scheme_payload(target.amfi_code, session=session)
        metadata, raw_df = parse_scheme_response(payload, requested_code=target.amfi_code)
        clean_df, stats = clean_nav_dataframe(raw_df)

        if clean_df.empty:
            raise MFAPIError(f"All fetched records failed validation for {target.amfi_code}")

        raw_dir.mkdir(parents=True, exist_ok=True)
        processed_dir.mkdir(parents=True, exist_ok=True)

        raw_df.to_csv(raw_path, index=False)
        clean_df.to_csv(clean_path, index=False)

        latest_row = clean_df.iloc[-1]
        latest_date = str(latest_row["date"])
        latest_nav = float(latest_row["nav"])

        # Highlight when the API's official scheme name differs from the prompt label.
        name_mismatch = (
            target.requested_label.lower().split()[0] not in metadata["scheme_name"].lower()
        )
        if name_mismatch:
            logger.warning(
                "Code %s: Requested label '%s' differs from API scheme_name '%s' (%s)",
                target.amfi_code,
                target.requested_label,
                metadata["scheme_name"],
                metadata["fund_house"],
            )

        logger.info(
            "Fetched %s | API Name: %s | Records: %d raw / %d clean | Missing/Invalid dropped: %d | Duplicates removed: %d | Latest NAV: %.4f on %s",
            metadata["scheme_code"],
            metadata["scheme_name"],
            stats["raw_records"],
            stats["clean_records"],
            stats["dropped_invalid_rows"],
            stats["duplicates_removed"],
            latest_nav,
            latest_date,
        )

        return {
            "amfi_code": metadata["scheme_code"],
            "requested_label": target.requested_label,
            "api_scheme_name": metadata["scheme_name"],
            "api_fund_house": metadata["fund_house"],
            "status": "SUCCESS",
            "records_fetched": stats["raw_records"],
            "records_cleaned": stats["clean_records"],
            "dropped_invalid_rows": stats["dropped_invalid_rows"],
            "duplicates_removed": stats["duplicates_removed"],
            "latest_nav_date": latest_date,
            "latest_nav": latest_nav,
            "raw_file": str(raw_path.relative_to(PROJECT_ROOT)),
            "processed_file": str(clean_path.relative_to(PROJECT_ROOT)),
            "error": "",
        }
    except Exception as exc:
        logger.error(
            "Failed fetching AMFI code %s (%s): %s",
            target.amfi_code,
            target.requested_label,
            exc,
        )
        return {
            "amfi_code": target.amfi_code,
            "requested_label": target.requested_label,
            "api_scheme_name": "",
            "api_fund_house": "",
            "status": "FAILED",
            "records_fetched": 0,
            "records_cleaned": 0,
            "dropped_invalid_rows": 0,
            "duplicates_removed": 0,
            "latest_nav_date": "",
            "latest_nav": None,
            "raw_file": "",
            "processed_file": "",
            "error": str(exc),
        }


def fetch_all_schemes(
    schemes: tuple[SchemeTarget, ...] = TARGET_SCHEMES,
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> list[dict[str, Any]]:
    """Fetch NAV histories for all configured schemes and print a summary."""
    logger = configure_logger()
    session = build_http_session()
    results: list[dict[str, Any]] = []

    try:
        for target in schemes:
            result = process_scheme(
                target=target,
                raw_dir=raw_dir,
                processed_dir=processed_dir,
                session=session,
                logger=logger,
            )
            results.append(result)
    finally:
        session.close()

    summary_df = pd.DataFrame(results)
    successful = [r for r in results if r["status"] == "SUCCESS"]
    failed = [r for r in results if r["status"] != "SUCCESS"]

    print("\n" + "=" * 90)
    print("LIVE NAV FETCH SUMMARY")
    print("=" * 90)
    display_cols = [
        "amfi_code",
        "requested_label",
        "api_scheme_name",
        "status",
        "records_fetched",
        "records_cleaned",
        "latest_nav_date",
        "latest_nav",
    ]
    print(summary_df[display_cols].to_string(index=False))
    print("-" * 90)
    print(
        f"Total requested: {len(results)} | Successful: {len(successful)} | Failed: {len(failed)}"
    )
    if failed:
        print("\nFailed requests:")
        for item in failed:
            print(f"  - {item['amfi_code']} ({item['requested_label']}): {item['error']}")
    print("=" * 90)

    return results


def main() -> int:
    """Entry point for CLI execution."""
    results = fetch_all_schemes()
    successful_count = sum(1 for r in results if r["status"] == "SUCCESS")
    return 0 if successful_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
