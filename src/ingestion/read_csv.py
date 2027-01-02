"""Day 1 data ingestion, fund master exploration, and AMFI code quality validation.

This module loads all base raw CSV datasets in `data/raw/`, profiles their
schemas and anomalies, dynamically identifies the fund master and NAV history
datasets, produces `reports/outputs/fund_master_exploration.txt`, validates AMFI scheme
codes across datasets without modifying raw data, and outputs
`data/processed/amfi_code_validation.csv` and `reports/outputs/data_quality_summary.txt`.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import (
    CORE_DATASET_FILES,
    PROCESSED_DATA_DIR,
    PROJECT_ROOT,
    RAW_DATA_DIR,
    REPORTS_OUTPUT_DIR,
)
from src.utils.logger import get_logger


def configure_logger() -> logging.Logger:
    """Create and configure a concise pipeline logger."""
    return get_logger("src.ingestion.read_csv")


def normalize_col_name(col_name: str) -> str:
    """Normalize a column name for resilient schema inspection."""
    return re.sub(r"[\s\-]+", "_", str(col_name).strip().lower())


def detect_column(
    df: pd.DataFrame,
    exact_priority: tuple[str, ...],
    contains_all: tuple[str, ...] = (),
    exclude_substrings: tuple[str, ...] = (),
) -> str | None:
    """Dynamically locate a column name by normalized exact and pattern matches.

    Args:
        df: Input DataFrame whose columns will be inspected.
        exact_priority: Ordered tuple of normalized exact names to prefer.
        contains_all: Fallback tokens that must all appear in normalized column name.
        exclude_substrings: Tokens that disqualify a fallback match.

    Returns:
        Original column name from `df.columns`, or None if no match is found.
    """
    norm_to_orig = {normalize_col_name(col): col for col in df.columns}

    for candidate in exact_priority:
        if candidate in norm_to_orig:
            return norm_to_orig[candidate]

    if contains_all:
        for norm_name, orig_name in norm_to_orig.items():
            if any(bad in norm_name for bad in exclude_substrings):
                continue
            if all(token in norm_name for token in contains_all):
                return orig_name

    return None


def normalize_amfi_code(value: Any) -> tuple[str | None, bool, str]:
    """Normalize an AMFI scheme code without silently dropping invalid values.

    Args:
        value: Raw value from a scheme code column.

    Returns:
        Tuple of (normalized_code_or_none, is_valid, validation_note).
    """
    if pd.isna(value):
        return None, False, "Null/missing value"

    raw_str = str(value).strip()
    if raw_str == "" or raw_str.lower() in {"nan", "none", "null", "na", "n/a"}:
        return None, False, "Empty or placeholder string"

    # Handle numeric CSV float representations like "125497.0" safely.
    if re.fullmatch(r"\d+\.0+", raw_str):
        raw_str = raw_str.split(".", 1)[0]

    if not re.fullmatch(r"\d+", raw_str):
        return raw_str, False, f"Non-numeric identifier: {raw_str!r}"

    # Strip leading sign/whitespace already handled; preserve digits as string.
    if int(raw_str) <= 0:
        return raw_str, False, f"Non-positive scheme code: {raw_str!r}"

    # Standard AMFI codes in India are typically 5-6 digits; flag unusually short/long codes.
    if len(raw_str) < 5 or len(raw_str) > 8:
        return raw_str, False, f"Unexpected digit length ({len(raw_str)}): {raw_str!r}"

    return raw_str, True, "Valid"


def read_csv_dataset(csv_path: Path) -> pd.DataFrame:
    """Read a single CSV file with structured error handling."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    try:
        return pd.read_csv(csv_path)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, OSError) as exc:
        raise RuntimeError(f"Failed to read CSV dataset {csv_path}: {exc}") from exc


def load_core_raw_datasets(
    raw_dir: Path = RAW_DATA_DIR,
    logger: logging.Logger | None = None,
) -> dict[str, pd.DataFrame]:
    """Load the 10 canonical core raw datasets keyed by logical dataset name."""
    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw data directory not found: {raw_dir}")

    log = logger or configure_logger()
    datasets: dict[str, pd.DataFrame] = {}
    for key, filename in CORE_DATASET_FILES.items():
        csv_path = raw_dir / filename
        df = read_csv_dataset(csv_path)
        datasets[key] = df
        log.info("Read raw dataset %-24s (%s): %d rows x %d cols", key, filename, len(df), df.shape[1])
    return datasets


def inspect_raw_datasets(
    datasets: dict[str, pd.DataFrame],
) -> dict[str, dict[str, Any]]:
    """Return structured inspection metadata (shape, nulls, duplicates, anomalies) per dataset."""
    inspection: dict[str, dict[str, Any]] = {}
    for name, df in datasets.items():
        inspection[name] = {
            "rows": int(len(df)),
            "columns": int(df.shape[1]),
            "column_names": list(df.columns),
            "null_counts": {col: int(cnt) for col, cnt in df.isna().sum().items() if cnt > 0},
            "total_nulls": int(df.isna().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()),
            "anomalies": detect_dataset_anomalies(name, df),
        }
    return inspection


