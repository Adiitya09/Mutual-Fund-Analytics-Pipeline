"""Data quality validation checks and markdown report generation."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.cleaning.other_cleaners import CleaningResult
from src.config.settings import REPORTS_OUTPUT_DIR
from src.utils.logger import get_logger

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def _check(name: str, passed: bool, details: str) -> dict[str, Any]:
    return {"check": name, "status": "PASS" if passed else "FAIL", "passed": bool(passed), "details": details}


def validate_cleaned_datasets(
    cleaning_results: dict[str, CleaningResult],
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Run domain and referential quality assertions across all 10 cleaned datasets."""
    log = logger or get_logger("src.validation.data_quality")
    cleaned = {k: v.clean_df for k, v in cleaning_results.items()}

    fm = cleaned["fund_master"]
    nav = cleaned["nav_history"]
    aum = cleaned["aum_by_fund_house"]
    sip = cleaned["monthly_sip_inflows"]
    cat = cleaned["category_inflows"]
    fol = cleaned["industry_folio_count"]
    perf = cleaned["scheme_performance"]
    tx = cleaned["investor_transactions"]
    hold = cleaned["portfolio_holdings"]
    bmk = cleaned["benchmark_indices"]

    checks: list[dict[str, Any]] = []

    # 1. Presence & non-empty checks
    all_non_empty = all(len(df) > 0 for df in cleaned.values())
    checks.append(_check("All 10 cleaned datasets non-empty", all_non_empty, f"Dataset count: {len(cleaned)}/10"))

    # 2. Key uniqueness checks
    checks.append(_check("Fund master unique amfi_code", int(fm["amfi_code"].duplicated().sum()) == 0, f"{fm['amfi_code'].nunique()} unique schemes"))
    checks.append(_check("NAV history unique (amfi_code, date)", int(nav.duplicated(["amfi_code", "date"]).sum()) == 0, f"{len(nav)} rows"))
    checks.append(_check("AUM unique (date, fund_house)", int(aum.duplicated(["date", "fund_house"]).sum()) == 0, f"{len(aum)} rows"))
    checks.append(_check("Monthly SIP unique month", int(sip["month"].duplicated().sum()) == 0, f"{len(sip)} months"))
    checks.append(_check("Category inflows unique (month, category)", int(cat.duplicated(["month", "category"]).sum()) == 0, f"{len(cat)} rows"))
    checks.append(_check("Industry folio unique month", int(fol["month"].duplicated().sum()) == 0, f"{len(fol)} snapshots"))
    checks.append(_check("Scheme performance unique amfi_code", int(perf["amfi_code"].duplicated().sum()) == 0, f"{len(perf)} schemes"))
    checks.append(_check("Portfolio holdings unique (amfi_code, stock_symbol, portfolio_date)", int(hold.duplicated(["amfi_code", "stock_symbol", "portfolio_date"]).sum()) == 0, f"{len(hold)} holdings"))
    checks.append(_check("Benchmark indices unique (date, index_name)", int(bmk.duplicated(["date", "index_name"]).sum()) == 0, f"{len(bmk)} rows"))

    # 3. Date & month format standardization
    date_checks = [
        fm["launch_date"].astype(str).str.match(_DATE_RE).all(),
        nav["date"].astype(str).str.match(_DATE_RE).all(),
        aum["date"].astype(str).str.match(_DATE_RE).all(),
        tx["transaction_date"].astype(str).str.match(_DATE_RE).all(),
        hold["portfolio_date"].astype(str).str.match(_DATE_RE).all(),
        bmk["date"].astype(str).str.match(_DATE_RE).all(),
        sip["month"].astype(str).str.match(_MONTH_RE).all(),
        cat["month"].astype(str).str.match(_MONTH_RE).all(),
        fol["month"].astype(str).str.match(_MONTH_RE).all(),
    ]
    checks.append(_check("Standard ISO date/month formats", all(date_checks), "All date columns match YYYY-MM-DD and month columns match YYYY-MM"))

    # 4. Domain numeric bounds
    checks.append(_check("Positive NAV values (nav > 0)", bool((nav["nav"] > 0).all()), f"min={nav['nav'].min():.4f}, max={nav['nav'].max():.4f}"))
    checks.append(_check("Positive transaction amounts (amount_inr > 0)", bool((tx["amount_inr"] > 0).all()), f"min={tx['amount_inr'].min()}, max={tx['amount_inr'].max()}"))
    checks.append(_check("Expense ratio bounds (0.1..2.5%)", bool(((fm["expense_ratio_pct"] >= 0.1) & (fm["expense_ratio_pct"] <= 2.5)).all()), f"min={fm['expense_ratio_pct'].min():.2f}%, max={fm['expense_ratio_pct'].max():.2f}%"))
    checks.append(_check("Morningstar ratings valid (1..5)", bool(perf["morningstar_rating"].isin([1, 2, 3, 4, 5]).all()), f"values={sorted(perf['morningstar_rating'].unique().tolist())}"))
    checks.append(_check("Benchmark close values positive", bool((bmk["close_value"] > 0).all()), f"min={bmk['close_value'].min():.2f}, max={bmk['close_value'].max():.2f}"))

    # 5. Cross-dataset referential integrity
    fm_codes = set(fm["amfi_code"])
    nav_orphans = len(set(nav["amfi_code"]) - fm_codes)
    perf_orphans = len(set(perf["amfi_code"]) - fm_codes)
    tx_orphans = len(set(tx["amfi_code"]) - fm_codes)
    hold_orphans = len(set(hold["amfi_code"]) - fm_codes)
    checks.append(
        _check(
            "Cross-dataset AMFI code referential integrity",
            (nav_orphans + perf_orphans + tx_orphans + hold_orphans) == 0,
            f"orphans -> nav:{nav_orphans}, perf:{perf_orphans}, tx:{tx_orphans}, holdings:{hold_orphans}",
        )
    )
    house_orphans = len(set(aum["fund_house"]) - set(fm["fund_house"]))
    checks.append(_check("Fund house consistency (AUM vs Fund Master)", house_orphans == 0, f"orphan fund houses: {house_orphans}"))

    passed_count = sum(1 for c in checks if c["passed"])
    failed_count = len(checks) - passed_count
    log.info("Data quality validation complete: %d/%d checks passed", passed_count, len(checks))

    return {
        "total_checks": len(checks),
        "passed_checks": passed_count,
        "failed_checks": failed_count,
        "checks": checks,
    }


