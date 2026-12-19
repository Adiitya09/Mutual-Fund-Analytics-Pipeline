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


def load_fund_master_reference(
    raw_dir: Path = RAW_DATA_DIR,
) -> dict[str, dict[str, str]]:
    """Optionally load `01_fund_master.csv` read-only for scheme/plan cross-checking."""
    master_path = raw_dir / "01_fund_master.csv"
    if not master_path.exists():
        return {}
    try:
        df = pd.read_csv(master_path)
    except Exception:
        return {}
    if "amfi_code" not in df.columns:
        return {}

    lookup: dict[str, dict[str, str]] = {}
    for _, row in df.iterrows():
        code = str(row.get("amfi_code", "")).strip()
        if code.endswith(".0"):
            code = code[:-2]
        if code:
            lookup[code] = {
                "scheme_name": str(row.get("scheme_name", "")).strip(),
                "fund_house": str(row.get("fund_house", "")).strip(),
                "plan": str(row.get("plan", "")).strip(),
            }
    return lookup


def _extract_identity_tokens(text: str) -> set[str]:
    """Tokenize scheme text into distinctive AMC/strategy terms."""
    import re

    stopwords = {
        "fund",
        "plan",
        "growth",
        "regular",
        "direct",
        "option",
        "idcw",
        "dividend",
        "re",
        "investment",
        "reinvestment",
        "payout",
        "india",
        "mutual",
        "mf",
        "scheme",
    }
    normalized = text.lower().replace("pru ", "prudential ").replace("absl", "aditya birla sun life")
    tokens = set(re.findall(r"[a-z0-9]+", normalized)) - stopwords
    if "bluechip" in tokens:
        tokens.update({"large", "cap"})
    return tokens


def _extract_plan_tag(text: str) -> str:
    """Detect Regular vs Direct plan marker from scheme name or plan text."""
    lowered = text.lower()
    if "direct" in lowered:
        return "direct"
    if "regular" in lowered:
        return "regular"
    return ""


def validate_scheme_mapping(
    requested_code: str,
    returned_code: str,
    requested_name: str,
    returned_name: str,
    master_entry: dict[str, str] | None = None,
) -> tuple[bool, str, str]:
    """Validate returned AMFI code, scheme identity, and plan type.

    Returns:
        Tuple of (code_match, scheme_mapping_status, mapping_note).
        Allowed statuses: MATCH, PLAN_MISMATCH, SCHEME_MISMATCH, CODE_MISMATCH.
    """
    req_code = str(requested_code).strip()
    ret_code = str(returned_code).strip()
    if req_code.endswith(".0"):
        req_code = req_code[:-2]
    if ret_code.endswith(".0"):
        ret_code = ret_code[:-2]

    code_match = bool(ret_code) and (req_code == ret_code)
    if not code_match:
        return (
            False,
            "CODE_MISMATCH",
            f"Requested code {req_code!r} != API meta.scheme_code {ret_code!r}",
        )

    req_tokens = _extract_identity_tokens(requested_name)
    ret_tokens = _extract_identity_tokens(returned_name)

    # First distinctive word in requested label identifies the target AMC/brand.
    import re

    brand_candidates = [
        tok
        for tok in re.findall(r"[a-z0-9]+", requested_name.lower())
        if tok not in {"mutual", "fund", "mf"}
    ]
    brand_token = brand_candidates[0] if brand_candidates else ""
    if brand_token and brand_token not in ret_tokens:
        return (
            True,
            "SCHEME_MISMATCH",
            f"AMFI code matches ({ret_code}), but expected AMC/brand '{brand_token}' differs from '{returned_name}'",
        )

    overlap = req_tokens & ret_tokens
    if len(overlap) < 2:
        return (
            True,
            "SCHEME_MISMATCH",
            f"AMFI code matches ({ret_code}), but expected scheme '{requested_name}' differs from '{returned_name}'",
        )

    # Validate plan consistency using explicit request text first, then fund master reference.
    expected_plan = _extract_plan_tag(requested_name)
    if not expected_plan and master_entry:
        expected_plan = _extract_plan_tag(master_entry.get("plan", "") or master_entry.get("scheme_name", ""))
    returned_plan = _extract_plan_tag(returned_name)

    if expected_plan and returned_plan and expected_plan != returned_plan:
        return (
            True,
            "PLAN_MISMATCH",
            f"AMFI code and scheme match ({ret_code}), but expected {expected_plan.title()} plan vs API '{returned_name}' ({returned_plan.title()})",
        )

    return True, "MATCH", "AMFI code, scheme identity, and plan match"


