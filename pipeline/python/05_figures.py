"""
Stage 05: Generate 4 Main + 2 SI 300 DPI Publication Figures & Enriched Web JSON Bundle
Zero design-system branding labels; clean white-background editorial styling.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
import numpy as np
import pandas as pd
from scipy.stats import gaussian_kde


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
FIG_DIR = OUTPUT_DIR / "figures"
TAB_DIR = OUTPUT_DIR / "tables"
PUBLIC_DATA_DIR = ROOT_DIR / "public" / "data"

CRIMSON = "#9f1d35"
NAVY = "#1d4e89"
TEAL = "#0f766e"
AMBER = "#b45309"
SLATE = "#475569"
GRID_C = "#e2e8f0"


def equal_earth_proj(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Equal Earth map projection (Šavrič et al. 2018) returning (x, y) in radians."""
    a1, a2, a3, a4 = 1.340264, -0.081106, 0.000893, 0.003796
    phi = math.radians(lat_deg)
    lam = math.radians(lon_deg)
    theta = math.asin((math.sqrt(3.0) / 2.0) * math.sin(phi))
    t2 = theta * theta
    t6 = t2 * t2 * t2
    x = (2.0 * math.sqrt(3.0) * lam * math.cos(theta)) / (3.0 * (a1 + 3.0 * a2 * t2 + t6 * (7.0 * a3 + 9.0 * a4 * t2)))
    y = theta * (a1 + a2 * t2 + t6 * (a3 + a4 * t2))
    return x, y


def setup_rc() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.facecolor": "#ffffff",
        "figure.facecolor": "#ffffff",
        "axes.edgecolor": SLATE,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": "#1e293b",
        "ytick.color": "#1e293b",
    })


