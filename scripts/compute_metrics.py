"""CLI runner for Day 3 Performance Analytics and Advanced Risk Analytics metrics."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics import run_performance_analytics  # noqa: E402
from src.analytics.advanced import run_advanced_analytics  # noqa: E402
from src.utils.logger import get_logger  # noqa: E402


def main() -> int:
    """Execute performance metrics and advanced risk/behavior analytics modules."""
    logger = get_logger("scripts.compute_metrics")
    logger.info("Running Performance Analytics workflow...")
    perf_res = run_performance_analytics(logger=logger)
    logger.info("Running Advanced Analytics workflow...")
    adv_res = run_advanced_analytics(logger=logger)

    logger.info(
        "Computed Performance Scorecard (%d schemes), VaR/CVaR (%d schemes), "
        "SIP Continuity (%d eligible investors), and Equity Sector HHI (%d equity funds).",
        len(perf_res["scorecard_df"]),
        len(adv_res["var_cvar_df"]),
        len(adv_res["sip_report_df"]),
        len(adv_res["hhi_df"]),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