def load_base_raw_datasets(
    raw_dir: Path = RAW_DATA_DIR,
) -> dict[str, pd.DataFrame]:
    """Load the provided numbered raw CSV datasets (`01_*.csv` .. `10_*.csv`, etc.).

    Live-fetched NAV files (`live_nav_*.csv`) are handled separately so base
    ingestion profiling remains distinct from live API outputs.
    """
    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw data directory not found: {raw_dir}")

    csv_files = sorted(
        p for p in raw_dir.glob("*.csv") if not p.name.startswith("live_nav_")
    )
    if not csv_files:
        raise FileNotFoundError(f"No raw CSV datasets found in {raw_dir}")

    datasets: dict[str, pd.DataFrame] = {}
    for csv_path in csv_files:
        datasets[csv_path.name] = read_csv_dataset(csv_path)
    return datasets


def load_live_clean_datasets(
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> dict[str, pd.DataFrame]:
    """Load cleaned live-fetched NAV datasets from `data/processed/` if present."""
    if not processed_dir.exists():
        return {}
    live_files = sorted(processed_dir.glob("live_nav_*_clean.csv"))
    return {p.name: pd.read_csv(p) for p in live_files}


def identify_dataset_by_role(
    datasets: dict[str, pd.DataFrame],
    role: str,
) -> tuple[str, pd.DataFrame]:
    """Dynamically identify the fund master or NAV history dataset by name and schema."""
    if role == "fund_master":
        scored: list[tuple[int, str]] = []
        for name, df in datasets.items():
            score = 0
            lname = name.lower()
            if "fund_master" in lname or "master" in lname:
                score += 10
            if detect_column(df, ("amfi_code", "scheme_code")) is not None:
                score += 3
            if detect_column(df, ("fund_house", "amc", "amc_name")) is not None:
                score += 3
            if detect_column(df, ("sub_category", "subcategory")) is not None:
                score += 2
            if detect_column(df, ("risk_category", "risk_grade")) is not None:
                score += 2
            scored.append((score, name))
        scored.sort(reverse=True)
        best_score, best_name = scored[0]
        if best_score < 6:
            raise ValueError("Could not reliably identify fund master dataset from raw CSVs.")
        return best_name, datasets[best_name]

    if role == "nav_history":
        scored = []
        for name, df in datasets.items():
            score = 0
            lname = name.lower()
            if "nav_history" in lname or "nav" in lname:
                score += 10
            if detect_column(df, ("amfi_code", "scheme_code")) is not None:
                score += 3
            if detect_column(df, ("nav", "net_asset_value")) is not None:
                score += 4
            if detect_column(df, ("date", "nav_date")) is not None:
                score += 3
            scored.append((score, name))
        scored.sort(reverse=True)
        best_score, best_name = scored[0]
        if best_score < 6:
            raise ValueError("Could not reliably identify NAV history dataset from raw CSVs.")
        return best_name, datasets[best_name]

    raise ValueError(f"Unsupported dataset role: {role}")


def detect_dataset_anomalies(name: str, df: pd.DataFrame) -> list[str]:
    """Identify dataset-level anomalies without mutating the source DataFrame."""
    anomalies: list[str] = []

    null_counts = df.isna().sum()
    for col, cnt in null_counts[null_counts > 0].items():
        pct = (int(cnt) / len(df) * 100.0) if len(df) else 0.0
        note = ""
        if "yoy" in col.lower():
            date_col = detect_column(df, ("month", "date"))
            if date_col:
                null_periods = df.loc[df[col].isna(), date_col].tolist()
                note = f" (periods: {null_periods[0]}..{null_periods[-1]})" if null_periods else ""
        anomalies.append(f"Missing values in `{col}`: {int(cnt)} ({pct:.2f}%){note}")

    # Check natural key uniqueness when identifiable columns exist.
    code_col = detect_column(df, ("amfi_code", "scheme_code"))
    date_col = detect_column(df, ("date", "month", "transaction_date", "portfolio_date"))
    if code_col and date_col and "investor_id" not in df.columns and "stock_symbol" not in df.columns:
        key_dups = int(df.duplicated(subset=[code_col, date_col]).sum())
        if key_dups > 0:
            anomalies.append(f"Duplicate ({code_col}, {date_col}) keys: {key_dups}")

    # Check non-negative numeric columns for negative values or sharp spikes.
    signed_tokens = ("return", "alpha", "drawdown", "inflow", "yoy", "growth", "change")
    for col in df.select_dtypes(include="number").columns:
        lcol = col.lower()
        series = df[col].dropna()
        if series.empty:
            continue
        if not any(tok in lcol for tok in signed_tokens):
            neg_cnt = int((series < 0).sum())
            if neg_cnt > 0:
                anomalies.append(f"Negative values in `{col}`: {neg_cnt} (min={series.min():.4f})")
        # Detect severe right-tail outliers (> 3x IQR above Q3 when Q3 > Q1).
        q1, median, q3 = float(series.quantile(0.25)), float(series.median()), float(series.quantile(0.75))
        iqr = q3 - q1
        if iqr > 0 and median > 0 and "code" not in lcol and "lumpsum" not in lcol:
            upper_fence = q3 + 3.0 * iqr
            extreme = df.loc[df[col] > upper_fence]
            if not extreme.empty and len(extreme) <= 3:
                max_val = float(series.max())
                ctx = ""
                if date_col and date_col in df.columns:
                    max_period = df.loc[df[col].idxmax(), date_col]
                    ctx = f" at {date_col}={max_period}"
                anomalies.append(
                    f"Extreme upper outlier(s) in `{col}`: {len(extreme)} row(s) > {upper_fence:.2f} "
                    f"(max={max_val:.2f} vs median={median:.2f}{ctx})"
                )

    # Check total vs component column consistency (e.g., folio breakdown).
    total_cols = [c for c in df.columns if c.lower().startswith("total_")]
    for tcol in total_cols:
        suffix = tcol[len("total_"):]
        part_cols = [
            c for c in df.columns if c != tcol and c.lower().endswith(suffix.lower())
        ]
        if len(part_cols) >= 2:
            diff = (df[tcol] - df[part_cols].sum(axis=1)).abs()
            mismatch_cnt = int((diff > 1e-6).sum())
            if mismatch_cnt > 0:
                anomalies.append(
                    f"Component sum vs `{tcol}` rounding/sum diffs in {mismatch_cnt}/{len(df)} rows "
                    f"(max diff={diff.max():.4f})"
                )

    return anomalies


def detect_cross_dataset_anomalies(datasets: dict[str, pd.DataFrame]) -> list[str]:
    """Identify cross-dataset schema and coverage anomalies without modifying data."""
    findings: list[str] = []
    fm = datasets.get("01_fund_master.csv")
    sp = datasets.get("07_scheme_performance.csv")
    it = datasets.get("08_investor_transactions.csv")
    ph = datasets.get("09_portfolio_holdings.csv")

    if fm is not None and sp is not None and "amfi_code" in fm.columns and "amfi_code" in sp.columns:
        merged = fm.merge(sp, on="amfi_code", suffixes=("_master", "_perf"))
        if "category_master" in merged.columns and "category_perf" in merged.columns:
            cat_diff = int((merged["category_master"] != merged["category_perf"]).sum())
            if cat_diff > 0:
                findings.append(
                    f"`07_scheme_performance.csv` `category` differs from `01_fund_master.csv` `category` "
                    f"for {cat_diff}/{len(merged)} schemes (performance `category` holds fund-master `sub_category` values)."
                )
        if "risk_category" in merged.columns and "risk_grade" in merged.columns:
            risk_diff = int((merged["risk_category"] != merged["risk_grade"]).sum())
            findings.append(
                f"`01_fund_master.csv` (`risk_category`) vs `07_scheme_performance.csv` (`risk_grade`): "
                f"{len(merged) - risk_diff}/{len(merged)} aligned."
            )

    if fm is not None and ph is not None and "amfi_code" in fm.columns and "amfi_code" in ph.columns:
        fm_codes = set(fm["amfi_code"].dropna())
        ph_codes = set(ph["amfi_code"].dropna())
        missing_in_ph = sorted(fm_codes - ph_codes)
        if missing_in_ph:
            missing_cats = (
                fm.loc[fm["amfi_code"].isin(missing_in_ph), "category"].value_counts().to_dict()
                if "category" in fm.columns
                else {}
            )
            findings.append(
                f"`09_portfolio_holdings.csv` covers {len(ph_codes)}/{len(fm_codes)} schemes; "
                f"{len(missing_in_ph)} schemes absent ({missing_cats}): {missing_in_ph}."
            )

    if fm is not None and it is not None and "amfi_code" in fm.columns and "amfi_code" in it.columns:
        fm_codes = set(fm["amfi_code"].dropna())
        it_codes = set(it["amfi_code"].dropna())
        orphan_tx = sorted(it_codes - fm_codes)
        if orphan_tx:
            findings.append(
                f"`08_investor_transactions.csv` contains {len(orphan_tx)} AMFI code(s) absent from fund master: {orphan_tx}."
            )
        else:
            findings.append(
                f"`08_investor_transactions.csv` covers all {len(it_codes)}/{len(fm_codes)} fund master AMFI codes with 0 orphans."
            )

    return findings


def summarize_raw_datasets(
    datasets: dict[str, pd.DataFrame],
    logger: logging.Logger,
) -> None:
    """Print detailed ingestion profiles, heads, missingness, duplicates, and anomalies."""
    logger.info("Loaded %d raw CSV datasets from %s", len(datasets), RAW_DATA_DIR.relative_to(PROJECT_ROOT))
    print("\n" + "=" * 90)
    print("RAW DATASET INGESTION OVERVIEW")
    print("=" * 90)
    for name, df in datasets.items():
        null_by_col = df.isna().sum()
        total_nulls = int(null_by_col.sum())
        dup_rows = int(df.duplicated().sum())
        anomalies = detect_dataset_anomalies(name, df)

        print(f"\n--- Dataset: {name} ---")
        print(f"Shape           : {df.shape}")
        print(f"Columns ({df.shape[1]})    : {list(df.columns)}")
        print("Data types:")
        for col, dtype in df.dtypes.items():
            print(f"  - {col:<28}: {dtype}")
        print(f"Total missing values : {total_nulls}")
        print("Missing values per column:")
        for col, cnt in null_by_col.items():
            print(f"  - {col:<28}: {int(cnt)}")
        print(f"Duplicate records    : {dup_rows}")
        print("Anomalies detected   :")
        if anomalies:
            for item in anomalies:
                print(f"  * {item}")
        else:
            print("  * None detected")
        print("First 5 rows (.head()):")
        print(df.head(5).to_string())

    cross_anomalies = detect_cross_dataset_anomalies(datasets)
    print("\n" + "-" * 90)
    print("CROSS-DATASET ANOMALY OBSERVATIONS")
    print("-" * 90)
    for item in cross_anomalies:
        print(f"  * {item}")


def explore_fund_master(
    fund_master_name: str,
    fund_master_df: pd.DataFrame,
    datasets: dict[str, pd.DataFrame],
    report_path: Path = REPORTS_OUTPUT_DIR / "fund_master_exploration.txt",
) -> str:
    """Explore the fund master dataset and save a structured report.

    Dynamically inspects column names rather than assuming fixed names.
    """
    code_col = detect_column(
        fund_master_df,
        ("amfi_code", "scheme_code", "amfi_scheme_code"),
        contains_all=("amfi",),
    ) or detect_column(fund_master_df, (), contains_all=("scheme", "code"))
    house_col = detect_column(
        fund_master_df,
        ("fund_house", "amc", "amc_name", "mutual_fund"),
        contains_all=("fund", "house"),
    )
    name_col = detect_column(
        fund_master_df,
        ("scheme_name", "fund_name"),
        contains_all=("scheme", "name"),
    )
    cat_col = detect_column(
        fund_master_df,
        ("category", "scheme_category", "fund_category"),
        contains_all=("category",),
        exclude_substrings=("sub", "risk", "sebi", "code"),
    )
    subcat_col = detect_column(
        fund_master_df,
        ("sub_category", "subcategory", "sub_cat"),
        contains_all=("sub", "cat"),
    )
    risk_col = detect_column(
        fund_master_df,
        ("risk_grade", "risk_category", "risk_level", "risk"),
        contains_all=("risk",),
    )
    plan_col = detect_column(
        fund_master_df,
        ("plan", "plan_type"),
        contains_all=("plan",),
    )

    total_rows = len(fund_master_df)
    unique_codes = (
        fund_master_df[code_col].nunique(dropna=True) if code_col else total_rows
    )
    dup_code_df = (
        fund_master_df[fund_master_df.duplicated(subset=[code_col], keep=False)]
        if code_col
        else pd.DataFrame()
    )
    dup_row_count = int(fund_master_df.duplicated().sum())

    missing_series = fund_master_df.isna().sum()
    important_cols = [
        c
        for c in (code_col, house_col, name_col, cat_col, subcat_col, risk_col, plan_col)
        if c is not None
    ]
    for extra in ("launch_date", "benchmark", "expense_ratio_pct", "exit_load_pct", "fund_manager", "sebi_category_code"):
        if extra in fund_master_df.columns and extra not in important_cols:
            important_cols.append(extra)

    lines: list[str] = []
    lines.append("=" * 80)
    lines.append("FUND MASTER DATASET EXPLORATION REPORT")
    lines.append("=" * 80)
    lines.append(f"Source File            : data/raw/{fund_master_name}")
    lines.append(f"Total Rows             : {total_rows}")
    lines.append(f"Total Columns          : {fund_master_df.shape[1]}")
    lines.append(f"Total Unique Schemes   : {unique_codes} (by `{code_col}`)")
    lines.append(f"Exact Duplicate Rows   : {dup_row_count}")
    lines.append(f"Duplicate Scheme Codes : {len(dup_code_df)} row(s) involved")
    lines.append("")
    lines.append("Detected Schema Mapping:")
    lines.append(f"  - Scheme Code Column   : {code_col}")
    lines.append(f"  - Fund House Column    : {house_col}")
    lines.append(f"  - Scheme Name Column   : {name_col}")
    lines.append(f"  - Category Column      : {cat_col}")
    lines.append(f"  - Sub-Category Column  : {subcat_col}")
    lines.append(f"  - Risk Column          : {risk_col}")
    lines.append(f"  - Plan Column          : {plan_col}")
    lines.append("")

    def add_unique_section(title: str, col: str | None) -> None:
        """Append unique value frequency breakdown for a fund master metadata column."""
        lines.append("-" * 80)
        lines.append(title)
        lines.append("-" * 80)
        if col is None:
            lines.append("Column not present in fund master dataset.")
            lines.append("")
            return
        counts = fund_master_df[col].value_counts(dropna=False)
        lines.append(f"Unique count ({col}): {fund_master_df[col].nunique(dropna=True)}")
        for val, cnt in counts.items():
            lines.append(f"  - {val}: {cnt}")
        lines.append("")

    add_unique_section("1. UNIQUE FUND HOUSES", house_col)
    add_unique_section("2. UNIQUE FUND CATEGORIES", cat_col)
    add_unique_section("3. UNIQUE SUB-CATEGORIES", subcat_col)
    add_unique_section(f"4. UNIQUE RISK GRADES / CATEGORIES ({risk_col})", risk_col)

    # Check if 07_scheme_performance.csv provides an explicit `risk_grade` column too.
    perf_df = datasets.get("07_scheme_performance.csv")
    if perf_df is not None and "risk_grade" in perf_df.columns:
        lines.append("Cross-check with 07_scheme_performance.csv (`risk_grade`):")
        for val, cnt in perf_df["risk_grade"].value_counts(dropna=False).items():
            lines.append(f"  - {val}: {cnt}")
        lines.append("")

    if plan_col:
        add_unique_section("5. PLAN TYPE BREAKDOWN", plan_col)

    lines.append("-" * 80)
    lines.append("6. MISSING VALUES IN IMPORTANT COLUMNS")
    lines.append("-" * 80)
    for col in important_cols:
        null_cnt = int(missing_series[col])
        pct = (null_cnt / total_rows * 100) if total_rows else 0.0
        lines.append(f"  - {col:<22}: {null_cnt} ({pct:.2f}%)")
    other_nulls = missing_series[missing_series > 0]
    lines.append(f"Total missing cells across all columns: {int(missing_series.sum())}")
    if not other_nulls.empty:
        lines.append("Columns with non-zero missing values:")
        for col, cnt in other_nulls.items():
            lines.append(f"  - {col}: {int(cnt)}")
    lines.append("")

    lines.append("-" * 80)
    lines.append("7. DUPLICATE AMFI SCHEME CODES")
    lines.append("-" * 80)
    if code_col is None:
        lines.append("Scheme code column not found.")
    elif dup_code_df.empty:
        lines.append(f"No duplicate `{code_col}` values found across {total_rows} schemes.")
    else:
        lines.append(f"Found {len(dup_code_df)} rows with duplicate `{code_col}` values:")
        lines.append(dup_code_df[[code_col, name_col]].to_string(index=False))
    lines.append("")

    lines.append("-" * 80)
    lines.append("8. DISTRIBUTION OF SCHEMES BY FUND HOUSE AND CATEGORY")
    lines.append("-" * 80)
    if house_col and cat_col:
        cross_tab = pd.crosstab(
            fund_master_df[house_col],
            fund_master_df[cat_col],
            margins=True,
            margins_name="Total",
        )
        lines.append(cross_tab.to_string())
        lines.append("")
    if house_col and subcat_col:
        lines.append("Distribution by Fund House and Sub-Category:")
        sub_cross = pd.crosstab(
            fund_master_df[house_col],
            fund_master_df[subcat_col],
            margins=True,
            margins_name="Total",
        )
        lines.append(sub_cross.to_string())
        lines.append("")

    report_text = "\n".join(lines)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_text, encoding="utf-8")
    return report_text