def parse_scheme_response(
    payload: dict[str, Any],
    requested_code: str,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Extract scheme metadata and raw NAV history records into a DataFrame.

    Args:
        payload: JSON dictionary returned by MFAPI.
        requested_code: Requested AMFI scheme code for error context only.

    Returns:
        Tuple of (metadata dictionary, raw DataFrame preserving raw API strings).
    """
    raw_meta = payload.get("meta", {})
    raw_meta_code = raw_meta.get("scheme_code")
    scheme_code = "" if raw_meta_code is None else str(raw_meta_code).strip()
    if scheme_code.endswith(".0"):
        scheme_code = scheme_code[:-2]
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
        raise MFAPIError(
            f"API 'data' payload lacks required 'date'/'nav' columns for requested {requested_code}"
        )

    raw_df = raw_df[["date", "nav"]].copy()
    raw_df.insert(0, "scheme_name", scheme_name)
    raw_df.insert(0, "scheme_code", scheme_code or requested_code)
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
    master_lookup: dict[str, dict[str, str]] | None = None,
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

        master_entry = (master_lookup or {}).get(target.amfi_code)
        code_match, mapping_status, mapping_note = validate_scheme_mapping(
            requested_code=target.amfi_code,
            returned_code=metadata["scheme_code"],
            requested_name=target.requested_label,
            returned_name=metadata["scheme_name"],
            master_entry=master_entry,
        )

        if mapping_status != "MATCH":
            logger.warning(
                "Code %s [%s]: %s",
                target.amfi_code,
                mapping_status,
                mapping_note,
            )

        logger.info(
            "Fetched %s (returned=%s, code_match=%s, mapping=%s) | API Name: %s | Records: %d raw / %d clean | Missing/Invalid dropped: %d | Duplicates removed: %d | Latest NAV: %.4f on %s",
            target.amfi_code,
            metadata["scheme_code"],
            code_match,
            mapping_status,
            metadata["scheme_name"],
            stats["raw_records"],
            stats["clean_records"],
            stats["dropped_invalid_rows"],
            stats["duplicates_removed"],
            latest_nav,
            latest_date,
        )

        return {
            "requested_scheme_code": target.amfi_code,
            "returned_scheme_code": metadata["scheme_code"],
            "code_match": code_match,
            "requested_scheme_name": target.requested_label,
            "returned_scheme_name": metadata["scheme_name"],
            "scheme_mapping_status": mapping_status,
            "api_fund_house": metadata["fund_house"],
            "records_fetched": stats["raw_records"],
            "records_cleaned": stats["clean_records"],
            "dropped_invalid_rows": stats["dropped_invalid_rows"],
            "duplicates_removed": stats["duplicates_removed"],
            "latest_nav_date": latest_date,
            "latest_nav": latest_nav,
            "raw_file": str(raw_path.relative_to(PROJECT_ROOT)),
            "processed_file": str(clean_path.relative_to(PROJECT_ROOT)),
            "mapping_note": mapping_note,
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
            "requested_scheme_code": target.amfi_code,
            "returned_scheme_code": "",
            "code_match": False,
            "requested_scheme_name": target.requested_label,
            "returned_scheme_name": "",
            "scheme_mapping_status": "API_ERROR",
            "api_fund_house": "",
            "records_fetched": 0,
            "records_cleaned": 0,
            "dropped_invalid_rows": 0,
            "duplicates_removed": 0,
            "latest_nav_date": "",
            "latest_nav": None,
            "raw_file": "",
            "processed_file": "",
            "mapping_note": str(exc),
            "error": str(exc),
        }


def fetch_all_schemes(
    schemes: tuple[SchemeTarget, ...] = TARGET_SCHEMES,
    raw_dir: Path = RAW_DATA_DIR,
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> list[dict[str, Any]]:
    """Fetch NAV histories for all configured schemes and print a validation summary."""
    logger = configure_logger()
    session = build_http_session()
    master_lookup = load_fund_master_reference(raw_dir=raw_dir)
    results: list[dict[str, Any]] = []

    try:
        for target in schemes:
            result = process_scheme(
                target=target,
                raw_dir=raw_dir,
                processed_dir=processed_dir,
                session=session,
                logger=logger,
                master_lookup=master_lookup,
            )
            results.append(result)
    finally:
        session.close()

    summary_df = pd.DataFrame(results)
    api_fetched = [r for r in results if r["scheme_mapping_status"] != "API_ERROR"]
    api_failed = [r for r in results if r["scheme_mapping_status"] == "API_ERROR"]
    status_counts = summary_df["scheme_mapping_status"].value_counts().to_dict()

    print("\n" + "=" * 120)
    print("LIVE NAV FETCH & MAPPING VALIDATION SUMMARY")
    print("=" * 120)
    display_cols = [
        "requested_scheme_code",
        "returned_scheme_code",
        "code_match",
        "requested_scheme_name",
        "returned_scheme_name",
        "scheme_mapping_status",
        "records_fetched",
        "latest_nav_date",
        "latest_nav",
    ]
    print(summary_df[display_cols].to_string(index=False))
    print("-" * 120)
    print(
        f"Total requested: {len(results)} | API responses retrieved: {len(api_fetched)} | "
        f"API errors: {len(api_failed)} | Mapping status breakdown: {status_counts}"
    )
    if api_failed:
        print("\nAPI errors:")
        for item in api_failed:
            print(
                f"  - {item['requested_scheme_code']} ({item['requested_scheme_name']}): {item['error']}"
            )
    discrepant = [
        r for r in api_fetched if r["scheme_mapping_status"] != "MATCH"
    ]
    if discrepant:
        print("\nScheme mapping discrepancies detected (authentic API metadata preserved):")
        for item in discrepant:
            print(
                f"  - {item['requested_scheme_code']} [{item['scheme_mapping_status']}]: {item['mapping_note']}"
            )
    print("=" * 120)

    return results


def main() -> int:
    """Entry point for CLI execution."""
    results = fetch_all_schemes()
    retrieved_count = sum(1 for r in results if r["scheme_mapping_status"] != "API_ERROR")
    return 0 if retrieved_count > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
