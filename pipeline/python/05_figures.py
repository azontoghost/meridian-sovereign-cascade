"""
Model 2 Stage 05: Generate 300 DPI White-Background Publication Figures & Web JSON Bundle
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
FIG_DIR = OUTPUT_DIR / "figures"
TAB_DIR = OUTPUT_DIR / "tables"
PUBLIC_DATA_DIR = ROOT_DIR / "public" / "data"


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DATA_DIR.mkdir(parents=True, exist_ok=True)

    r_sum = json.loads((OUTPUT_DIR / "r_cascade_summary.json").read_text(encoding="utf-8"))
    lp_df = pd.read_csv(TAB_DIR / "stata_sovereign_lp.csv")
    sov_df = pd.DataFrame(r_sum["sovereign_summary"])

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.facecolor": "#ffffff",
        "figure.facecolor": "#ffffff",
        "axes.edgecolor": "#475569",
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    # Fig 1: Balance-Sheet Contagion Exposure by Top 15 Vulnerable Sovereigns
    top15 = sov_df.sort_values("network_spillover_z", ascending=True).tail(15)
    fig, ax = plt.subplots(figsize=(8.6, 5.2), dpi=300)
    colors = ["#9f1d35" if g == "EMDE" else "#1d4e89" for g in top15["income_group"]]
    ax.barh(top15["country"], top15["network_spillover_z"], color=colors, edgecolor="#ffffff", height=0.68)
    ax.grid(axis="x", color="#e2e8f0", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.set_xlabel("Two-Round Sovereign Balance-Sheet Contagion Stress Index")
    ax.set_title("Compound Climate-Fiscal Cascade Exposure (Top 15 Economies)", fontweight="bold", loc="left")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig01_sovereign_network.png", dpi=300)
    fig.savefig(FIG_DIR / "fig01_sovereign_network.pdf", dpi=300)
    plt.close(fig)

    # Fig 2: State-Dependent Nonlinear Local Projections (Normal vs Compound)
    fig, ax = plt.subplots(figsize=(8.4, 4.8), dpi=300)
    norm_df = lp_df[lp_df["regime"] == "normal"].sort_values("horizon")
    comp_df = lp_df[lp_df["regime"] == "compound"].sort_values("horizon")
    ax.axhline(0.0, color="#64748b", linewidth=0.9, linestyle="--")
    ax.fill_between(comp_df["horizon"], comp_df["ci_lower"], comp_df["ci_upper"], color="#9f1d35", alpha=0.14)
    ax.plot(comp_df["horizon"], comp_df["beta"], marker="o", color="#9f1d35", linewidth=2.2, label="Compound Shock Regime")
    ax.plot(norm_df["horizon"], norm_df["beta"], marker="s", color="#1d4e89", linewidth=1.8, linestyle="-.", label="Normal Single-Hazard Regime")
    ax.grid(axis="y", color="#e2e8f0", linewidth=0.7)
    ax.set_xlabel("Forecast Horizon (Years Post-Shock)")
    ax.set_ylabel("Cumulative Sovereign Spread Response (bps)")
    ax.set_title("State-Dependent Sovereign Spread Amplification", fontweight="bold", loc="left")
    ax.legend(frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig02_compound_irf.png", dpi=300)
    fig.savefig(FIG_DIR / "fig02_compound_irf.pdf", dpi=300)
    plt.close(fig)

    bundle = {
        "generatedAt": pd.Timestamp.utcnow().isoformat() + "Z",
        "rCascadeSummary": r_sum,
        "stataLocalProjections": lp_df.to_dict(orient="records"),
    }
    (PUBLIC_DATA_DIR / "cascade_bundle.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    print("[Model 2 Stage 05] Generated 300 DPI figures + cascade_bundle.json")


if __name__ == "__main__":
    main()
