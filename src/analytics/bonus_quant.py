"""Quantitative Bonus Modules: 5-Year Monte Carlo Projection (B3) & Markowitz Frontier (B4)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.config.settings import (
    DEFAULT_RISK_FREE_RATE_ANNUAL,
    PROCESSED_DATA_DIR,
    PROCESSED_DATASET_FILES,
    REPORTS_OUTPUT_DIR,
    TRADING_DAYS_PER_YEAR,
)
from src.utils.logger import get_logger

MONTE_CARLO_PNG_PATH: Path = REPORTS_OUTPUT_DIR / "monte_carlo_5yr.png"
MONTE_CARLO_CSV_PATH: Path = REPORTS_OUTPUT_DIR / "monte_carlo_summary.csv"
MARKOWITZ_PNG_PATH: Path = REPORTS_OUTPUT_DIR / "markowitz_efficient_frontier.png"
MARKOWITZ_CSV_PATH: Path = REPORTS_OUTPUT_DIR / "markowitz_portfolios.csv"


def run_monte_carlo_simulation(
    nav_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    scheme_codes: list[int] | None = None,
    years: int = 5,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    n_paths: int = 1000,
    seed: int = 42,
    output_chart_path: Path | None = MONTE_CARLO_PNG_PATH,
    output_csv_path: Path | None = MONTE_CARLO_CSV_PATH,
) -> dict[str, Any]:
    """Project 5-year NAV growth paths via Geometric Brownian Motion (GBM) with fixed seed.

    Stochastic Assumptions (Not Guaranteed Future Returns):
    - Daily log returns follow stationary empirical drift (mu) and volatility (sigma).
    - Step formula: ``S_t = S_{t-1} * exp((mu - 0.5 * sigma^2) + sigma * Z)``, Z ~ N(0, 1).
    """
    codes = scheme_codes or [148567, 120505, 120507]
    n_steps = int(years * trading_days)
    rng = np.random.default_rng(seed)

    work = nav_df[["amfi_code", "date", "nav"]].copy()
    work["amfi_code"] = pd.to_numeric(work["amfi_code"], errors="coerce").astype("Int64")
    work["date_dt"] = pd.to_datetime(work["date"], errors="coerce")
    work["nav"] = pd.to_numeric(work["nav"], errors="coerce")
    work = work.dropna(subset=["amfi_code", "date_dt", "nav"]).sort_values(["amfi_code", "date_dt"])

    meta_map = fund_master_df.set_index("amfi_code")["scheme_name"].to_dict()
    summary_rows: list[dict[str, Any]] = []
    paths_by_code: dict[int, np.ndarray] = {}

    for code in codes:
        s_df = work.loc[(work["amfi_code"] == code) & (work["nav"] > 0)].reset_index(drop=True)
        if len(s_df) < 30:
            continue

        start_nav = float(s_df["nav"].iloc[-1])
        log_ret = np.log(s_df["nav"] / s_df["nav"].shift(1)).dropna().to_numpy(dtype=float)
        mu = float(np.mean(log_ret))
        sigma = float(np.std(log_ret, ddof=1))

        z = rng.standard_normal(size=(n_paths, n_steps))
        daily_log_sim = (mu - 0.5 * (sigma ** 2)) + sigma * z
        cum_growth = np.exp(np.cumsum(daily_log_sim, axis=1))
        sim_nav = np.column_stack([np.full(n_paths, start_nav), start_nav * cum_growth])
        paths_by_code[int(code)] = sim_nav

        terminal = sim_nav[:, -1]
        p10, p25, p50, p75, p90 = np.percentile(terminal, [10, 25, 50, 75, 90])
        summary_rows.append(
            {
                "Scheme Code": int(code),
                "Scheme Name": str(meta_map.get(code, f"Scheme {code}")),
                "Current NAV": start_nav,
                "Ann Log Drift (%)": mu * trading_days * 100.0,
                "Ann Log Volatility (%)": sigma * np.sqrt(trading_days) * 100.0,
                "Paths Simulated": int(n_paths),
                "Horizon Years": int(years),
                "P10 Terminal NAV": float(p10),
                "P25 Terminal NAV": float(p25),
                "Median (P50) Terminal NAV": float(p50),
                "P75 Terminal NAV": float(p75),
                "P90 Terminal NAV": float(p90),
                "Median 5Y Multiple (x)": float(p50 / start_nav),
                "Random Seed": int(seed),
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    if output_csv_path is not None:
        output_csv_path.parent.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(output_csv_path, index=False)

    if output_chart_path is not None and paths_by_code:
        output_chart_path.parent.mkdir(parents=True, exist_ok=True)
        primary_code = int(summary_df.iloc[0]["Scheme Code"])
        primary_name = str(summary_df.iloc[0]["Scheme Name"])
        sim = paths_by_code[primary_code]
        days_axis = np.arange(sim.shape[1]) / float(trading_days)

        p10_band = np.percentile(sim, 10, axis=0)
        p25_band = np.percentile(sim, 25, axis=0)
        p50_band = np.percentile(sim, 50, axis=0)
        p75_band = np.percentile(sim, 75, axis=0)
        p90_band = np.percentile(sim, 90, axis=0)

        fig, ax = plt.subplots(figsize=(11.5, 6), dpi=150)
        for p_idx in range(min(30, n_paths)):
            ax.plot(days_axis, sim[p_idx], color="#94a3b8", alpha=0.22, linewidth=0.7)
        ax.fill_between(days_axis, p10_band, p90_band, color="#99f6e4", alpha=0.45, label="P10–P90 Uncertainty Band")
        ax.fill_between(days_axis, p25_band, p75_band, color="#2dd4bf", alpha=0.45, label="P25–P75 Interquartile Band")
        ax.plot(days_axis, p50_band, color="#0f2744", linewidth=2.5, label=f"Median Projected NAV (P50 = ₹{p50_band[-1]:.2f})")

        ax.set_title(
            f"5-Year Monte Carlo NAV Projection (GBM, {n_paths:,} Paths, Seed={seed})\n"
            f"{primary_name} ({primary_code}) — Simulated Distribution (Not Guaranteed Returns)",
            fontsize=12,
            fontweight="bold",
        )
        ax.set_xlabel("Projection Horizon (Years, 252 Trading Days/Year)", fontsize=10.5)
        ax.set_ylabel("Projected NAV (₹)", fontsize=10.5)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(loc="upper left", fontsize=9)
        fig.tight_layout()
        fig.savefig(output_chart_path, dpi=150)
        plt.close(fig)

    return {"summary_df": summary_df, "paths_by_code": paths_by_code}


def compute_markowitz_efficient_frontier(
    returns_df: pd.DataFrame,
    fund_master_df: pd.DataFrame,
    scheme_codes: list[int] | None = None,
    annual_rf: float = DEFAULT_RISK_FREE_RATE_ANNUAL,
    trading_days: int = TRADING_DAYS_PER_YEAR,
    n_frontier_points: int = 35,
    output_chart_path: Path | None = MARKOWITZ_PNG_PATH,
    output_csv_path: Path | None = MARKOWITZ_CSV_PATH,
) -> dict[str, Any]:
    """Compute Long-Only Minimum Variance, Maximum Sharpe, and Efficient Frontier across 5 funds.

    Constraints: Long-only weights (``0 <= w_i <= 1``) summing to ``100%`` (``sum(w) = 1.0``).
    Annualisation: Expected returns multiplied by ``252``; daily covariance multiplied by ``252``.
    """
    codes = scheme_codes or [148567, 120505, 120843, 148569, 120507]
    sub = returns_df.loc[returns_df["amfi_code"].isin(codes), ["date", "amfi_code", "daily_return"]].copy()
    sub["amfi_code"] = pd.to_numeric(sub["amfi_code"], errors="coerce").astype("int64")
    pivot = sub.pivot_table(index="date", columns="amfi_code", values="daily_return", aggfunc="first").dropna()
    pivot = pivot[[c for c in codes if c in pivot.columns]]
    if pivot.shape[1] < 2 or len(pivot) < 30:
        raise ValueError("Insufficient aligned multi-fund return observations for Markowitz optimization.")

    n_assets = pivot.shape[1]
    used_codes = list(pivot.columns)
    name_map = fund_master_df.set_index("amfi_code")["scheme_name"].to_dict()
    labels = [f"{name_map.get(c, c)} ({c})" for c in used_codes]

    mu_ann = pivot.mean().to_numpy(dtype=float) * trading_days
    cov_ann = pivot.cov(ddof=1).to_numpy(dtype=float) * trading_days

    def port_stats(w: np.ndarray) -> tuple[float, float, float]:
        """Compute expected annualized return, volatility, and Sharpe ratio for weights ``w``."""
        ret = float(w @ mu_ann)
        vol = float(np.sqrt(max(float(w @ cov_ann @ w), 1e-16)))
        sharpe = (ret - annual_rf) / vol if vol > 0 else np.nan
        return ret, vol, sharpe

    bounds = tuple((0.0, 1.0) for _ in range(n_assets))
    w0 = np.full(n_assets, 1.0 / n_assets)
    sum_constraint = {"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}

    # 1. Minimum Variance Portfolio
    min_var_res = minimize(
        lambda w: float(w @ cov_ann @ w),
        w0,
        method="SLSQP",
        bounds=bounds,
        constraints=[sum_constraint],
    )
    w_min_var = np.clip(min_var_res.x, 0.0, 1.0)
    w_min_var /= w_min_var.sum()
    mv_ret, mv_vol, mv_sharpe = port_stats(w_min_var)

    # 2. Maximum Sharpe Portfolio
    max_sr_res = minimize(
        lambda w: -((float(w @ mu_ann) - annual_rf) / max(float(np.sqrt(float(w @ cov_ann @ w))), 1e-12)),
        w0,
        method="SLSQP",
        bounds=bounds,
        constraints=[sum_constraint],
    )
    w_max_sr = np.clip(max_sr_res.x, 0.0, 1.0)
    w_max_sr /= w_max_sr.sum()
    ms_ret, ms_vol, ms_sharpe = port_stats(w_max_sr)

    # 3. Efficient Frontier curve between min-var return and max single-asset expected return
    target_rets = np.linspace(mv_ret, float(np.max(mu_ann)), n_frontier_points)
    frontier_rows: list[dict[str, float]] = []
    for tr in target_rets:
        cons = [
            sum_constraint,
            {"type": "eq", "fun": lambda w, target=tr: float(w @ mu_ann - target)},
        ]
        res = minimize(
            lambda w: float(w @ cov_ann @ w),
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=cons,
        )
        if res.success:
            w_opt = np.clip(res.x, 0.0, 1.0)
            w_opt /= w_opt.sum()
            r, v, s = port_stats(w_opt)
            frontier_rows.append({"return": r, "volatility": v, "sharpe": s})
    frontier_df = pd.DataFrame(frontier_rows)

    portfolio_rows: list[dict[str, Any]] = []
    for p_name, w_vec, stats_tuple in (
        ("Minimum Variance Portfolio", w_min_var, (mv_ret, mv_vol, mv_sharpe)),
        ("Maximum Sharpe Portfolio", w_max_sr, (ms_ret, ms_vol, ms_sharpe)),
        ("Equal Weight Benchmark (1/N)", w0, port_stats(w0)),
    ):
        row: dict[str, Any] = {
            "Portfolio": p_name,
            "Expected Annual Return": stats_tuple[0],
            "Annualized Volatility": stats_tuple[1],
            "Sharpe Ratio (Rf=6.5%)": stats_tuple[2],
            "Weight Sum": float(np.sum(w_vec)),
        }
        for code, weight_val in zip(used_codes, w_vec):
            row[f"Weight_{code}"] = float(weight_val)
        portfolio_rows.append(row)

    portfolios_df = pd.DataFrame(portfolio_rows)
    if output_csv_path is not None:
        output_csv_path.parent.mkdir(parents=True, exist_ok=True)
        portfolios_df.to_csv(output_csv_path, index=False)

    if output_chart_path is not None and not frontier_df.empty:
        output_chart_path.parent.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(42)
        rand_w = rng.dirichlet(np.ones(n_assets), size=1500)
        rand_rets = rand_w @ mu_ann
        rand_vols = np.sqrt(np.einsum("ij,jk,ik->i", rand_w, cov_ann, rand_w))
        rand_sharpes = (rand_rets - annual_rf) / np.maximum(rand_vols, 1e-12)

        fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=150)
        sc = ax.scatter(
            rand_vols * 100.0,
            rand_rets * 100.0,
            c=rand_sharpes,
            cmap="viridis",
            alpha=0.45,
            s=14,
            label="Simulated Long-Only Portfolios (1,500)",
        )
        fig.colorbar(sc, ax=ax, label="Sharpe Ratio (Rf = 6.5%)")
        ax.plot(
            frontier_df["volatility"] * 100.0,
            frontier_df["return"] * 100.0,
            color="#0f2744",
            linewidth=2.6,
            label="Efficient Frontier (Long-Only, Sum = 100%)",
        )
        ax.scatter(
            [mv_vol * 100.0],
            [mv_ret * 100.0],
            marker="D",
            s=120,
            color="#16a34a",
            edgecolor="black",
            zorder=5,
            label=f"Min Variance (Vol={mv_vol*100:.2f}%, Ret={mv_ret*100:.2f}%)",
        )
        ax.scatter(
            [ms_vol * 100.0],
            [ms_ret * 100.0],
            marker="*",
            s=220,
            color="#dc2626",
            edgecolor="black",
            zorder=6,
            label=f"Max Sharpe={ms_sharpe:.2f} (Vol={ms_vol*100:.2f}%, Ret={ms_ret*100:.2f}%)",
        )
        for idx, lbl in enumerate(labels):
            ax.scatter(
                [np.sqrt(cov_ann[idx, idx]) * 100.0],
                [mu_ann[idx] * 100.0],
                marker="o",
                s=55,
                color="#0f172a",
            )
            ax.annotate(str(used_codes[idx]), (np.sqrt(cov_ann[idx, idx]) * 100.0 + 0.3, mu_ann[idx] * 100.0 + 0.3), fontsize=8)

        ax.set_title(
            "Markowitz Efficient Frontier Across 5 Selected Mutual Funds (2022–2026 Daily Returns x 252)",
            fontsize=12,
            fontweight="bold",
        )
        ax.set_xlabel("Annualized Volatility (%)", fontsize=10.5)
        ax.set_ylabel("Expected Annualized Return (%)", fontsize=10.5)
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(loc="upper left", fontsize=8.5, frameon=True)
        fig.tight_layout()
        fig.savefig(output_chart_path, dpi=150)
        plt.close(fig)

    return {
        "portfolios_df": portfolios_df,
        "frontier_df": frontier_df,
        "used_codes": used_codes,
        "min_var_weights": w_min_var,
        "max_sharpe_weights": w_max_sr,
    }


def run_all_quant_bonus(
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> dict[str, Any]:
    """Execute Bonus B3 (Monte Carlo) and Bonus B4 (Markowitz Frontier) modules."""
    from src.analytics.returns import compute_daily_returns

    fm = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["fund_master"])
    nav = pd.read_csv(processed_dir / PROCESSED_DATASET_FILES["nav_history"])
    ret_df, _ = compute_daily_returns(nav, fund_master_df=fm)

    mc_res = run_monte_carlo_simulation(nav, fm)
    mk_res = compute_markowitz_efficient_frontier(ret_df, fm)
    return {"monte_carlo": mc_res, "markowitz": mk_res}


if __name__ == "__main__":
    _log = get_logger("src.analytics.bonus_quant")
    out = run_all_quant_bonus()
    _log.info("Monte Carlo 5Y summary schemes: %d", len(out["monte_carlo"]["summary_df"]))
    _log.info("Markowitz portfolios computed:\n%s", out["markowitz"]["portfolios_df"].to_string(index=False))
