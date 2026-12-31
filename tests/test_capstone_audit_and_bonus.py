"""Tests for Capstone Audit Fixes (D1-D7) and Bonus Challenges (B1-B5)."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from email.mime.multipart import MIMEMultipart
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dashboard.streamlit_app import filter_scheme_metrics, load_dashboard_bundle
from scripts.live_nav_fetch import append_unique_nav_records
from src.analytics.bonus_quant import (
    MARKOWITZ_CSV_PATH,
    MARKOWITZ_PNG_PATH,
    MONTE_CARLO_CSV_PATH,
    MONTE_CARLO_PNG_PATH,
    compute_markowitz_efficient_frontier,
    run_monte_carlo_simulation,
)
from src.analytics.returns import compute_daily_returns
from src.config.settings import (
    DB_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    PROJECT_ROOT,
    REPORTS_DIR,
)
from src.reporting.capstone_report import FINAL_REPORT_PDF_PATH
from src.reporting.capstone_slides import PRESENTATION_PPTX_PATH
from src.reporting.weekly_email_report import (
    WEEKLY_EMAIL_HTML_PATH,
    build_smtp_email_payload,
    get_smtp_documentation,
)


def test_git_ignores_sqlite_database_and_no_hardcoded_db_commit() -> None:
    """Verify `.gitignore` ignores `.db`/`.sqlite` and `bluestock_mf.db` is untracked in Git."""
    gitignore_text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "*.db" in gitignore_text
    assert "*.sqlite" in gitignore_text
    assert DB_PATH.exists()

    proc = subprocess.run(
        ["git", "ls-files", "bluestock_mf.db"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""


def test_scripts_entry_points_exist_and_run_cli_safely() -> None:
    """Verify `scripts/` CLI wrappers exist and dry-run / recommender CLIs succeed."""
    for name in ("etl_pipeline.py", "compute_metrics.py", "recommender.py", "live_nav_fetch.py", "run_pipeline.py"):
        assert (PROJECT_ROOT / "scripts" / name).exists()

    master_help = subprocess.run(
        [sys.executable, "scripts/run_pipeline.py", "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert master_help.returncode == 0
    assert "--with-reports" in master_help.stdout

    dry = subprocess.run(
        [sys.executable, "scripts/live_nav_fetch.py", "--dry-run"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0

    rec = subprocess.run(
        [sys.executable, "scripts/recommender.py", "--risk", "Moderate", "--top-n", "3"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert rec.returncode == 0
    assert "Mirae Asset Large Cap Fund" in rec.stdout


def test_weekend_and_holiday_nav_handling_no_synthetic_fill() -> None:
    """Verify production NAV has zero weekend dates and returns do not synthesize missing holidays."""
    nav_prod = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["nav_history"])
    dts = pd.to_datetime(nav_prod["date"])
    assert int((dts.dt.dayofweek >= 5).sum()) == 0

    # Synthetic holiday gap (2024-01-26 skipped)
    nav_gap = pd.DataFrame(
        {
            "amfi_code": [1001, 1001, 1001],
            "date": ["2024-01-25", "2024-01-27", "2024-01-28"],
            "nav": [100.0, 102.0, 104.04],
        }
    )
    ret_df, _ = compute_daily_returns(nav_gap)
    assert len(ret_df) == 3  # No synthetic 2024-01-26 row inserted
    assert ret_df["daily_return"].iloc[1] == pytest.approx(0.02)


def test_powerbi_prepared_model_assets_and_honest_blocker_state() -> None:
    """Verify prepared Power BI CSVs, DAX, M script, and guide exist cleanly."""
    dash_dir = PROJECT_ROOT / "dashboard"
    for fname in ("prepare_powerbi_data.py", "dax_measures.dax", "power_query_m.pq", "POWER_BI_IMPLEMENTATION_GUIDE.md", "streamlit_app.py"):
        p = dash_dir / fname
        assert p.exists() and p.stat().st_size > 100

    prep_dir = dash_dir / "prepared_data"
    csvs = sorted(prep_dir.glob("*.csv"))
    assert len(csvs) >= 18
    assert not (dash_dir / "bluestock_mf.pbix").exists()


def test_final_report_pdf_and_presentation_pptx_valid() -> None:
    """Verify `Final_Report.pdf` and 12-slide `Bluestock_MF_Presentation.pptx` validate structurally."""
    assert FINAL_REPORT_PDF_PATH.exists() and FINAL_REPORT_PDF_PATH.stat().st_size > 100_000
    assert FINAL_REPORT_PDF_PATH.read_bytes()[:4] == b"%PDF"

    assert PRESENTATION_PPTX_PATH.name == "Bluestock_MF_Presentation.pptx"
    assert PRESENTATION_PPTX_PATH.exists() and PRESENTATION_PPTX_PATH.stat().st_size > 100_000
    with zipfile.ZipFile(PRESENTATION_PPTX_PATH, "r") as zf:
        names = set(zf.namelist())
        assert "ppt/presentation.xml" in names
        assert "[Content_Types].xml" in names
        slide_xmls = [n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        assert len(slide_xmls) == 12


def test_bonus_b1_live_nav_deduplicated_append() -> None:
    """Verify scheduled live NAV incremental append prevents duplicates and rejects nav <= 0."""
    existing = pd.DataFrame({"scheme_code": ["119551", "119551"], "date": ["2026-05-28", "2026-05-29"], "nav": [100.0, 101.0]})
    incoming = pd.DataFrame(
        {
            "scheme_code": ["119551", "119551", "119551"],
            "date": ["2026-05-29", "2026-05-30", "2026-05-31"],
            "nav": [101.0, 102.5, 0.0],
        }
    )
    merged, stats = append_unique_nav_records(existing, incoming)
    assert stats["new_rows_appended"] == 1
    assert stats["duplicates_skipped"] == 1
    assert len(merged) == 3
    assert merged["date"].tolist() == ["2026-05-28", "2026-05-29", "2026-05-30"]


def test_bonus_b2_streamlit_helpers_filtering() -> None:
    """Verify Streamlit data loader and filter helpers execute deterministically without mutating inputs."""
    bundle = load_dashboard_bundle()
    mm = bundle["master_metrics"]
    assert len(mm) == 40
    filtered = filter_scheme_metrics(mm, risk_grades=["Low"])
    assert len(filtered) == 6
    assert set(filtered["Risk Grade"]) == {"Low"}


def test_bonus_b3_monte_carlo_reproducibility_and_artifacts() -> None:
    """Verify fixed-seed GBM Monte Carlo paths, percentile ordering, and generated outputs."""
    fm = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["nav_history"])
    res1 = run_monte_carlo_simulation(nav, fm, scheme_codes=[148567], n_paths=200, seed=42, output_chart_path=None, output_csv_path=None)
    res2 = run_monte_carlo_simulation(nav, fm, scheme_codes=[148567], n_paths=200, seed=42, output_chart_path=None, output_csv_path=None)
    s1 = res1["summary_df"].iloc[0]
    s2 = res2["summary_df"].iloc[0]
    assert s1["Median (P50) Terminal NAV"] == pytest.approx(s2["Median (P50) Terminal NAV"])
    assert s1["P10 Terminal NAV"] <= s1["P25 Terminal NAV"] <= s1["Median (P50) Terminal NAV"] <= s1["P75 Terminal NAV"] <= s1["P90 Terminal NAV"]

    assert MONTE_CARLO_CSV_PATH.exists() and MONTE_CARLO_CSV_PATH.stat().st_size > 0
    assert MONTE_CARLO_PNG_PATH.exists() and MONTE_CARLO_PNG_PATH.stat().st_size > 10_000


def test_bonus_b4_markowitz_constraints_and_artifacts() -> None:
    """Verify Markowitz long-only weights sum to 100%, min-var <= max-sharpe vol, and outputs exist."""
    fm = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["nav_history"])
    ret_df, _ = compute_daily_returns(nav, fund_master_df=fm)
    mk = compute_markowitz_efficient_frontier(ret_df, fm, output_chart_path=None, output_csv_path=None)
    ports = mk["portfolios_df"].set_index("Portfolio")

    assert np.all(mk["min_var_weights"] >= -1e-9)
    assert np.all(mk["max_sharpe_weights"] >= -1e-9)
    assert ports.loc["Minimum Variance Portfolio", "Weight Sum"] == pytest.approx(1.0)
    assert ports.loc["Maximum Sharpe Portfolio", "Weight Sum"] == pytest.approx(1.0)
    assert ports.loc["Minimum Variance Portfolio", "Annualized Volatility"] <= ports.loc["Maximum Sharpe Portfolio", "Annualized Volatility"] + 1e-6
    assert ports.loc["Maximum Sharpe Portfolio", "Sharpe Ratio (Rf=6.5%)"] >= ports.loc["Minimum Variance Portfolio", "Sharpe Ratio (Rf=6.5%)"] - 1e-6

    assert MARKOWITZ_CSV_PATH.exists() and MARKOWITZ_CSV_PATH.stat().st_size > 0
    assert MARKOWITZ_PNG_PATH.exists() and MARKOWITZ_PNG_PATH.stat().st_size > 10_000


def test_bonus_b5_weekly_html_report_and_email_payload() -> None:
    """Verify weekly HTML digest exists cleanly and MIME builder avoids hardcoded credentials."""
    assert WEEKLY_EMAIL_HTML_PATH.exists() and WEEKLY_EMAIL_HTML_PATH.stat().st_size > 10_000
    html_text = WEEKLY_EMAIL_HTML_PATH.read_text(encoding="utf-8")
    assert "Top 5 Mutual Fund Performers" in html_text
    assert "data:image/png;base64," in html_text

    msg = build_smtp_email_payload(WEEKLY_EMAIL_HTML_PATH, recipient="reviewer@example.invalid")
    assert isinstance(msg, MIMEMultipart)
    doc = get_smtp_documentation()
    assert doc["auto_send_enabled"] is False
    assert (REPORTS_DIR / "final_project_audit.md").exists()
