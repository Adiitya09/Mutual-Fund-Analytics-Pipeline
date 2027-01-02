"""Automated Weekly HTML Performance Digest Generator & Email Config (Bonus B5)."""

from __future__ import annotations

import base64
import html
import os
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config.settings import (  # noqa: E402
    BENCHMARK_COMPARISON_PNG_PATH,
    FUND_SCORECARD_PATH,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    REPORTS_OUTPUT_DIR,
    ROLLING_SHARPE_CHART_PATH,
    VAR_CVAR_REPORT_PATH,
)
from src.utils.logger import get_logger  # noqa: E402

WEEKLY_EMAIL_HTML_PATH: Path = REPORTS_OUTPUT_DIR / "weekly_performance_report.html"


def _embed_png_data_uri(png_path: Path) -> str:
    """Base64-encode PNG image for standalone self-contained HTML email rendering."""
    if not png_path.exists():
        return ""
    raw = png_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def generate_weekly_html_report(
    output_path: Path = WEEKLY_EMAIL_HTML_PATH,
) -> Path:
    """Generate `reports/outputs/weekly_performance_report.html` summarizing AUM, SIP, Scorecard & VaR."""
    aum = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["aum_by_fund_house"])
    sip = pd.read_csv(PROCESSED_DATA_DIR / PROCESSED_DATASET_FILES["monthly_sip_inflows"]).sort_values("month")
    scorecard = pd.read_csv(FUND_SCORECARD_PATH)
    var_df = pd.read_csv(VAR_CVAR_REPORT_PATH)

    latest_aum_dt = aum["date"].max()
    latest_aum_total_cr = float(aum.loc[aum["date"] == latest_aum_dt, "aum_crore"].sum())
    top_house = aum.loc[aum["date"] == latest_aum_dt].sort_values("aum_crore", ascending=False).iloc[0]
    latest_sip_row = sip.iloc[-1]

    merged = scorecard.merge(
        var_df[["AMFI Code", "Risk Grade", "VaR 95% (Positive Loss)", "CVaR 95% (Positive Loss)"]],
        left_on="Scheme Code",
        right_on="AMFI Code",
        how="left",
    )
    top5 = merged.head(5)
    bottom5 = merged.tail(5)

    def _rows_html(df: pd.DataFrame) -> str:
        trs = []
        for _, r in df.iterrows():
            trs.append(
                "<tr>"
                f"<td>{int(r['Rank'])}</td>"
                f"<td>{html.escape(str(r['Fund Name']))}</td>"
                f"<td>{html.escape(str(r['Risk Grade']))}</td>"
                f"<td style='text-align:right'>{r['3Y CAGR']*100:.2f}%</td>"
                f"<td style='text-align:right'>{r['Sharpe Ratio']:.2f}</td>"
                f"<td style='text-align:right'>{r['VaR 95% (Positive Loss)']*100:.2f}%</td>"
                f"<td style='text-align:right'><strong>{r['Composite Score']:.2f}</strong></td>"
                "</tr>"
            )
        return "".join(trs)

    bmk_uri = _embed_png_data_uri(BENCHMARK_COMPARISON_PNG_PATH)
    rs_uri = _embed_png_data_uri(ROLLING_SHARPE_CHART_PATH)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bluestock Weekly Mutual Fund Performance Report</title>
