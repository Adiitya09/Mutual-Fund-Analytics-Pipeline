"""Central ETL pipeline entry point for Bluestock Mutual Fund Analytics."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics import run_performance_analytics
from src.cleaning import (
    CleaningResult,
    audit_live_nav_rejections,
    clean_aum_by_fund_house,
    clean_benchmark_indices,
    clean_category_inflows,
    clean_fund_master,
    clean_industry_folio_count,
    clean_monthly_sip_inflows,
    clean_nav_history,
    clean_portfolio_holdings,
    clean_scheme_performance,
    clean_transactions,
    save_cleaning_result,
)
from src.config.settings import (
    ALPHA_BETA_PATH,
    BENCHMARK_COMPARISON_PNG_PATH,
    CAGR_COMPARISON_PATH,
    DB_PATH,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    QUERIES_PATH,
    RAW_DATA_DIR,
    REJECTED_DATA_DIR,
    REPORTS_DIR,
    SCHEMA_PATH,
    SQL_VIEWS_DIR,
    ensure_directories,
)
from src.database import get_engine, load_star_schema
from src.ingestion.read_csv import (
    explore_fund_master,
    inspect_raw_datasets,
    load_core_raw_datasets,
    load_live_clean_datasets,
    validate_amfi_codes,
)
from src.utils.logger import get_logger
from src.validation import (
    generate_data_quality_report,
    generate_database_validation_report,
    generate_etl_execution_report,
    run_database_checks,
    validate_cleaned_datasets,
)


def run_pipeline() -> dict[str, Any]:
    """Execute the complete 11-step Bluestock Mutual Fund ETL pipeline."""
    start_time = time.perf_counter()
    ensure_directories()
    logger = get_logger("src.main")
    logger.info("=== Starting Bluestock Mutual Fund Analytics ETL Pipeline ===")

    # STEP 1: Read raw CSV files
    logger.info("STEP 1: Reading raw CSV datasets from %s", RAW_DATA_DIR)
    raw_datasets = load_core_raw_datasets(raw_dir=RAW_DATA_DIR, logger=logger)

    # STEP 2: Inspect source datasets & run Day 1 exploration/AMFI validation reports
    logger.info("STEP 2: Inspecting source datasets and Day 1 AMFI cross-validation")
    inspection = inspect_raw_datasets(raw_datasets)
    for ds_name, info in inspection.items():
        logger.info(
            "Inspected %-24s | rows=%d | cols=%d | nulls=%d | dups=%d",
            ds_name,
            info["rows"],
            info["columns"],
            info["total_nulls"],
            info["duplicate_rows"],
        )

    explore_fund_master(
        "01_fund_master.csv",
        raw_datasets["fund_master"],
        {"07_scheme_performance.csv": raw_datasets["scheme_performance"]},
        report_path=REPORTS_DIR / "fund_master_exploration.txt",
    )
    live_clean_datasets = load_live_clean_datasets(processed_dir=PROCESSED_DATA_DIR)
    validate_amfi_codes(
        fund_master_name="01_fund_master.csv",
        fund_master_df=raw_datasets["fund_master"],
        nav_history_name="02_nav_history.csv",
        nav_history_df=raw_datasets["nav_history"],
        live_datasets=live_clean_datasets,
        validation_csv_path=PROCESSED_DATA_DIR / "amfi_code_validation.csv",
        summary_report_path=REPORTS_DIR / "data_quality_summary.txt",
    )

    # STEP 3: Clean and transform datasets
    logger.info("STEP 3: Cleaning and transforming all 10 core datasets")
    fm_result = clean_fund_master(raw_datasets["fund_master"])
    valid_codes = set(fm_result.clean_df["amfi_code"].tolist())
    valid_houses = set(fm_result.clean_df["fund_house"].tolist())

    cleaning_results: dict[str, CleaningResult] = {
        "fund_master": fm_result,
        "nav_history": clean_nav_history(raw_datasets["nav_history"], valid_amfi_codes=valid_codes),
        "aum_by_fund_house": clean_aum_by_fund_house(raw_datasets["aum_by_fund_house"], valid_fund_houses=valid_houses),
        "monthly_sip_inflows": clean_monthly_sip_inflows(raw_datasets["monthly_sip_inflows"]),
        "category_inflows": clean_category_inflows(raw_datasets["category_inflows"]),
        "industry_folio_count": clean_industry_folio_count(raw_datasets["industry_folio_count"]),
        "scheme_performance": clean_scheme_performance(
            raw_datasets["scheme_performance"],
            valid_amfi_codes=valid_codes,
            fund_master_df=fm_result.clean_df,
        ),
        "investor_transactions": clean_transactions(
            raw_datasets["investor_transactions"],
            valid_amfi_codes=valid_codes,
            fund_master_df=fm_result.clean_df,
        ),
        "portfolio_holdings": clean_portfolio_holdings(raw_datasets["portfolio_holdings"], valid_amfi_codes=valid_codes),
        "benchmark_indices": clean_benchmark_indices(raw_datasets["benchmark_indices"]),
    }

    # STEP 4 & STEP 5: Save cleaned CSVs to data/processed/ and rejected rows to data/rejected/
    logger.info("STEP 4 & 5: Persisting cleaned datasets and quarantining invalid records")
    for key, result in cleaning_results.items():
        save_cleaning_result(
            result,
            processed_filename=PROCESSED_DATASET_FILES[key],
            processed_dir=PROCESSED_DATA_DIR,
            rejected_dir=REJECTED_DATA_DIR,
            logger=logger,
        )

    live_rejected_df = audit_live_nav_rejections(
        raw_dir=RAW_DATA_DIR,
        rejected_dir=REJECTED_DATA_DIR,
        logger=logger,
    )

    # STEP 6 & STEP 7: Execute schema.sql and load cleaned datasets into bluestock_mf.db
    logger.info("STEP 6 & 7: Executing schema and loading star schema into %s", DB_PATH.name)
    cleaned_dfs = {key: res.clean_df for key, res in cleaning_results.items()}
    engine = get_engine(DB_PATH)
    loaded_counts = load_star_schema(
        cleaned_data=cleaned_dfs,
        engine=engine,
        schema_path=SCHEMA_PATH,
        views_dir=SQL_VIEWS_DIR,
        logger=logger,
    )

    # STEP 8: Perform data quality validation
    logger.info("STEP 8: Performing post-cleaning data quality validation")
    quality_summary = validate_cleaned_datasets(cleaning_results, logger=logger)

    # STEP 9: Perform database integrity validation
    logger.info("STEP 9: Performing database integrity and analytical query validation")
    db_summary = run_database_checks(
        engine=engine,
        expected_counts=loaded_counts,
        queries_path=QUERIES_PATH,
        logger=logger,
    )

    # STEP 10: Generate execution reports
    logger.info("STEP 10: Generating markdown validation and execution reports")
    elapsed = time.perf_counter() - start_time
    dq_report = generate_data_quality_report(
        cleaning_results=cleaning_results,
        validation_summary=quality_summary,
        live_rejected_count=len(live_rejected_df),
        report_path=REPORTS_DIR / "data_quality_report.md",
    )
    db_report = generate_database_validation_report(
        db_summary=db_summary,
        report_path=REPORTS_DIR / "database_validation_report.md",
    )
    etl_report = generate_etl_execution_report(
        cleaning_results=cleaning_results,
        db_summary=db_summary,
        quality_summary=quality_summary,
        elapsed_seconds=elapsed,
        report_path=REPORTS_DIR / "etl_execution_report.md",
    )

    # STEP 10.5 / Day 3: Run Quantitative Performance Analytics
    logger.info("STEP 10B: Running Day 3 quantitative performance analytics")
    analytics_summary = run_performance_analytics(
        processed_dir=PROCESSED_DATA_DIR,
        cagr_output_path=CAGR_COMPARISON_PATH,
        alpha_beta_output_path=ALPHA_BETA_PATH,
        scorecard_output_path=FUND_SCORECARD_PATH,
        benchmark_png_path=BENCHMARK_COMPARISON_PNG_PATH,
        logger=logger,
    )

    # STEP 11: Display final pipeline execution summary
    elapsed = time.perf_counter() - start_time
    logger.info("STEP 11: Pipeline execution completed in %.2fs", elapsed)
    print("\n" + "=" * 80)
    print("BLUESTOCK MUTUAL FUND ANALYTICS - ETL EXECUTION SUMMARY")
    print("=" * 80)
    print(f"Elapsed Time          : {elapsed:.2f}s")
    print(f"Cleaned CSVs Written  : {len(cleaning_results)} -> {PROCESSED_DATA_DIR}")
    print(f"Live NAV Quarantined  : {len(live_rejected_df)} -> {REJECTED_DATA_DIR}")
    print(f"SQLite Database       : {DB_PATH} ({sum(loaded_counts.values()):,} total rows across {len(loaded_counts)} tables)")
    print(f"Data Quality Checks   : {quality_summary['passed_checks']}/{quality_summary['total_checks']} PASSED")
    print(f"DB FK Violations      : {db_summary['fk_violations']}")
    print(
        f"Analytical Queries    : "
        f"{sum(1 for q in db_summary['query_results'] if q['status'] == 'PASS')}/{len(db_summary['query_results'])} PASSED"
    )
    print(f"Day 3 Scorecard Funds : {len(analytics_summary['scorecard_df'])}")
    print("Generated Reports     :")
    print(f"  - {dq_report}")
    print(f"  - {db_report}")
    print(f"  - {etl_report}")
    print(f"  - {CAGR_COMPARISON_PATH}")
    print(f"  - {ALPHA_BETA_PATH}")
    print(f"  - {FUND_SCORECARD_PATH}")
    print(f"  - {BENCHMARK_COMPARISON_PNG_PATH}")
    print("=" * 80)

    return {
        "elapsed_seconds": elapsed,
        "cleaning_results": cleaning_results,
        "live_rejected_count": len(live_rejected_df),
        "loaded_counts": loaded_counts,
        "quality_summary": quality_summary,
        "db_summary": db_summary,
        "analytics_summary": analytics_summary,
    }


def main() -> int:
    """CLI entry point for running the central ETL pipeline."""
    try:
        summary = run_pipeline()
        ok = (
            summary["quality_summary"]["failed_checks"] == 0
            and summary["db_summary"]["overall_ok"]
        )
        return 0 if ok else 1
    except Exception as exc:
        logger = get_logger("src.main")
        logger.exception("ETL pipeline failed with unhandled exception: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