def generate_data_quality_report(
    cleaning_results: dict[str, CleaningResult],
    validation_summary: dict[str, Any],
    live_rejected_count: int = 0,
    report_path: Path = REPORTS_OUTPUT_DIR / "data_quality_report.md",
) -> Path:
    """Write `reports/outputs/data_quality_report.md` summarizing cleaning and validation checks."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines: list[str] = [
        "# Data Quality Report",
        "",
        f"**Generated:** {ts}  ",
        f"**Overall Status:** {'PASS' if validation_summary['failed_checks'] == 0 else 'FAIL'} "
        f"({validation_summary['passed_checks']}/{validation_summary['total_checks']} checks passed)",
        "",
        "## 1. Dataset Cleaning Summary (10 Core Datasets)",
        "",
        "| Dataset | Raw Rows | Clean Rows | Rejected Rows | Duplicates Removed | Source Nulls |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    all_warnings: list[tuple[str, str]] = []
    for key, res in cleaning_results.items():
        s = res.stats
        lines.append(
            f"| `{s['dataset']}` | {s['raw_rows']:,} | {s['clean_rows']:,} | "
            f"{s['rejected_rows']:,} | {s['duplicates_removed']:,} | {s['nulls_detected']:,} |"
        )
        for w in s.get("warnings", []):
            all_warnings.append((s["dataset"], w))

    lines.extend(
        [
            "",
            "## 2. Quarantined / Rejected Records (`data/rejected/`)",
            "",
            f"- Core 10 datasets hard-rejected rows: **{sum(r.stats['rejected_rows'] for r in cleaning_results.values())}**",
            f"- Live MFAPI audit quarantined rows (`live_nav_rejected.csv`): **{live_rejected_count}** "
            "(row `07-04-2013` with `nav = 0.0` in `live_nav_120503_raw.csv`; Day 1 `live_nav_*_clean.csv` files preserved unaltered).",
            "",
            "## 3. Automated Quality Checks",
            "",
            "| Check | Status | Details |",
            "|---|---|---|",
        ]
    )

    for chk in validation_summary["checks"]:
        lines.append(f"| {chk['check']} | **{chk['status']}** | {chk['details']} |")

    lines.extend(["", "## 4. Observed Domain Anomalies & Preserved Warnings", ""])
    if all_warnings:
        for ds, w in all_warnings:
            lines.append(f"- **`{ds}`**: {w}")
    else:
        lines.append("- None.")

    lines.extend(
        [
            "- **`09_portfolio_holdings`**: Covers 34 Equity schemes; 6 Debt schemes (`100025`, `101208`, `118636`, `119120`, `120507`, `120844`) hold no equity stocks as expected.",
            "- **Live MFAPI Cross-Validation (Day 1)**: All 6 live-fetched target AMFI codes exhibit scheme/plan mismatches against static `01_fund_master.csv` (`5 SCHEME_MISMATCH`, `1 PLAN_MISMATCH`) and are kept isolated from `fact_nav_history`.",
            "",
        ]
    )

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