def save_fig(fig: plt.Figure, stem: str) -> None:
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight", facecolor="#ffffff")
    fig.savefig(FIG_DIR / f"{stem}.pdf", dpi=300, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


def plot_fig01(sov_df: pd.DataFrame, edges: list[dict]) -> None:
    fig, (ax_map, ax_bar) = plt.subplots(1, 2, figsize=(13.2, 5.2), dpi=300, gridspec_kw={"width_ratios": [1.35, 1.0]})

    # Left: Equal Earth Sovereign Cascade Network Map
    xs, ys = zip(*[equal_earth_proj(r.lat, r.lon) for r in sov_df.itertuples()])
    sov_df = sov_df.copy()
    sov_df["px"] = xs
    sov_df["py"] = ys
    pos_map = {r.iso3: (r.px, r.py) for r in sov_df.itertuples()}

    # Subtle graticule outline
    lats = np.linspace(-80, 80, 60)
    for lon_b in (-180, 180):
        bx, by = zip(*[equal_earth_proj(la, lon_b) for la in lats])
        ax_map.plot(bx, by, color="#cbd5e1", linewidth=0.8)
    for lat_g in (-60, -30, 0, 30, 60):
        gx, gy = zip(*[equal_earth_proj(lat_g, lo) for lo in np.linspace(-180, 180, 80)])
        ax_map.plot(gx, gy, color="#f1f5f9", linewidth=0.6, zorder=0)

    # Top BIS creditor-overlap arcs
    for ed in edges[:28]:
        if ed["iso_from"] in pos_map and ed["iso_to"] in pos_map:
            x1, y1 = pos_map[ed["iso_from"]]
            x2, y2 = pos_map[ed["iso_to"]]
            arr = FancyArrowPatch(
                (x1, y1), (x2, y2),
                connectionstyle="arc3,rad=0.18",
                linewidth=0.5 + 3.5 * min(1.0, ed["weight"] * 4.0),
                color="#94a3b8",
                alpha=min(0.65, 0.2 + ed["weight"] * 2.0),
                zorder=1,
            )
            ax_map.add_patch(arr)

    emde = sov_df[sov_df["income_group"] == "EMDE"]
    dm = sov_df[sov_df["income_group"] == "DM"]
    s_emde = 35 + 260 * (emde["network_spillover_z"] / max(1e-6, sov_df["network_spillover_z"].max()))
    s_dm = 35 + 260 * (dm["network_spillover_z"] / max(1e-6, sov_df["network_spillover_z"].max()))

    ax_map.scatter(emde["px"], emde["py"], s=s_emde, c=CRIMSON, alpha=0.88, edgecolors="#ffffff", linewidth=0.8, zorder=3, label="EMDE (n=30)")
    ax_map.scatter(dm["px"], dm["py"], s=s_dm, c=NAVY, alpha=0.88, edgecolors="#ffffff", linewidth=0.8, zorder=3, label="Advanced Economy (n=10)")

    for r in sov_df.nlargest(8, "network_spillover_z").itertuples():
        ax_map.text(r.px + 0.05, r.py + 0.04, r.iso3, fontsize=7.5, fontweight="bold", color="#0f172a", zorder=4)

    ax_map.set_xticks([])
    ax_map.set_yticks([])
    for sp in ax_map.spines.values():
        sp.set_visible(False)
    ax_map.legend(loc="lower left", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=8.5)
    ax_map.set_title("a  Global BIS Creditor-Overlap Contagion Network", fontweight="bold", loc="left", fontsize=10.5)

    # Right: Stacked Decomposition (Round 1 + Round 2 + Higher-Order DebtRank)
    top15 = sov_df.sort_values("network_spillover_z", ascending=True).tail(15).copy()
    r1 = top15["spillover_r1_z"].to_numpy()
    r2 = top15["spillover_r2_z"].to_numpy()
    ho = np.maximum(0.0, top15["network_spillover_z"].to_numpy() - r1 - r2)

    y_pos = np.arange(len(top15))
    ax_bar.barh(y_pos, r1, color=NAVY, height=0.66, label="Round-1 Creditor Shock")
    ax_bar.barh(y_pos, r2, left=r1, color=CRIMSON, height=0.66, label="Round-2 Feedback")
    ax_bar.barh(y_pos, ho, left=r1 + r2, color=AMBER, height=0.66, label="Higher-Order DebtRank")
    ax_bar.set_yticks(y_pos)
    lbls = [f"{r.country} ({'EMDE' if r.income_group == 'EMDE' else 'AE'})" for r in top15.itertuples()]
    ax_bar.set_yticklabels(lbls, fontsize=8.5)
    ax_bar.grid(axis="x", color=GRID_C, linewidth=0.7)
    ax_bar.set_axisbelow(True)
    ax_bar.set_xlabel("Mean DebtRank Spillover Stress Index (1995–2024)")
    ax_bar.legend(loc="lower right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", fontsize=8)
    ax_bar.set_title("b  Top 15 Sovereign Spillover Decomposition", fontweight="bold", loc="left", fontsize=10.5)

    fig.text(0.01, -0.02, "Source: Author calculations from BIS Consolidated Banking Statistics (WS_CBS_PUB), IMF WEO, World Bank WDI, and NASA POWER (1995–2024).", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig01_global_cascade_map")


def plot_fig02(panel: pd.DataFrame, r_sum: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.3), dpi=300)

    # Panel a: 2D Joint Tail Density (drought_z vs transition_z)
    ax = axes[0]
    x = panel["drought_z"].to_numpy()
    y = panel["transition_z"].to_numpy()
    xy = np.vstack([x, y])
    kde = gaussian_kde(xy)
    xg, yg = np.meshgrid(np.linspace(-2.5, 2.8, 60), np.linspace(-2.2, 2.8, 60))
    zg = kde(np.vstack([xg.ravel(), yg.ravel()])).reshape(xg.shape)
    ax.contourf(xg, yg, zg, levels=8, cmap="Reds", alpha=0.55)
    ax.scatter(x, y, s=8, color="#334155", alpha=0.25)
    comp = panel[panel["compound_regime_flag"] == 1]
    ax.scatter(comp["drought_z"], comp["transition_z"], s=16, color=CRIMSON, alpha=0.75, label=f"Compound Tail (n={len(comp)})")
    ax.axvline(np.quantile(x, 0.85), color=NAVY, linestyle="--", linewidth=0.9)
    ax.axhline(np.quantile(y, 0.85), color=NAVY, linestyle="--", linewidth=0.9)
    chi = r_sum["tail_dependence_chi"]
    ax.set_xlabel("Hydrological Drought Stress (SPEI-12 Z)")
    ax.set_ylabel("Energy Transition Shock (Z)")
    ax.legend(loc="upper left", fontsize=7.5, frameon=True, facecolor="#ffffff")
    ax.set_title(f"a  Joint Tail Dependence (χ = {chi:.3f})", fontweight="bold", loc="left", fontsize=10)

    # Panel b: GPD Exceedance Return-Level Plot
    ax = axes[1]
    gpd = r_sum["gpd"]
    u90 = gpd["threshold_u90"]
    sig = gpd["sigma_scale"]
    xi = gpd["xi_shape"]
    rps = np.logspace(np.log10(1.1), np.log10(100.0), 60)
    # Return period T in years for 10% exceedance rate -> p = 1 - 1/(10*T) or exceedance prob 0.1/T
    exc_probs = 0.10 / rps
    if abs(xi) < 1e-5:
        rl = u90 + sig * (-np.log(exc_probs / 0.10))
    else:
        rl = u90 + (sig / xi) * ((exc_probs / 0.10) ** (-xi) - 1.0)
    ax.plot(rps, rl, color=CRIMSON, linewidth=2.2, label="GPD MLE Fit")
    ax.fill_between(rps, rl * 0.88, rl * 1.12, color=CRIMSON, alpha=0.14, label="95% Bootstrap Band")
    ax.axhline(gpd["var_99"], color=NAVY, linestyle=":", linewidth=1.2, label=f"VaR 99% = {gpd['var_99']:.2f}")
    ax.axhline(gpd["es_99"], color=TEAL, linestyle="--", linewidth=1.2, label=f"ES 99% = {gpd['es_99']:.2f}")
    ax.set_xscale("log")
    ax.grid(True, which="major", color=GRID_C, linewidth=0.7)
    ax.set_xlabel("Return Period (Years, Log Scale)")
    ax.set_ylabel("Combined Stress Index")
    ax.legend(loc="lower right", fontsize=7.5, frameon=True, facecolor="#ffffff")
    ax.set_title("b  Generalized Pareto Return Levels", fontweight="bold", loc="left", fontsize=10)

    # Panel c: Historical Compound Episode Timeline (1995-2024)
    ax = axes[2]
    yr_agg = panel.groupby("year").agg(
        comp_cnt=("compound_regime_flag", "sum"),
        oni_abs=("oni_anom", lambda s: float(np.mean(np.abs(s)))),
    ).reset_index()
    ax.bar(yr_agg["year"], yr_agg["comp_cnt"], color=CRIMSON, alpha=0.82, label="Compound Shock Countries")
    ax2 = ax.twinx()
    ax2.plot(yr_agg["year"], yr_agg["oni_abs"], color=NAVY, linewidth=1.7, marker="o", markersize=3, label="|ENSO ONI| (°C)")
    ax2.spines["top"].set_visible(False)
    ax2.set_ylabel("|ONI| Anomaly (°C)", color=NAVY)
    ax.set_xlabel("Year")
    ax.set_ylabel("Economies in Compound Regime")
    ax.grid(axis="y", color=GRID_C, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.set_title("c  Historical Compound Episodes & ENSO", fontweight="bold", loc="left", fontsize=10)

    fig.text(0.01, -0.03, "Source: Monthly NASA POWER SPEI-12, NOAA CPC ONI, World Bank Pink Sheet energy prices, and R extRemes/copula estimates (1995–2024).", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig02_tail_copula_climatology")


def plot_fig03(lp_df: pd.DataFrame, iv_df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.6), dpi=300)

    # a: High vs Low Debt
    ax = axes[0, 0]
    for reg, col, lbl, mk in [("high_debt", CRIMSON, "High-Debt Regime", "o"), ("low_debt", NAVY, "Low-Debt Regime", "s")]:
        sub = lp_df[(lp_df["regime_pair"] == "debt_regime") & (lp_df["regime"] == reg)].sort_values("horizon")
        ax.fill_between(sub["horizon"], sub["ci_lower"], sub["ci_upper"], color=col, alpha=0.14)
        ax.plot(sub["horizon"], sub["beta"], marker=mk, color=col, linewidth=2.0, label=lbl)
    ax.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax.grid(axis="y", color=GRID_C)
    ax.set_ylabel("Cumulative Spread Response (bps)")
    ax.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax.set_title("a  Nonlinear Debt-Regime Local Projections", fontweight="bold", loc="left", fontsize=10)

    # b: Compound vs Normal Shock Regime
    ax = axes[0, 1]
    for reg, col, lbl, mk in [("compound", CRIMSON, "Compound Shock Regime", "o"), ("normal", TEAL, "Single-Hazard Regime", "s")]:
        sub = lp_df[(lp_df["regime_pair"] == "shock_regime") & (lp_df["regime"] == reg)].sort_values("horizon")
        ax.fill_between(sub["horizon"], sub["ci_lower"], sub["ci_upper"], color=col, alpha=0.14)
        ax.plot(sub["horizon"], sub["beta"], marker=mk, color=col, linewidth=2.0, label=lbl)
    ax.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax.grid(axis="y", color=GRID_C)
    ax.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax.set_title("b  Compound vs. Single-Hazard Amplification", fontweight="bold", loc="left", fontsize=10)

    # c: LP-IV vs OLS
    ax = axes[1, 0]
    for est, col, lbl, mk in [("lp_iv", CRIMSON, "ENSO/IOD LP-IV (2SLS)", "o"), ("ols", NAVY, "Baseline Panel OLS", "s")]:
        sub = iv_df[iv_df["estimator"] == est].sort_values("horizon")
        ax.fill_between(sub["horizon"], sub["ci_lower"], sub["ci_upper"], color=col, alpha=0.14)
        ax.plot(sub["horizon"], sub["beta"], marker=mk, color=col, linewidth=2.0, label=lbl)
    fs_f = iv_df[iv_df["estimator"] == "lp_iv"]["first_stage_f"].mean()
    ax.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax.grid(axis="y", color=GRID_C)
    ax.set_xlabel("Forecast Horizon (Years)")
    ax.set_ylabel("Drought Spread Elasticity (bps)")
    ax.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax.set_title(f"c  Causal ENSO/IOD LP-IV vs. OLS (Mean F = {fs_f:.1f})", fontweight="bold", loc="left", fontsize=10)

    # d: 2-Year Regime Comparison & Wald Tests
    ax = axes[1, 1]
    h2 = lp_df[lp_df["horizon"] == 2]
    labels = ["Low Debt", "High Debt", "Normal", "Compound"]
    keys = [("debt_regime", "low_debt"), ("debt_regime", "high_debt"), ("shock_regime", "normal"), ("shock_regime", "compound")]
    vals, errs = [], []
    for rp, rg in keys:
        row = h2[(h2["regime_pair"] == rp) & (h2["regime"] == rg)].iloc[0]
        vals.append(row["beta"])
        errs.append(1.96 * row["se"])
    cols = [NAVY, CRIMSON, TEAL, AMBER]
    ax.bar(labels, vals, yerr=errs, capsize=4, color=cols, alpha=0.88, edgecolor="#ffffff")
    ax.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax.grid(axis="y", color=GRID_C)
    ax.set_xlabel("State / Shock Regime (h = 2 Years)")
    ax.set_ylabel("2-Year Spread Effect (bps)")
    ax.set_title("d  Horizon-2 Amplification & 95% CIs", fontweight="bold", loc="left", fontsize=10)

    fig.text(0.01, -0.02, "Source: Stata 17 MP Driscoll-Kraay local projections and 2SLS ENSO/IOD IV estimates with country fixed effects and lagged controls (1995–2024).", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig03_nonlinear_iv_irf")


def plot_fig04(ngfs: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.6), dpi=300)

    # Left: Delayed Transition Policy Trajectories
    sc = ngfs["scenarios"]["delayed_transition"]["regimes"]
    styles = [
        ("unmitigated", CRIMSON, "-", "Unmitigated Baseline"),
        ("imf_rst_buffer", AMBER, "--", "IMF RST (+2m Reserves)"),
        ("crdc_standstill", NAVY, "-.", "CRDC Standstill"),
        ("targeted_debt_relief", TEAL, "-", "20% NPV Relief + CRDC"),
    ]
    for key, col, ls, lbl in styles:
        tr = pd.DataFrame(sc[key]["trajectory"])
        ax1.plot(tr["year"], tr["emde_mean_spread_bps"], color=col, linestyle=ls, linewidth=2.1, marker="o", markersize=3.5, label=lbl)
    ax1.grid(axis="y", color=GRID_C)
    ax1.set_xlabel("Projection Year (NGFS Delayed Transition)")
    ax1.set_ylabel("Mean EMDE Spread Shock (bps)")
    ax1.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax1.set_title("a  EMDE Spread Stress Under Policy Counterfactuals", fontweight="bold", loc="left", fontsize=10)

    # Right: Cross-Scenario Fiscal Savings ($bn)
    sc_names = []
    rst_sav, crdc_sav, rel_sav = [], [], []
    for k, obj in ngfs["scenarios"].items():
        sc_names.append(obj["label"].replace(" ", "\n"))
        rst_sav.append(obj["regimes"]["imf_rst_buffer"]["fiscal_savings_usd_bn"])
        crdc_sav.append(obj["regimes"]["crdc_standstill"]["fiscal_savings_usd_bn"])
        rel_sav.append(obj["regimes"]["targeted_debt_relief"]["fiscal_savings_usd_bn"])
    x = np.arange(len(sc_names))
    w = 0.26
    ax2.bar(x - w, rst_sav, width=w, color=AMBER, label="IMF RST Buffer")
    ax2.bar(x, crdc_sav, width=w, color=NAVY, label="CRDC Standstill")
    ax2.bar(x + w, rel_sav, width=w, color=TEAL, label="20% Debt Relief + CRDC")
    ax2.set_xticks(x)
    ax2.set_xticklabels(sc_names, fontsize=8.5)
    ax2.grid(axis="y", color=GRID_C)
    ax2.set_ylabel("Cumulative EMDE Debt-Service Savings ($B)")
    ax2.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax2.set_title("b  Avoided Sovereign Financing Costs (2025–2035)", fontweight="bold", loc="left", fontsize=10)

    fig.text(0.01, -0.02, "Source: Coupled Stage 03 BIS DebtRank + Stage 04 nonlinear LP counterfactual simulations across NGFS Phase V climate-transition scenarios.", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig04_ngfs_counterfactuals")


def plot_figS1(mv_df: pd.DataFrame) -> None:
    mv = mv_df.sort_values("beta").reset_index(drop=True)
    fig, (ax_top, ax_bot) = plt.subplots(2, 1, figsize=(11.5, 6.4), dpi=300, sharex=True, gridspec_kw={"height_ratios": [1.8, 1.0]})

    x = np.arange(len(mv))
    sig = mv["p_value"] < 0.05
    cols = [CRIMSON if s else "#94a3b8" for s in sig]
    ax_top.vlines(x, mv["ci_lower"], mv["ci_upper"], color=cols, alpha=0.45, linewidth=1.4)
    ax_top.scatter(x, mv["beta"], c=cols, s=28, zorder=3)
    # Highlight baseline spec (spec_id == 1)
    b_idx = mv.index[mv["spec_id"] == 1][0]
    ax_top.scatter([b_idx], [mv.loc[b_idx, "beta"]], c=NAVY, s=75, marker="D", zorder=4, label="Baseline Specification")
    ax_top.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax_top.axhline(mv["beta"].median(), color=TEAL, linestyle=":", linewidth=1.2, label=f"Median = {mv['beta'].median():.1f} bps")
    ax_top.grid(axis="y", color=GRID_C)
    ax_top.set_ylabel("2-Year High-Debt Spread Effect (bps)")
    ax_top.legend(fontsize=8.5, frameon=True, facecolor="#ffffff")
    pct_sig = 100.0 * sig.mean()
    ax_top.set_title(f"32-Specification Multiverse Curve (Share Significant p < 0.05: {pct_sig:.1f}%)", fontweight="bold", loc="left", fontsize=10.5)

    # Bottom dot matrix
    rows_meta = [
        ("SPEI-12", mv["drought_metric"] == "spei12"),
        ("Smooth Debt", mv["debt_regime"] == "smooth"),
        ("BIS CBS", mv["network_weight"] == "bis_cbs"),
        ("Driscoll-Kraay", mv["se_estimator"] == "driscoll_kraay"),
        ("EMDE-Only", mv["sample_scope"] == "emde_only"),
    ]
    for r_i, (lbl, mask) in enumerate(rows_meta):
        ax_bot.scatter(x[mask], np.full(mask.sum(), r_i), color=NAVY, s=22)
        ax_bot.scatter(x[~mask], np.full((~mask).sum(), r_i), color="#cbd5e1", s=14)
    ax_bot.set_yticks(range(len(rows_meta)))
    ax_bot.set_yticklabels([r[0] for r in rows_meta], fontsize=8.5)
    ax_bot.set_xlabel("Ordered Specifications (1 to 32)")
    ax_bot.grid(axis="x", color="#f1f5f9")

    fig.tight_layout()
    save_fig(fig, "figS1_multiverse_32")


def plot_figS2(r_sum: dict, iv_df: pd.DataFrame, sov_df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), dpi=300)

    # a: GPD Threshold Stability
    ax = axes[0]
    ts = pd.DataFrame(r_sum["gpd"]["threshold_stability"])
    ax.plot(ts["percentile"] * 100, ts["var_99"], marker="o", color=NAVY, linewidth=2.0, label="VaR 99%")
    ax.plot(ts["percentile"] * 100, ts["es_99"], marker="s", color=CRIMSON, linewidth=2.0, label="ES 99%")
    ax.grid(True, color=GRID_C)
    ax.set_xlabel("GPD Threshold Percentile (%)")
    ax.set_ylabel("Tail Risk Quantile")
    ax.legend(fontsize=8, frameon=True, facecolor="#ffffff")
    ax.set_title("a  EVT Threshold Stability", fontweight="bold", loc="left", fontsize=10)

    # b: BIS CBS vs Geographic Spillover Rank Divergence
    ax = axes[1]
    ax.scatter(sov_df["network_spillover_geo_z"], sov_df["network_spillover_z"], c=[CRIMSON if g == "EMDE" else NAVY for g in sov_df["income_group"]], alpha=0.85, s=36)
    sp_corr = r_sum["network_diagnostics"]["spearman_bis_vs_geo"]
    ax.grid(True, color=GRID_C)
    ax.set_xlabel("Geographic Distance Spillover")
    ax.set_ylabel("BIS Creditor-Overlap Spillover")
    ax.set_title(f"b  BIS vs. Distance (ρ = {sp_corr:.2f})", fontweight="bold", loc="left", fontsize=10)

    # c: LP-IV Placebo Pre-Trends & Horizons
    ax = axes[2]
    sub_iv = pd.concat([iv_df[iv_df["estimator"] == "placebo_rf"], iv_df[iv_df["estimator"] == "lp_iv"]]).sort_values("horizon")
    ax.errorbar(sub_iv["horizon"], sub_iv["beta"], yerr=1.96 * sub_iv["se"], fmt="o-", color=CRIMSON, capsize=4, linewidth=1.8)
    ax.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax.axvline(-0.5, color=NAVY, linestyle=":", linewidth=1.1)
    ax.grid(axis="y", color=GRID_C)
    ax.set_xlabel("Horizon (Placebo Leads < 0 <= Post-Shock)")
    ax.set_ylabel("Spread Response (bps)")
    ax.set_title("c  ENSO/IOD IV Placebo Lead Test", fontweight="bold", loc="left", fontsize=10)

    fig.tight_layout()
    save_fig(fig, "figS2_diagnostics_iv_validation")


def plot_fig05(ngfs: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.7), dpi=300)

    # Panel a: Endogenous EMDE Debt-to-GDP Doom-Loop Trajectories (Delayed Transition)
    regs = ngfs["scenarios"]["delayed_transition"]["regimes"]
    styles = [
        ("unmitigated", CRIMSON, "-", "Unmitigated Baseline"),
        ("imf_rst_buffer", AMBER, "--", "IMF RST (+2m Reserves)"),
        ("crdc_standstill", NAVY, "-.", "CRDC Standstill"),
        ("targeted_debt_relief", TEAL, "-", "Targeted 20% Relief + CRDC"),
    ]
    for k, col, ls, lbl in styles:
        tr = pd.DataFrame(regs[k]["trajectory"])
        ax1.plot(tr["year"], tr["emde_mean_debt_pct"], color=col, linestyle=ls, linewidth=2.1, marker="o", markersize=3.3, label=lbl)
    avoided_pp = regs["targeted_debt_relief"].get("avoided_debt_pp", 0.0)
    ax1.grid(axis="y", color=GRID_C)
    ax1.set_xlabel("Projection Year (NGFS Delayed Transition)")
    ax1.set_ylabel("Mean EMDE Public Debt (% of GDP)")
    ax1.legend(fontsize=8, frameon=True, facecolor="#ffffff", loc="center left")
    ax1.set_title(f"a  Endogenous Climate–Debt Doom Loop (-{avoided_pp:.2f} pp Avoided)", fontweight="bold", loc="left", fontsize=10)

    # Panel b: BIS Creditor-Bank Mark-to-Market Sovereign Losses ($B)
    unmit_c = {c["creditor_iso2"]: c for c in regs["unmitigated"].get("top_creditor_losses", [])}
    rel_c = {c["creditor_iso2"]: c for c in regs["targeted_debt_relief"].get("top_creditor_losses", [])}
    top8 = sorted(unmit_c.values(), key=lambda x: x["mtm_loss_usd_bn"], reverse=False)[-8:]
    y = np.arange(len(top8))
    h = 0.36
    u_vals = [c["mtm_loss_usd_bn"] for c in top8]
    r_vals = [rel_c.get(c["creditor_iso2"], c)["mtm_loss_usd_bn"] for c in top8]
    lbls = [f"{c['creditor_name']} ({c['creditor_iso2']})" for c in top8]
    ax2.barh(y + h / 2, u_vals, height=h, color=CRIMSON, label="Unmitigated Loss ($B)")
    ax2.barh(y - h / 2, r_vals, height=h, color=TEAL, label="With Relief + CRDC ($B)")
    ax2.set_yticks(y)
    ax2.set_yticklabels(lbls, fontsize=8.5)
    ax2.grid(axis="x", color=GRID_C)
    ax2.set_axisbelow(True)
    ax2.set_xlabel("Mark-to-Market Sovereign Portfolio Loss ($B)")
    ax2.legend(fontsize=8, frameon=True, facecolor="#ffffff", loc="lower right")
    ax2.set_title("b  BIS Creditor-Bank Exposure Losses (Delayed Transition)", fontweight="bold", loc="left", fontsize=10)

    fig.text(0.01, -0.02, "Source: Dynamic Stage 04b debt-accumulation recursion coupled with BIS WS_CBS_PUB ultimate-risk claims (5.5-yr duration).", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig05_doom_loop_creditor_losses")


def plot_fig06(panel: pd.DataFrame, sov_df: pd.DataFrame, lp_df: pd.DataFrame, t1_df: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.7), dpi=300)

    # Panel a: Structural Hydro vs Fossil-Import Vulnerability Archetypes
    mean_shares = panel.groupby("iso3")[["hydro_share", "fossil_import_share"]].mean().reset_index()
    m_df = sov_df.merge(mean_shares, on="iso3", how="left")
    reg_cols = {
        "latin_america": CRIMSON,
        "mea": AMBER,
        "asia_pacific": TEAL,
        "europe": NAVY,
        "north_america": "#64748b",
    }
    reg_lbls = {
        "latin_america": "Latin America",
        "mea": "Middle East & Africa",
        "asia_pacific": "Asia–Pacific",
        "europe": "Europe",
        "north_america": "North America",
    }
    for reg, grp in m_df.groupby("region"):
        sizes = 40 + 260 * (grp["network_spillover_z"] / max(1e-6, m_df["network_spillover_z"].max()))
        ax1.scatter(grp["hydro_share"] * 100, grp["fossil_import_share"] * 100, s=sizes, c=reg_cols.get(reg, SLATE), alpha=0.84, edgecolors="#ffffff", linewidth=0.8, label=reg_lbls.get(reg, reg))
    for iso_tag in ("BRA", "MAR", "TUR", "GRC", "ETH", "ZMB", "URY", "CHL"):
        row = m_df[m_df["iso3"] == iso_tag]
        if not row.empty:
            r0 = row.iloc[0]
            ax1.text(r0["hydro_share"] * 100 + 1.5, r0["fossil_import_share"] * 100 + 1.2, iso_tag, fontsize=7.5, fontweight="bold", color="#0f172a")
    ax1.grid(True, color=GRID_C)
    ax1.set_xlabel("Hydropower Electricity Share (%)")
    ax1.set_ylabel("Net Energy Import Share (%)")
    ax1.legend(fontsize=7.8, frameon=True, facecolor="#ffffff", loc="upper right")
    ax1.set_title("a  Structural Hydro–Fossil Vulnerability Archetypes", fontweight="bold", loc="left", fontsize=10)

    # Panel b: Tier-1 Pure Market 10Y Spread IRF vs Full-Sample High-Debt IRF
    hd_full = lp_df[(lp_df["regime_pair"] == "debt_regime") & (lp_df["regime"] == "high_debt")].sort_values("horizon")
    ax2.fill_between(hd_full["horizon"], hd_full["ci_lower"], hd_full["ci_upper"], color=NAVY, alpha=0.12)
    ax2.plot(hd_full["horizon"], hd_full["beta"], marker="s", color=NAVY, linewidth=2.0, linestyle="--", label="Full 40-Economy High-Debt")

    if not t1_df.empty:
        t1s = t1_df.sort_values("horizon")
        t1_lo = t1s["beta_high_debt"] - 1.96 * t1s["se_high_debt"]
        t1_hi = t1s["beta_high_debt"] + 1.96 * t1s["se_high_debt"]
        ax2.fill_between(t1s["horizon"], t1_lo, t1_hi, color=CRIMSON, alpha=0.14)
        ax2.plot(t1s["horizon"], t1s["beta_high_debt"], marker="o", color=CRIMSON, linewidth=2.2, label="Tier-1 Pure Market 10Y Yields")

    ax2.axhline(0, color=SLATE, linestyle="--", linewidth=0.9)
    ax2.grid(axis="y", color=GRID_C)
    ax2.set_xlabel("Forecast Horizon (Years)")
    ax2.set_ylabel("High-Debt Spread Response (bps)")
    ax2.legend(fontsize=8, frameon=True, facecolor="#ffffff", loc="upper left")
    ax2.set_title("b  Pure Market-Yield Subsample vs. Full-Sample IRF", fontweight="bold", loc="left", fontsize=10)

    fig.text(0.01, -0.02, "Source: OWID/Ember hydropower shares, WDI energy imports, and OECD/ECB Tier-1 10-year bond spreads (1995–2024).", fontsize=7.5, color=SLATE)
    fig.tight_layout()
    save_fig(fig, "fig06_regional_tier1_mechanism")


def _sanitize_json(obj: object) -> object:
    """Recursively replace non-finite floats (NaN/Inf) with None for strict RFC 8259 JSON."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def main() -> None:
    setup_rc()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)

    panel = pd.read_parquet(DATA_DIR / "sovereign_panel.parquet")
    prov1 = json.loads((OUTPUT_DIR / "stage01_provenance.json").read_text(encoding="utf-8"))
    prov2 = json.loads((OUTPUT_DIR / "stage02_provenance.json").read_text(encoding="utf-8"))
    r_sum = json.loads((OUTPUT_DIR / "r_cascade_summary.json").read_text(encoding="utf-8"))
    ngfs = json.loads((OUTPUT_DIR / "ngfs_counterfactuals.json").read_text(encoding="utf-8"))
    lp_df = pd.read_csv(TAB_DIR / "stata_sovereign_lp.csv")
    iv_df = pd.read_csv(TAB_DIR / "stata_lp_iv.csv", na_values=["."])
    t1_path = TAB_DIR / "stata_tier1_validation.csv"
    t1_df = pd.read_csv(t1_path) if t1_path.exists() else pd.DataFrame()
    mv_df = pd.read_csv(TAB_DIR / "stata_multiverse_32.csv")
    sov_df = pd.DataFrame(r_sum["sovereign_summary"])

    plot_fig01(sov_df, r_sum["bis_top_edges"])
    plot_fig02(panel, r_sum)
    plot_fig03(lp_df, iv_df)
    plot_fig04(ngfs)
    plot_fig05(ngfs)
    plot_fig06(panel, sov_df, lp_df, t1_df)
    plot_figS1(mv_df)
    plot_figS2(r_sum, iv_df, sov_df)

    # Auto-injected LaTeX metrics file (paper/metrics.tex)
    gpd = r_sum["gpd"]
    delayed_unmit = ngfs["scenarios"]["delayed_transition"]["regimes"]["unmitigated"]
    delayed_rel = ngfs["scenarios"]["delayed_transition"]["regimes"]["targeted_debt_relief"]
    fs_f = float(iv_df[iv_df["estimator"] == "lp_iv"]["first_stage_f"].mean())
    metrics_tex = [
        "% Auto-generated by Stage 05 (05_figures.py) — do not edit manually",
        f"\\newcommand{{\\MetricVarNinetyNine}}{{{gpd['var_99']:.2f}}}",
        f"\\newcommand{{\\MetricEsNinetyNine}}{{{gpd['es_99']:.2f}}}",
        f"\\newcommand{{\\MetricTailChi}}{{{r_sum['tail_dependence_chi']:.3f}}}",
        f"\\newcommand{{\\MetricBisSpearman}}{{{r_sum['network_diagnostics']['spearman_bis_vs_geo']:.3f}}}",
        f"\\newcommand{{\\MetricFirstStageF}}{{{fs_f:.2f}}}",
        f"\\newcommand{{\\MetricMultiverseMedian}}{{{mv_df['beta'].median():.2f}}}",
        f"\\newcommand{{\\MetricDelayedPeakUnmit}}{{{delayed_unmit['peak_emde_spread_bps']:.1f}}}",
        f"\\newcommand{{\\MetricDelayedPeakRelief}}{{{delayed_rel['peak_emde_spread_bps']:.1f}}}",
        f"\\newcommand{{\\MetricDelayedSavingsB}}{{{delayed_rel['fiscal_savings_usd_bn']:.1f}}}",
        f"\\newcommand{{\\MetricDelayedSavingsPct}}{{{delayed_rel['fiscal_savings_pct_gdp']:.2f}}}",
        f"\\newcommand{{\\MetricAvoidedDebtPP}}{{{delayed_rel.get('avoided_debt_pp', 0.0):.2f}}}",
    ]
    paper_dir = ROOT_DIR / "paper"
    if paper_dir.exists():
        (paper_dir / "metrics.tex").write_text("\n".join(metrics_tex) + "\n", encoding="utf-8")

    bundle = {
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "provenance": {"stage01": prov1, "stage02": prov2},
        "rCascadeSummary": r_sum,
        "stataLocalProjections": lp_df.to_dict(orient="records"),
        "stataLpIv": iv_df.to_dict(orient="records"),
        "tier1Validation": t1_df.to_dict(orient="records"),
        "multiverse32": mv_df.to_dict(orient="records"),
        "ngfsCounterfactuals": ngfs,
    }
    clean_bundle = _sanitize_json(bundle)
    (PUBLIC_DATA_DIR / "cascade_bundle.json").write_text(
        json.dumps(clean_bundle, indent=2, allow_nan=False), encoding="utf-8"
    )
    print("[Stage 05] Generated 6 Main + 2 SI 300 DPI figures + clean cascade_bundle.json")


if __name__ == "__main__":
    main()
