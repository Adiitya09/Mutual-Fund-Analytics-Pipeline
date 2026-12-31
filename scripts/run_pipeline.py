"""Master orchestration entry point for Bluestock Mutual Fund Analytics."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics import run_performance_analytics  # noqa: E402
from src.analytics.advanced import run_advanced_analytics  # noqa: E402
from src.config.settings import (  # noqa: E402
    ALPHA_BETA_PATH,
    BENCHMARK_COMPARISON_PNG_PATH,
    CAGR_COMPARISON_PATH,
    DB_PATH,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    QUERIES_PATH,
    ensure_directories,
)
from src.database import get_engine  # noqa: E402
from src.main import run_pipeline as run_etl_and_performance  # noqa: E402
from src.utils.logger import get_logger  # noqa: E402
from src.validation import run_database_checks  # noqa: E402


def execute_master_pipeline(
    skip_etl: bool = False,
    skip_analytics: bool = False,
    with_reports: bool = False,
    with_bonus: bool = False,
) -> dict[str, Any]:
    """Coordinate ETL, validation, DB checks, analytics, and optional reports in dependency order.

    Args:
        skip_etl: Skip raw ingestion, cleaning, and SQLite reload; still verifies DB integrity.
        skip_analytics: Skip Performance and Advanced Analytics recomputation.
        with_reports: Regenerate executive PDF, PPTX slides, and weekly HTML digest.
        with_bonus: Re-run Monte Carlo 5Y and Markowitz Efficient Frontier quantitative modules.

    Returns:
        Summary dictionary of executed stage results.

    Raises:
        RuntimeError: When data quality validation or database integrity checks fail.
    """
    ensure_directories()
    logger = get_logger("scripts.run_pipeline")
    t0 = time.perf_counter()
    results: dict[str, Any] = {}

    logger.info("=== Bluestock Mutual Fund Analytics Master Pipeline Started ===")

    # Stage 1-3: ETL, Data Quality Validation, SQLite Loading, DB Validation & Performance Analytics
    if not skip_etl:
        logger.info("[Stage 1/5] Executing ETL pipeline, SQLite load, validation & Day 3 metrics...")
        etl_out = run_etl_and_performance()
        if etl_out["quality_summary"]["failed_checks"] > 0:
            raise RuntimeError(
                f"Data quality validation failed: {etl_out['quality_summary']['failed_checks']} check(s) failed."
            )
        if not etl_out["db_summary"]["overall_ok"]:
            raise RuntimeError(
                f"Database integrity validation failed (fk_violations={etl_out['db_summary']['fk_violations']})."
            )
        results["etl"] = etl_out
        results["performance"] = etl_out["analytics_summary"]
    else:
        logger.info("[Stage 1/5] Skipping ETL (--skip-etl); verifying existing SQLite DB integrity...")
        if not DB_PATH.exists():
            raise FileNotFoundError(f"SQLite database missing at {DB_PATH}; run without --skip-etl.")
        engine = get_engine(DB_PATH)
        try:
            db_summary = run_database_checks(engine=engine, queries_path=QUERIES_PATH, logger=logger)
        finally:
            engine.dispose()
        if not db_summary["overall_ok"]:
            raise RuntimeError("Existing SQLite database integrity check failed.")
        results["db_summary"] = db_summary

        if not skip_analytics:
            logger.info("[Stage 2/5] Recomputing Performance Analytics metrics...")
            results["performance"] = run_performance_analytics(
                processed_dir=PROCESSED_DATA_DIR,
                cagr_output_path=CAGR_COMPARISON_PATH,
                alpha_beta_output_path=ALPHA_BETA_PATH,
                scorecard_output_path=FUND_SCORECARD_PATH,
                benchmark_png_path=BENCHMARK_COMPARISON_PNG_PATH,
                logger=logger,
            )

    # Stage 4: Advanced Risk & Behavioral Analytics
    if not skip_analytics:
        logger.info("[Stage 3/5] Running Advanced Analytics (VaR/CVaR, Rolling Sharpe, Cohorts, SIP, HHI)...")
        results["advanced"] = run_advanced_analytics(logger=logger)
    else:
        logger.info("[Stage 3/5] Skipping analytics (--skip-analytics).")

    # Stage 5 (Optional): Quantitative Bonus Modules
    if with_bonus:
        logger.info("[Stage 4/5] Running Quantitative Bonus Modules (Monte Carlo & Markowitz)...")
        from src.analytics.bonus_quant import run_all_quant_bonus

        results["bonus_quant"] = run_all_quant_bonus(processed_dir=PROCESSED_DATA_DIR)
    else:
        logger.info("[Stage 4/5] Skipping expensive Monte Carlo / Markowitz bonus runs (use --with-bonus to enable).")

    # Stage 6 (Optional): Executive Deliverables (PDF, PPTX, Weekly HTML Digest)
    if with_reports:
        logger.info("[Stage 5/5] Regenerating executive PDF, 12-slide PPTX, and HTML digest...")
        from src.reporting.capstone_report import generate_final_report_pdf
        from src.reporting.capstone_slides import generate_presentation_pptx
        from src.reporting.weekly_email_report import generate_weekly_html_report

        results["final_pdf"] = generate_final_report_pdf()
        results["presentation_pptx"] = generate_presentation_pptx()
        results["weekly_html"] = generate_weekly_html_report()
    else:
        logger.info("[Stage 5/5] Skipping PDF/PPTX regeneration (use --with-reports to rebuild documents).")

    elapsed = time.perf_counter() - t0
    results["elapsed_seconds"] = elapsed
    logger.info("=== Master Pipeline Completed Successfully in %.2fs ===", elapsed)
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options for the master capstone execution pipeline."""
    parser = argparse.ArgumentParser(
        description=(
            "Master execution coordinator for Bluestock Mutual Fund Analytics: "
            "runs ETL, validation, SQLite loading, performance metrics, advanced analytics, "
            "and optional report/bonus regeneration without launching interactive GUI apps."
        )
    )
    parser.add_argument(
        "--skip-etl",
        action="store_true",
        help="Skip CSV ingestion/SQLite rebuild and verify existing bluestock_mf.db instead.",
    )
    parser.add_argument(
        "--skip-analytics",
        action="store_true",
        help="Skip Performance and Advanced Analytics recomputation.",
    )
    parser.add_argument(
        "--with-reports",
        action="store_true",
        help="Regenerate reports/Final_Report.pdf, Bluestock_MF_Presentation.pptx, and HTML digest.",
    )
    parser.add_argument(
        "--with-bonus",
        action="store_true",
        help="Re-run Monte Carlo 5Y simulation and Markowitz Efficient Frontier optimization.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning 0 on success or 1 on critical step failure."""
    logger = get_logger("scripts.run_pipeline")
    args = parse_args(argv)
    try:
        execute_master_pipeline(
            skip_etl=args.skip_etl,
            skip_analytics=args.skip_analytics,
            with_reports=args.with_reports,
            with_bonus=args.with_bonus,
        )
        return 0
    except Exception as exc:
        logger.exception("Master pipeline failed at critical stage: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