def validate_amfi_codes(
    fund_master_name: str,
    fund_master_df: pd.DataFrame,
    nav_history_name: str,
    nav_history_df: pd.DataFrame,
    live_datasets: dict[str, pd.DataFrame],
    validation_csv_path: Path = PROCESSED_DATA_DIR / "amfi_code_validation.csv",
    summary_report_path: Path = REPORTS_OUTPUT_DIR / "data_quality_summary.txt",
) -> tuple[pd.DataFrame, str]:
    """Validate AMFI scheme codes between fund master, NAV history, and live NAV files.

    Does not silently drop unmatched rows or mutate source datasets.
    """
    fm_code_col = detect_column(
        fund_master_df,
        ("amfi_code", "scheme_code", "amfi_scheme_code"),
        contains_all=("amfi",),
    ) or detect_column(fund_master_df, (), contains_all=("scheme", "code"))
    fm_name_col = detect_column(
        fund_master_df,
        ("scheme_name", "fund_name"),
        contains_all=("scheme", "name"),
    )
    fm_house_col = detect_column(
        fund_master_df,
        ("fund_house", "amc", "amc_name"),
        contains_all=("fund", "house"),
    )

    nh_code_col = detect_column(
        nav_history_df,
        ("amfi_code", "scheme_code", "amfi_scheme_code"),
        contains_all=("amfi",),
    ) or detect_column(nav_history_df, (), contains_all=("scheme", "code"))
    nh_date_col = detect_column(
        nav_history_df,
        ("date", "nav_date"),
        contains_all=("date",),
    )

    if fm_code_col is None or nh_code_col is None:
        raise ValueError(
            f"Unable to detect scheme code columns: fund_master={fm_code_col}, nav_history={nh_code_col}"
        )

    # Normalize codes without dropping or modifying source DataFrames.
    fm_parsed = fund_master_df[fm_code_col].apply(normalize_amfi_code)
    fm_work = pd.DataFrame(
        {
            "raw_code": fund_master_df[fm_code_col],
            "norm_code": fm_parsed.apply(lambda x: x[0]),
            "is_valid": fm_parsed.apply(lambda x: x[1]),
            "validation_note": fm_parsed.apply(lambda x: x[2]),
            "scheme_name": fund_master_df[fm_name_col] if fm_name_col else "",
            "fund_house": fund_master_df[fm_house_col] if fm_house_col else "",
        }
    )

    nh_parsed = nav_history_df[nh_code_col].apply(normalize_amfi_code)
    nh_work = pd.DataFrame(
        {
            "raw_code": nav_history_df[nh_code_col],
            "norm_code": nh_parsed.apply(lambda x: x[0]),
            "is_valid": nh_parsed.apply(lambda x: x[1]),
            "validation_note": nh_parsed.apply(lambda x: x[2]),
            "date": nav_history_df[nh_date_col] if nh_date_col else None,
        }
    )

    fm_total_rows = len(fm_work)
    fm_valid_df = fm_work[fm_work["is_valid"]].copy()
    fm_invalid_df = fm_work[~fm_work["is_valid"]].copy()
    fm_unique_codes = sorted(fm_valid_df["norm_code"].dropna().unique().tolist())

    fm_dup_counts = fm_valid_df["norm_code"].value_counts()
    fm_duplicate_codes = sorted(fm_dup_counts[fm_dup_counts > 1].index.tolist())

    nh_total_rows = len(nh_work)
    nh_valid_df = nh_work[nh_work["is_valid"]].copy()
    nh_invalid_df = nh_work[~nh_work["is_valid"]].copy()
    nh_unique_codes = sorted(nh_valid_df["norm_code"].dropna().unique().tolist())

    nh_dup_date_count = (
        int(nh_work.duplicated(subset=["norm_code", "date"]).sum())
        if nh_date_col is not None
        else 0
    )

    fm_set = set(fm_unique_codes)
    nh_set = set(nh_unique_codes)

    matched_codes = sorted(fm_set & nh_set)
    missing_from_nav_history = sorted(fm_set - nh_set)
    orphan_in_nav_history = sorted(nh_set - fm_set)
    all_unmatched_codes = sorted(set(missing_from_nav_history) | set(orphan_in_nav_history))

    nh_code_stats = (
        nh_valid_df.groupby("norm_code")
        .agg(
            nav_history_records=("norm_code", "size"),
            nav_min_date=("date", "min") if nh_date_col else ("norm_code", "size"),
            nav_max_date=("date", "max") if nh_date_col else ("norm_code", "size"),
        )
        .to_dict(orient="index")
    )

    # Index live-fetched NAV datasets for cross-validation.
    live_by_code: dict[str, dict[str, Any]] = {}
    for live_fname, live_df in live_datasets.items():
        live_code_col = detect_column(
            live_df,
            ("scheme_code", "amfi_code"),
            contains_all=("code",),
        )
        if live_code_col is None or live_df.empty:
            continue
        norm_code, is_valid, _ = normalize_amfi_code(live_df[live_code_col].iloc[0])
        if not norm_code:
            continue
        live_name_col = detect_column(live_df, ("scheme_name",), contains_all=("scheme", "name"))
        live_house_col = detect_column(live_df, ("fund_house",), contains_all=("fund", "house"))
        live_date_col = detect_column(live_df, ("date",), contains_all=("date",))
        live_nav_col = detect_column(live_df, ("nav",), contains_all=("nav",))
        live_by_code[norm_code] = {
            "live_file": live_fname,
            "live_records": len(live_df),
            "live_scheme_name": str(live_df[live_name_col].iloc[0]) if live_name_col else "",
            "live_fund_house": str(live_df[live_house_col].iloc[0]) if live_house_col else "",
            "live_latest_date": str(live_df[live_date_col].iloc[-1]) if live_date_col else "",
            "live_latest_nav": float(live_df[live_nav_col].iloc[-1]) if live_nav_col else None,
            "live_code_valid": is_valid,
        }

    fm_lookup = (
        fm_valid_df.drop_duplicates(subset=["norm_code"], keep="first")
        .set_index("norm_code")
        .to_dict(orient="index")
    )

    all_codes_union = sorted(fm_set | nh_set | set(live_by_code.keys()))
    validation_rows: list[dict[str, Any]] = []
    live_name_discrepancies: list[dict[str, str]] = []

    for code in all_codes_union:
        in_fm = code in fm_set
        in_nh = code in nh_set
        in_live = code in live_by_code

        fm_meta = fm_lookup.get(code, {})
        nh_meta = nh_code_stats.get(code, {})
        live_meta = live_by_code.get(code, {})

        fm_name = str(fm_meta.get("scheme_name", ""))
        fm_house = str(fm_meta.get("fund_house", ""))
        live_name = str(live_meta.get("live_scheme_name", ""))
        live_house = str(live_meta.get("live_fund_house", ""))

        if in_fm and in_nh:
            core_status = "MATCHED"
        elif in_fm and not in_nh:
            core_status = "MISSING_IN_NAV_HISTORY"
        elif not in_fm and in_nh:
            core_status = "ORPHAN_IN_NAV_HISTORY"
        else:
            core_status = "LIVE_ONLY_NOT_IN_MASTER"

        fm_count = int(fm_dup_counts.get(code, 0))
        is_duplicate_in_fm = fm_count > 1

        # Compare scheme name, fund house, and plan consistency when live metadata exists.
        live_metadata_match = "NOT_FETCHED"
        if in_live and in_fm:
            fm_tokens = set(re.findall(r"[a-z0-9]+", fm_name.lower())) - {
                "fund",
                "plan",
                "growth",
                "regular",
                "direct",
                "option",
                "idcw",
                "dividend",
            }
            live_tokens = set(re.findall(r"[a-z0-9]+", live_name.lower())) - {
                "fund",
                "plan",
                "growth",
                "regular",
                "direct",
                "option",
                "idcw",
                "dividend",
            }
            overlap = fm_tokens & live_tokens
            fm_plan_tag = "direct" if "direct" in fm_name.lower() else ("regular" if "regular" in fm_name.lower() else "")
            live_plan_tag = "direct" if "direct" in live_name.lower() else ("regular" if "regular" in live_name.lower() else "")

            if len(overlap) < 2:
                live_metadata_match = "SCHEME_MISMATCH"
                live_name_discrepancies.append(
                    {
                        "amfi_code": code,
                        "issue": "Different scheme / fund house",
                        "fund_master_name": fm_name,
                        "fund_master_house": fm_house,
                        "live_api_name": live_name,
                        "live_api_house": live_house,
                    }
                )
            elif fm_plan_tag and live_plan_tag and fm_plan_tag != live_plan_tag:
                live_metadata_match = "PLAN_MISMATCH"
                live_name_discrepancies.append(
                    {
                        "amfi_code": code,
                        "issue": f"Plan mismatch ({fm_plan_tag.title()} vs {live_plan_tag.title()})",
                        "fund_master_name": fm_name,
                        "fund_master_house": fm_house,
                        "live_api_name": live_name,
                        "live_api_house": live_house,
                    }
                )
            else:
                live_metadata_match = "MATCH"
        elif in_live and not in_fm:
            live_metadata_match = "NOT_IN_FUND_MASTER"

        validation_rows.append(
            {
                "amfi_code": code,
                "fund_master_scheme_name": fm_name,
                "fund_master_fund_house": fm_house,
                "in_fund_master": in_fm,
                "fund_master_occurrences": fm_count,
                "is_duplicate_in_fund_master": is_duplicate_in_fm,
                "in_nav_history": in_nh,
                "nav_history_records": int(nh_meta.get("nav_history_records", 0)),
                "nav_history_min_date": str(nh_meta.get("nav_min_date", "")),
                "nav_history_max_date": str(nh_meta.get("nav_max_date", "")),
                "core_validation_status": core_status,
                "in_live_nav": in_live,
                "live_nav_records": int(live_meta.get("live_records", 0)),
                "live_api_scheme_name": live_name,
                "live_api_fund_house": live_house,
                "live_latest_date": str(live_meta.get("live_latest_date", "")),
                "live_latest_nav": live_meta.get("live_latest_nav"),
                "live_metadata_match": live_metadata_match,
            }
        )

    # Also include invalid/null rows explicitly if any exist in either source dataset.
    for idx, row in fm_invalid_df.iterrows():
        validation_rows.append(
            {
                "amfi_code": str(row["raw_code"]),
                "fund_master_scheme_name": str(row["scheme_name"]),
                "fund_master_fund_house": str(row["fund_house"]),
                "in_fund_master": True,
                "fund_master_occurrences": 1,
                "is_duplicate_in_fund_master": False,
                "in_nav_history": False,
                "nav_history_records": 0,
                "nav_history_min_date": "",
                "nav_history_max_date": "",
                "core_validation_status": f"INVALID_IN_FUND_MASTER: {row['validation_note']}",
                "in_live_nav": False,
                "live_nav_records": 0,
                "live_api_scheme_name": "",
                "live_api_fund_house": "",
                "live_latest_date": "",
                "live_latest_nav": None,
                "live_metadata_match": "N/A",
            }
        )

    for idx, row in nh_invalid_df.drop_duplicates(subset=["raw_code"]).iterrows():
        validation_rows.append(
            {
                "amfi_code": str(row["raw_code"]),
                "fund_master_scheme_name": "",
                "fund_master_fund_house": "",
                "in_fund_master": False,
                "fund_master_occurrences": 0,
                "is_duplicate_in_fund_master": False,
                "in_nav_history": True,
                "nav_history_records": int((nh_invalid_df["raw_code"] == row["raw_code"]).sum()),
                "nav_history_min_date": "",
                "nav_history_max_date": "",
                "core_validation_status": f"INVALID_IN_NAV_HISTORY: {row['validation_note']}",
                "in_live_nav": False,
                "live_nav_records": 0,
                "live_api_scheme_name": "",
                "live_api_fund_house": "",
                "live_latest_date": "",
                "live_latest_nav": None,
                "live_metadata_match": "N/A",
            }
        )

    validation_df = pd.DataFrame(validation_rows)
    validation_csv_path.parent.mkdir(parents=True, exist_ok=True)
    validation_df.to_csv(validation_csv_path, index=False)

    # Determine validation status honestly.
    has_core_issues = bool(
        missing_from_nav_history
        or orphan_in_nav_history
        or fm_duplicate_codes
        or not fm_invalid_df.empty
        or not nh_invalid_df.empty
        or nh_dup_date_count > 0
    )
    core_status_label = (
        "FAILED - Discrepancies Detected"
        if has_core_issues
        else "PASSED - Full Fund Master & Historical NAV Referential Match"
    )
    if live_name_discrepancies:
        overall_status = (
            f"{core_status_label} (WITH LIVE MFAPI METADATA WARNINGS)"
        )
    else:
        overall_status = core_status_label

    lines: list[str] = []
    lines.append("=" * 80)
    lines.append("AMFI CODE DATA QUALITY & VALIDATION SUMMARY")
    lines.append("=" * 80)
    lines.append(f"Fund Master Source        : data/raw/{fund_master_name} (column: `{fm_code_col}`)")
    lines.append(f"NAV History Source        : data/raw/{nav_history_name} (column: `{nh_code_col}`)")
    lines.append(f"Validation Output CSV     : data/processed/{validation_csv_path.name}")
    lines.append(f"Validation Status         : {overall_status}")
    lines.append("")
    lines.append("-" * 80)
    lines.append("1. FUND MASTER vs HISTORICAL NAV COUNTS")
    lines.append("-" * 80)
    lines.append(f"Total fund master codes (rows)     : {fm_total_rows}")
    lines.append(f"Total unique fund master codes     : {len(fm_unique_codes)}")
    lines.append(f"Total NAV history code rows        : {nh_total_rows}")
    lines.append(f"Total unique NAV history codes     : {len(nh_unique_codes)}")
    lines.append(f"Total matched codes                : {len(matched_codes)}")
    lines.append(f"Total unmatched codes              : {len(all_unmatched_codes)}")
    lines.append(f"  - Missing in NAV history         : {len(missing_from_nav_history)}")
    lines.append(f"  - Extra/orphan in NAV history    : {len(orphan_in_nav_history)}")
    lines.append(f"Duplicate codes in fund master     : {len(fm_duplicate_codes)}")
    lines.append(f"Duplicate (code, date) in NAV hist : {nh_dup_date_count}")
    lines.append(f"Null/invalid codes in fund master  : {len(fm_invalid_df)}")
    lines.append(f"Null/invalid codes in NAV history  : {len(nh_invalid_df)}")
    lines.append("")
    lines.append("-" * 80)
    lines.append("2. MISSING, UNMATCHED, DUPLICATE & INVALID DETAILS")
    lines.append("-" * 80)
    lines.append(
        f"Missing codes (in fund master, absent in NAV history): {missing_from_nav_history or 'None'}"
    )
    lines.append(
        f"Orphan codes (in NAV history, absent in fund master) : {orphan_in_nav_history or 'None'}"
    )
    lines.append(
        f"Duplicate fund master codes                          : {fm_duplicate_codes or 'None'}"
    )
    if not fm_invalid_df.empty:
        lines.append("Invalid/Null fund master codes:")
        lines.append(fm_invalid_df.to_string(index=False))
    else:
        lines.append("Invalid/Null fund master codes                       : None")
    if not nh_invalid_df.empty:
        lines.append("Invalid/Null NAV history codes:")
        lines.append(nh_invalid_df.head(20).to_string(index=False))
    else:
        lines.append("Invalid/Null NAV history codes                       : None")
    lines.append("")
    lines.append("-" * 80)
    lines.append("3. LIVE MFAPI CROSS-VALIDATION (6 TARGET SCHEMES)")
    lines.append("-" * 80)
    if not live_by_code:
        lines.append("No cleaned live NAV datasets found in data/processed/ yet.")
    else:
        live_codes_in_fm = sorted(set(live_by_code.keys()) & fm_set)
        live_codes_not_in_fm = sorted(set(live_by_code.keys()) - fm_set)
        fm_not_in_live = sorted(fm_set - set(live_by_code.keys()))
        lines.append(f"Live NAV files inspected           : {len(live_by_code)}")
        lines.append(f"Live codes present in fund master  : {len(live_codes_in_fm)} -> {live_codes_in_fm}")
        lines.append(f"Live codes absent from fund master : {len(live_codes_not_in_fm)} -> {live_codes_not_in_fm}")
        lines.append(f"Fund master codes not in live batch: {len(fm_not_in_live)} (expected: only 6 live schemes fetched)")
        if live_name_discrepancies:
            lines.append("")
            lines.append("CRITICAL METADATA DISCREPANCIES BETWEEN FUND MASTER AND LIVE MFAPI:")
            for disc in live_name_discrepancies:
                lines.append(
                    f"  - AMFI Code {disc['amfi_code']} [{disc['issue']}]: "
                    f"Fund Master says '{disc['fund_master_name']}' ({disc['fund_master_house']}), "
                    f"whereas live MFAPI returns '{disc['live_api_name']}' ({disc['live_api_house']})."
                )
        else:
            lines.append("All live-fetched scheme names match fund master metadata.")
    lines.append("")
    lines.append("-" * 80)
    lines.append("4. EXPLANATION OF FINDINGS & DISCREPANCIES")
    lines.append("-" * 80)
    if not has_core_issues:
        per_code_counts = nh_valid_df.groupby("norm_code").size()
        min_rows_per_code = int(per_code_counts.min()) if not per_code_counts.empty else 0
        max_rows_per_code = int(per_code_counts.max()) if not per_code_counts.empty else 0
        date_span = (
            f" from {nav_history_df[nh_date_col].min()} to {nav_history_df[nh_date_col].max()}"
            if nh_date_col is not None
            else ""
        )
        lines.append(
            f"- Internal CSV consistency: Every one of the {len(fm_unique_codes)} unique AMFI "
            f"codes in `{fund_master_name}` matches 1-to-1 with `{nav_history_name}` "
            f"({nh_total_rows} NAV records; {min_rows_per_code}-{max_rows_per_code} trading days per scheme{date_span})."
        )
    else:
        lines.append(
            "- Internal CSV discrepancies were found between fund master and NAV history; "
            "see unmatched/duplicate/invalid lists above."
        )
    if live_name_discrepancies:
        lines.append(
            f"- External AMFI verification finding: All {len(live_name_discrepancies)} of the "
            f"{len(live_by_code)} live-fetched target AMFI codes exhibit scheme name, fund house, "
            "or plan discrepancies between the provided static project CSVs and live official "
            "MFAPI responses (for instance, 125497 maps to 'SBI SMALL CAP FUND - Direct Plan - Growth' "
            "on api.mfapi.in, while 01_fund_master.csv labels it 'HDFC Top 100 Fund - Direct Plan - Growth'; "
            "and 118632 maps to Nippon India Large Cap Direct Plan on api.mfapi.in vs Regular Plan in "
            "01_fund_master.csv). Neither dataset was modified; all discrepancies are preserved and flagged."
        )
    lines.append("")

    summary_text = "\n".join(lines)
    summary_report_path.parent.mkdir(parents=True, exist_ok=True)
    summary_report_path.write_text(summary_text, encoding="utf-8")
    return validation_df, summary_text


def main() -> int:
    """Run Day 1 dataset ingestion, fund master exploration, and AMFI validation."""
    logger = configure_logger()
    datasets = load_base_raw_datasets()
    summarize_raw_datasets(datasets, logger)

    fm_name, fm_df = identify_dataset_by_role(datasets, "fund_master")
    nh_name, nh_df = identify_dataset_by_role(datasets, "nav_history")
    logger.info("Identified Fund Master: %s | NAV History: %s", fm_name, nh_name)

    exploration_text = explore_fund_master(fm_name, fm_df, datasets)
    print("\n" + exploration_text)

    live_datasets = load_live_clean_datasets()
    _, quality_text = validate_amfi_codes(
        fund_master_name=fm_name,
        fund_master_df=fm_df,
        nav_history_name=nh_name,
        nav_history_df=nh_df,
        live_datasets=live_datasets,
    )
    print("\n" + quality_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
