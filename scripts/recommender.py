"""CLI wrapper for the Risk-Based Mutual Fund Recommender (`Low` / `Moderate` / `High`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics.recommender import recommend_funds  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and display top matching mutual fund recommendations."""
    parser = argparse.ArgumentParser(
        description="Recommend top mutual fund schemes by risk appetite (Low, Moderate, High)."
    )
    parser.add_argument(
        "--risk",
        default="all",
        help="Target risk appetite: Low, Moderate, High, or all (default: all).",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=3,
        help="Maximum recommendations per risk appetite (default: 3).",
    )
    args = parser.parse_args(argv)

    profiles = ["Low", "Moderate", "High"] if args.risk.strip().lower() == "all" else [args.risk]
    for profile in profiles:
        rec = recommend_funds(profile, top_n=args.top_n)
        print(f"\n=== Top {len(rec)} Funds for '{profile}' Risk Appetite ===")
        print(rec.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
