"""Scheduled live MFAPI NAV ETL runner (Bonus B1) with deduplicating incremental append.

Recommended Scheduling (Documented — Verify Locally Before Enabling):
- Windows Task Scheduler (Weekdays at 8:00 PM local time):
    schtasks /Create /TN "BluestockLiveNAVEtl" /TR "python D:\\path\\to\\scripts\\live_nav_fetch.py" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 20:00
- Linux Cron (Weekdays at 8:00 PM local time):
    0 20 * * 1-5 cd /path/to/Bluestock-Mutual-Fund-Analytics && python3 scripts/live_nav_fetch.py >> etl_pipeline.log 2>&1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config.settings import PROCESSED_DATA_DIR, RAW_DATA_DIR  # noqa: E402
from src.ingestion.live_nav_fetch import (  # noqa: E402
    SchemeTarget,
    TARGET_SCHEMES,
    fetch_all_schemes,
)
from src.utils.logger import get_logger  # noqa: E402


def append_unique_nav_records(
    existing_df: pd.DataFrame,
    incoming_df: pd.DataFrame,
    date_col: str = "date",
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Safely append valid (`nav > 0`) non-duplicate NAV rows keyed by `(amfi_code, date)`."""
    work_in = incoming_df.copy()
    if work_in.empty:
        return existing_df.copy(), {"incoming_valid": 0, "new_rows_appended": 0, "duplicates_skipped": 0}

    code_col = "amfi_code" if "amfi_code" in work_in.columns else "scheme_code"
    work_in["nav"] = pd.to_numeric(work_in["nav"], errors="coerce")
    work_in = work_in.dropna(subset=[date_col, "nav"])
    work_in = work_in.loc[work_in["nav"] > 0].copy()

    if existing_df.empty:
        deduped = work_in.drop_duplicates(subset=[code_col, date_col], keep="last").reset_index(drop=True)
        return deduped, {
            "incoming_valid": int(len(work_in)),
            "new_rows_appended": int(len(deduped)),
            "duplicates_skipped": int(len(work_in) - len(deduped)),
        }

    ex_code_col = "amfi_code" if "amfi_code" in existing_df.columns else "scheme_code"
    existing_keys = set(
        zip(
            existing_df[ex_code_col].astype(str),
            existing_df[date_col].astype(str),
        )
    )
    incoming_keys = list(zip(work_in[code_col].astype(str), work_in[date_col].astype(str)))
    is_new_mask = [key not in existing_keys for key in incoming_keys]
    new_only = work_in.loc[is_new_mask].drop_duplicates(subset=[code_col, date_col], keep="last")

    combined = pd.concat([existing_df, new_only], ignore_index=True)
    combined = combined.sort_values(date_col).reset_index(drop=True)
    return combined, {
        "incoming_valid": int(len(work_in)),
        "new_rows_appended": int(len(new_only)),
        "duplicates_skipped": int(len(work_in) - len(new_only)),
    }


def merge_incremental_live_nav(
    existing_csv: Path,
    fresh_csv: Path,
) -> dict[str, int]:
    """Incrementally merge newly fetched clean NAV rows into an existing CSV without duplicates."""
    existing_df = pd.read_csv(existing_csv) if existing_csv.exists() else pd.DataFrame()
    fresh_df = pd.read_csv(fresh_csv)
    merged_df, stats = append_unique_nav_records(existing_df, fresh_df)
    merged_df.to_csv(existing_csv, index=False)
    return stats


def run_scheduled_nav_etl(
    dry_run: bool = False,
    schemes: tuple[SchemeTarget, ...] = TARGET_SCHEMES,
) -> dict[str, Any]:
    """Execute scheduled live NAV fetch with safe exception handling and logging."""
    logger = get_logger("scripts.live_nav_fetch")
    logger.info("=== Starting Scheduled MFAPI NAV Fetch (dry_run=%s) ===", dry_run)

    if dry_run:
        existing_clean = sorted(PROCESSED_DATA_DIR.glob("live_nav_*_clean.csv"))
        logger.info("Dry-run verified %d existing live NAV clean files; no HTTP calls made.", len(existing_clean))
        return {"dry_run": True, "existing_files": len(existing_clean), "fetched": 0, "errors": 0}

    # Back up existing clean rows first so fetch_all_schemes overwrites safely, then deduplicate-merge
    backup_frames: dict[Path, pd.DataFrame] = {}
    for target in schemes:
        clean_path = PROCESSED_DATA_DIR / f"live_nav_{target.amfi_code}_clean.csv"
        if clean_path.exists():
            backup_frames[clean_path] = pd.read_csv(clean_path)

    results = fetch_all_schemes(schemes=schemes, raw_dir=RAW_DATA_DIR, processed_dir=PROCESSED_DATA_DIR)
    append_summary: dict[str, dict[str, int]] = {}
    for r in results:
        if r.get("scheme_mapping_status") == "API_ERROR":
            continue
        code = str(r["requested_scheme_code"])
        clean_path = PROCESSED_DATA_DIR / f"live_nav_{code}_clean.csv"
        if clean_path in backup_frames and clean_path.exists():
            fresh_df = pd.read_csv(clean_path)
            merged_df, st = append_unique_nav_records(backup_frames[clean_path], fresh_df)
            merged_df.to_csv(clean_path, index=False)
            append_summary[code] = st
            logger.info("Merged live NAV %s -> appended=%d, skipped_dups=%d", code, st["new_rows_appended"], st["duplicates_skipped"])

    fetched = sum(1 for r in results if r.get("scheme_mapping_status") != "API_ERROR")
    errors = len(results) - fetched
    logger.info("Scheduled live NAV fetch completed: fetched=%d, api_errors=%d", fetched, errors)
    return {"dry_run": False, "fetched": fetched, "errors": errors, "append_summary": append_summary}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting `--dry-run` local verification without network traffic."""
    parser = argparse.ArgumentParser(description="Scheduled weekday MFAPI NAV ETL runner (8 PM target).")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configuration and existing live NAV CSVs without calling remote mfapi.in.",
    )
    args = parser.parse_args(argv)
    summary = run_scheduled_nav_etl(dry_run=args.dry_run)
    return 0 if summary.get("errors", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
