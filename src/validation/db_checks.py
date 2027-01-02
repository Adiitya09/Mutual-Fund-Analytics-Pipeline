"""Database integrity validation, SQL query verification, and reporting."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from src.cleaning.other_cleaners import CleaningResult
from src.config.settings import QUERIES_PATH, REPORTS_OUTPUT_DIR
from src.database.connection import test_connection
from src.utils.logger import get_logger

EXPECTED_TABLES: tuple[str, ...] = (
    "dim_fund_houses",
    "dim_funds",
    "dim_investors",
    "dim_date",
    "dim_months",
    "fact_nav_history",
    "fact_aum_by_fund_house",
    "fact_monthly_sip_inflows",
    "fact_category_inflows",
    "fact_industry_folio_count",
    "fact_scheme_performance",
    "fact_investor_transactions",
    "fact_portfolio_holdings",
    "fact_benchmark_indices",
)

EXPECTED_VIEWS: tuple[str, ...] = (
    "vw_scheme_summary",
    "vw_investor_flow_summary",
    "vw_fund_house_aum_share",
)


def parse_sql_queries(queries_path: Path = QUERIES_PATH) -> list[dict[str, str]]:
    """Parse numbered analytical SQL queries from `sql/queries.sql`."""
    if not queries_path.exists():
        raise FileNotFoundError(f"Queries file not found: {queries_path}")

    raw_text = queries_path.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*Query\s*(\d+)\s*:\s*(.+)")
    blocks: list[dict[str, str]] = []

    chunks = [c.strip() for c in raw_text.split(";") if c.strip()]
    for idx, chunk in enumerate(chunks, start=1):
        lines = [line for line in chunk.splitlines() if line.strip()]
        title = f"Query {idx}"
        for line in lines:
            match = pattern.match(line.strip())
            if match:
                title = f"Query {match.group(1)}: {match.group(2).strip()}"
                break
        sql_lines = [line for line in lines if not line.strip().startswith("--")]
        sql_stmt = "\n".join(sql_lines).strip()
        if sql_stmt:
            blocks.append({"title": title, "sql": sql_stmt})

    return blocks


def run_database_checks(
    engine: Engine,
    expected_counts: dict[str, int] | None = None,
    queries_path: Path = QUERIES_PATH,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Verify connectivity, schema objects, FK integrity, row counts, and analytical queries."""
    log = logger or get_logger("src.validation.db_checks")

    connected = test_connection(engine)
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    existing_views = set(inspector.get_view_names())

    missing_tables = [t for t in EXPECTED_TABLES if t not in existing_tables]
    missing_views = [v for v in EXPECTED_VIEWS if v not in existing_views]

    table_counts: dict[str, int] = {}
    with engine.connect() as conn:
        for tbl in EXPECTED_TABLES:
            if tbl in existing_tables:
                cnt = conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar_one()
                table_counts[tbl] = int(cnt)

        fk_violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()

    count_mismatches: list[str] = []
    if expected_counts:
        for tbl, exp_cnt in expected_counts.items():
            actual = table_counts.get(tbl)
            if actual != exp_cnt:
                count_mismatches.append(f"{tbl}: expected {exp_cnt}, got {actual}")

    query_results: list[dict[str, Any]] = []
    if queries_path.exists():
        queries = parse_sql_queries(queries_path)
        with engine.connect() as conn:
            for item in queries:
                try:
                    df = pd.read_sql_query(text(item["sql"]), conn)
                    query_results.append(
                        {
                            "title": item["title"],
                            "status": "PASS" if len(df) > 0 else "WARN_EMPTY",
                            "rows": int(len(df)),
                            "columns": list(df.columns),
                            "sample": df.head(3).to_dict(orient="records"),
                        }
                    )
                except Exception as exc:
                    query_results.append(
                        {
                            "title": item["title"],
                            "status": "FAIL",
                            "rows": 0,
                            "columns": [],
                            "error": str(exc),
                        }
                    )

    failed_queries = [q for q in query_results if q["status"] == "FAIL"]
    overall_ok = (
        connected
        and not missing_tables
        and not missing_views
        and len(fk_violations) == 0
        and not count_mismatches
        and not failed_queries
    )

    log.info(
        "Database validation %s | tables=%d/%d | views=%d/%d | fk_violations=%d | queries=%d/%d passed",
        "PASSED" if overall_ok else "FAILED",
        len(EXPECTED_TABLES) - len(missing_tables),
        len(EXPECTED_TABLES),
        len(EXPECTED_VIEWS) - len(missing_views),
        len(EXPECTED_VIEWS),
        len(fk_violations),
        sum(1 for q in query_results if q["status"] == "PASS"),
        len(query_results),
    )

    return {
        "overall_ok": overall_ok,
        "connected": connected,
        "missing_tables": missing_tables,
        "missing_views": missing_views,
        "table_counts": table_counts,
        "fk_violations": len(fk_violations),
        "count_mismatches": count_mismatches,
        "query_results": query_results,
    }