</head>
<body style="font-family:'Segoe UI',Arial,sans-serif;background:#f1f5f9;margin:0;padding:24px;color:#1e293b;">
  <div style="max-width:780px;margin:0 auto;background:#ffffff;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden;">
    <div style="background:#0f2744;color:#ffffff;padding:24px 28px;border-bottom:4px solid #0d9488;">
      <div style="font-size:12px;color:#2dd4bf;font-weight:700;text-transform:uppercase;">Bluestock Weekly Analytics Digest</div>
      <h1 style="margin:6px 0 4px 0;font-size:22px;">Mutual Fund Performance, AUM &amp; Risk Summary</h1>
      <div style="font-size:12px;color:#cbd5e1;">Generated: {ts} | Offline Digest Preview (No SMTP dispatch performed)</div>
    </div>

    <div style="padding:20px 28px;">
      <table style="width:100%;border-collapse:separate;border-spacing:10px;">
        <tr>
          <td style="background:#f8fafc;border:1px solid #e2e8f0;border-top:3px solid #0d9488;padding:12px;width:33%;">
            <div style="font-size:19px;font-weight:700;color:#0f2744;">₹{latest_aum_total_cr/100000:.2f}L Cr</div>
            <div style="font-size:12px;color:#475569;">Total AMC AUM ({latest_aum_dt})</div>
          </td>
          <td style="background:#f8fafc;border:1px solid #e2e8f0;border-top:3px solid #0d9488;padding:12px;width:33%;">
            <div style="font-size:19px;font-weight:700;color:#0f2744;">₹{latest_sip_row['sip_inflow_crore']:,.0f} Cr</div>
            <div style="font-size:12px;color:#475569;">Latest Monthly SIP ({latest_sip_row['month']})</div>
          </td>
          <td style="background:#f8fafc;border:1px solid #e2e8f0;border-top:3px solid #0d9488;padding:12px;width:33%;">
            <div style="font-size:19px;font-weight:700;color:#0f2744;">{top_house['fund_house']}</div>
            <div style="font-size:12px;color:#475569;">Top AMC (₹{top_house['aum_lakh_crore']:.2f}L Cr)</div>
          </td>
        </tr>
      </table>

      <h2 style="color:#0f2744;border-bottom:2px solid #0d9488;padding-bottom:4px;font-size:16px;">Top 5 Mutual Fund Performers</h2>
      <table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:16px;">
        <thead>
          <tr style="background:#0f2744;color:#ffffff;text-align:left;">
            <th style="padding:7px;">Rank</th><th style="padding:7px;">Scheme Name</th><th style="padding:7px;">Risk</th>
            <th style="padding:7px;text-align:right;">3Y CAGR</th><th style="padding:7px;text-align:right;">Sharpe</th>
            <th style="padding:7px;text-align:right;">VaR 95%</th><th style="padding:7px;text-align:right;">Score</th>
          </tr>
        </thead>
        <tbody>{_rows_html(top5)}</tbody>
      </table>

      <h2 style="color:#0f2744;border-bottom:2px solid #dc2626;padding-bottom:4px;font-size:16px;">Bottom 5 Underperforming Schemes</h2>
      <table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:16px;">
        <thead>
          <tr style="background:#7f1d1d;color:#ffffff;text-align:left;">
            <th style="padding:7px;">Rank</th><th style="padding:7px;">Scheme Name</th><th style="padding:7px;">Risk</th>
            <th style="padding:7px;text-align:right;">3Y CAGR</th><th style="padding:7px;text-align:right;">Sharpe</th>
            <th style="padding:7px;text-align:right;">VaR 95%</th><th style="padding:7px;text-align:right;">Score</th>
          </tr>
        </thead>
        <tbody>{_rows_html(bottom5)}</tbody>
      </table>

      <h2 style="color:#0f2744;border-bottom:2px solid #0d9488;padding-bottom:4px;font-size:16px;">Key Risk &amp; Performance Visuals</h2>
      {f'<img src="{bmk_uri}" style="width:100%;border:1px solid #e2e8f0;margin-bottom:12px;" alt="Benchmark Comparison" />' if bmk_uri else ''}
      {f'<img src="{rs_uri}" style="width:100%;border:1px solid #e2e8f0;margin-bottom:12px;" alt="Rolling Sharpe" />' if rs_uri else ''}

      <div style="background:#f8fafc;border-left:4px solid #0d9488;padding:10px 14px;font-size:12px;">
        <strong>Weekly Findings:</strong> Leaderboard led by {html.escape(str(top5.iloc[0]['Fund Name']))}
        (Score {top5.iloc[0]['Composite Score']:.2f}, 3Y CAGR {top5.iloc[0]['3Y CAGR']*100:.2f}%);
        highest daily tail risk in {html.escape(str(var_df.iloc[0]['Scheme Name']))}
        (CVaR 95% = {var_df.iloc[0]['CVaR 95% (Positive Loss)']*100:.2f}% loss).
      </div>
    </div>
  </div>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path


def build_smtp_email_payload(
    html_report_path: Path,
    recipient: str,
    sender: str | None = None,
    subject: str = "Bluestock Mutual Fund Weekly Performance Digest",
) -> MIMEMultipart:
    """Construct a ready-to-send MIME email without sending or embedding credentials."""
    sender_addr = sender or os.environ.get("BLUESTOCK_SMTP_SENDER", "analytics@example.invalid")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender_addr
    msg["To"] = recipient
    html_body = html_report_path.read_text(encoding="utf-8")
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    return msg


def get_smtp_documentation() -> dict[str, Any]:
    """Document required environment variables for authorized external SMTP dispatch."""
    return {
        "required_env_vars": ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "BLUESTOCK_SMTP_SENDER"],
        "default_port": 587,
        "tls": True,
        "auto_send_enabled": False,
        "note": "Configure environment variables externally; do not store secrets in source control.",
    }


def main() -> int:
    """CLI entry point to generate the automated weekly HTML performance digest."""
    logger = get_logger("src.reporting.weekly_email_report")
    path = generate_weekly_html_report()
    logger.info("Generated Weekly HTML Report: %s (%d bytes)", path, path.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