def generate_database_validation_report(
    db_summary: dict[str, Any],
    report_path: Path = REPORTS_OUTPUT_DIR / "database_validation_report.md",
) -> Path:
    """Write `reports/outputs/database_validation_report.md`."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines: list[str] = [
        "# Database Validation Report",
        "",
        f"**Generated:** {ts}  ",
        f"**Overall Status:** {'PASS' if db_summary['overall_ok'] else 'FAIL'}",
        "",
        "## 1. Connectivity & Integrity Checks",
        "",
        f"- SQLite Connection & `PRAGMA foreign_keys = ON`: **{'PASS' if db_summary['connected'] else 'FAIL'}**",
        f"- Missing Tables: **{db_summary['missing_tables'] or 'None'}**",
        f"- Missing Views: **{db_summary['missing_views'] or 'None'}**",
        f"- Foreign Key Violations (`PRAGMA foreign_key_check`): **{db_summary['fk_violations']}**",
        f"- Row Count Mismatches vs Cleaned CSVs: **{db_summary['count_mismatches'] or 'None'}**",
        "",
        "## 2. Star Schema Table Row Counts",
        "",
        "| Table Name | Role | Row Count |",
        "|---|---|---:|",
    ]

    for tbl, cnt in db_summary["table_counts"].items():
        role = "Dimension" if tbl.startswith("dim_") else "Fact"
        lines.append(f"| `{tbl}` | {role} | {cnt:,} |")

    lines.extend(
        [
            "",
            "## 3. Analytical SQL Queries Verification (`sql/queries.sql`)",
            "",
            "| Query | Status | Rows Returned |",
            "|---|---|---:|",
        ]
    )
    for q in db_summary["query_results"]:
        lines.append(f"| {q['title']} | **{q['status']}** | {q['rows']:,} |")

    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def generate_etl_execution_report(
    cleaning_results: dict[str, CleaningResult],
    db_summary: dict[str, Any],
    quality_summary: dict[str, Any],
    elapsed_seconds: float,
    report_path: Path = REPORTS_OUTPUT_DIR / "etl_execution_report.md",
) -> Path:
    """Write `reports/outputs/etl_execution_report.md` summarizing the full 11-step ETL run."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_raw = sum(r.stats["raw_rows"] for r in cleaning_results.values())
    total_clean = sum(r.stats["clean_rows"] for r in cleaning_results.values())
    total_rej = sum(r.stats["rejected_rows"] for r in cleaning_results.values())
    total_db_rows = sum(db_summary["table_counts"].values())

    overall_pass = quality_summary["failed_checks"] == 0 and db_summary["overall_ok"]

    lines: list[str] = [
        "# ETL Execution Report",
        "",
        f"**Execution Timestamp:** {ts}  ",
        f"**Duration:** {elapsed_seconds:.2f} seconds  ",
        f"**Pipeline Status:** **{'SUCCESS' if overall_pass else 'FAILED'}**",
        "",
        "## 1. Pipeline Step Summary",
        "",
        "| Step | Stage | Status |",
        "|---:|---|---|",
        "| 1 | Read raw CSV files (`data/raw/`) | DONE |",
        "| 2 | Inspect source datasets & Day 1 AMFI exploration | DONE |",
        "| 3 | Clean and transform 10 core datasets | DONE |",
        "| 4 | Save cleaned CSV files to `data/processed/` | DONE |",
        "| 5 | Quarantine invalid records to `data/rejected/` | DONE |",
        "| 6 | Execute star schema DDL (`sql/schema.sql`) | DONE |",
        "| 7 | Load cleaned data into `data/db/bluestock_mf.db` | DONE |",
        f"| 8 | Data quality validation ({quality_summary['passed_checks']}/{quality_summary['total_checks']} checks) | {'PASS' if quality_summary['failed_checks'] == 0 else 'FAIL'} |",
        f"| 9 | Database integrity & 10 SQL query validation | {'PASS' if db_summary['overall_ok'] else 'FAIL'} |",
        "| 10 | Generate Markdown audit reports (`reports/outputs/*.md`) | DONE |",
        "| 11 | Display final pipeline execution summary | DONE |",
        "",
        "## 2. Throughput Metrics",
        "",
        f"- **Core Datasets Processed:** {len(cleaning_results)} / 10",
        f"- **Total Raw Records Read:** {total_raw:,}",
        f"- **Total Clean Records Written:** {total_clean:,}",
        f"- **Total Core Rejected Records:** {total_rej:,}",
        f"- **Total Database Rows Loaded (Dimensions + Facts):** {total_db_rows:,}",
        f"- **Analytical Queries Verified:** {sum(1 for q in db_summary['query_results'] if q['status'] == 'PASS')} / {len(db_summary['query_results'])}",
        "",
    ]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
