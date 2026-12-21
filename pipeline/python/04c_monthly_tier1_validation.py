"""
Stage 04c: High-Frequency Monthly Tier-1 Market-Yield Validation (Python)
Fetches monthly OECD 10-year government bond yields (IRLT) over 1995-2024,
computes monthly sovereign spreads over U.S. 10-year Treasuries, pairs with
monthly NASA POWER SPEI-12 drought anomalies, and estimates monthly state-dependent
local projections at horizons h in {0, 3, 6, 12, 18, 24} months.

Outputs:
  - output/monthly_tier1_validation.json
  - output/tables/tab_monthly_validation.tex
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
import statsmodels.api as sm


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLIM_CACHE = RAW_DIR / "nasa_monthly_v2"
OUTPUT_DIR = ROOT_DIR / "output"
TAB_DIR = OUTPUT_DIR / "tables"

OECD_MONTHLY_URL = "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/.M.IRLT.PA.....?startPeriod=1995"


def hargreaves_pet_mm(lat_deg: float, month: int, tmean: float, tmax: float, tmin: float) -> float:
    days_m = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    dm = days_m[month - 1]
    j_day = sum(days_m[:month - 1]) + dm / 2.0
    lat_rad = math.radians(lat_deg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * j_day / 365.0)
    delta = 0.409 * math.sin(2.0 * math.pi * j_day / 365.0 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta))))
    ra = (24.0 * 60.0 / math.pi) * 0.0820 * dr * (
        ws * math.sin(lat_rad) * math.sin(delta) + math.cos(lat_rad) * math.cos(delta) * math.sin(ws)
    )
    pet_day = 0.0023 * (ra * 0.408) * (tmean + 17.8) * math.sqrt(max(0.5, tmax - tmin))
    return max(0.0, pet_day * dm)


def fetch_oecd_monthly(isos: set[str]) -> pd.DataFrame:
    cache_csv = RAW_DIR / "oecd_monthly_10y.csv"
    if not cache_csv.exists():
        r = requests.get(
            OECD_MONTHLY_URL,
            headers={"Accept": "application/vnd.sdmx.data+csv; version=1.0.0; charset=utf-8"},
            timeout=35,
        )
        r.raise_for_status()
        cache_csv.write_text(r.text, encoding="utf-8")
    df = pd.read_csv(cache_csv)
    df = df[df["REF_AREA"].isin(isos | {"USA"})][["REF_AREA", "TIME_PERIOD", "OBS_VALUE"]].copy()
    df["OBS_VALUE"] = pd.to_numeric(df["OBS_VALUE"], errors="coerce")
    df = df.dropna(subset=["OBS_VALUE", "TIME_PERIOD"])
    return df


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TAB_DIR.mkdir(parents=True, exist_ok=True)

    panel = pd.read_parquet(DATA_DIR / "sovereign_panel.parquet")
    isos = set(panel["iso3"].unique())
    debt_med = float(panel["debt_gdp_pct"].median())

    oecd_df = fetch_oecd_monthly(isos)
    us_m = oecd_df[oecd_df["REF_AREA"] == "USA"].set_index("TIME_PERIOD")["OBS_VALUE"].to_dict()
    ctry_m = oecd_df[oecd_df["REF_AREA"] != "USA"].copy()
    ctry_m["us10y"] = ctry_m["TIME_PERIOD"].map(us_m)
    ctry_m = ctry_m.dropna(subset=["us10y"]).copy()
    ctry_m["spread_bps"] = np.maximum(5.0, (ctry_m["OBS_VALUE"] - ctry_m["us10y"]) * 100.0)
    ctry_m["year"] = ctry_m["TIME_PERIOD"].str.slice(0, 4).astype(int)
    ctry_m["month"] = ctry_m["TIME_PERIOD"].str.slice(5, 7).astype(int)
    ctry_m = ctry_m[(ctry_m["year"] >= 1995) & (ctry_m["year"] <= 2024)].copy()
    ctry_m = ctry_m.rename(columns={"REF_AREA": "iso3"}).sort_values(["iso3", "year", "month"]).reset_index(drop=True)

    # Monthly SPEI-12 from NASA POWER cache
    days_m = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    lat_map = panel.drop_duplicates("iso3").set_index("iso3")["lat"].to_dict()
    spei_rows: list[dict[str, Any]] = []
    for iso in sorted(ctry_m["iso3"].unique()):
        cpath = CLIM_CACHE / f"{iso}.json"
        if not cpath.exists():
            continue
        raw = json.loads(cpath.read_text(encoding="utf-8"))
        lat_d = float(lat_map.get(iso, 20.0))
        idx_keys = [(y, m) for y in range(1995, 2025) for m in range(1, 13)]
        wb = []
        for y, m in idx_keys:
            pr, tm, tx, tn = raw.get(f"{y}-{m:02d}", [2.5, 18.0, 22.0, 14.0])
            wb.append(pr * days_m[m - 1] - hargreaves_pet_mm(lat_d, m, tm, tx, tn))
        wb12 = pd.Series(wb).rolling(12, min_periods=1).mean().to_numpy() * 12.0
        spei = np.zeros_like(wb12)
        for m_off in range(12):
            sl = slice(m_off, len(wb12), 12)
            w_m = wb12[sl]
            spei[sl] = (w_m - w_m.mean()) / max(1e-6, w_m.std())
        for idx_i, (y, m) in enumerate(idx_keys):
            spei_rows.append({"iso3": iso, "year": y, "month": m, "drought_m_z": -float(spei[idx_i])})

    spei_df = pd.DataFrame(spei_rows)
    ann_debt = panel[["iso3", "year", "debt_gdp_pct", "reserves_months"]].copy()
    ann_debt["l_debt"] = ann_debt.groupby("iso3")["debt_gdp_pct"].shift(1)
    ann_debt["l_res"] = ann_debt.groupby("iso3")["reserves_months"].shift(1)

    mdf = ctry_m.merge(spei_df, on=["iso3", "year", "month"], how="inner").merge(
        ann_debt[["iso3", "year", "l_debt", "l_res"]], on=["iso3", "year"], how="inner"
    )
    mdf = mdf.sort_values(["iso3", "year", "month"]).reset_index(drop=True)
    mdf["t_idx"] = (mdf["year"] - 1995) * 12 + mdf["month"]
    mdf["d_spread"] = mdf.groupby("iso3")["spread_bps"].diff()
    mdf["l1_ds"] = mdf.groupby("iso3")["d_spread"].shift(1)
    mdf["l2_ds"] = mdf.groupby("iso3")["d_spread"].shift(2)
    mdf["l3_ds"] = mdf.groupby("iso3")["d_spread"].shift(3)
    mdf["f_debt"] = 1.0 / (1.0 + np.exp(-0.15 * (mdf["l_debt"] - debt_med)))
    mdf["dr_hi"] = mdf["f_debt"] * mdf["drought_m_z"]
    mdf["dr_lo"] = (1.0 - mdf["f_debt"]) * mdf["drought_m_z"]

    horizons = [0, 3, 6, 12, 18, 24]
    results: list[dict[str, Any]] = []
    for h in horizons:
        mdf[f"y_h{h}"] = mdf.groupby("iso3")["spread_bps"].shift(-h) - mdf.groupby("iso3")["spread_bps"].shift(1)
        sub = mdf.dropna(subset=[f"y_h{h}", "dr_hi", "dr_lo", "l1_ds", "l2_ds", "l3_ds", "l_debt", "l_res"]).copy()
        fe = pd.get_dummies(sub["iso3"], drop_first=True, dtype=float)
        X = pd.concat([sub[["dr_hi", "dr_lo", "l1_ds", "l2_ds", "l3_ds", "l_debt", "l_res"]], fe], axis=1)
        X = sm.add_constant(X)
        fit = sm.OLS(sub[f"y_h{h}"], X).fit(cov_type="cluster", cov_kwds={"groups": sub["iso3"]})
        results.append({
            "horizon_months": h,
            "beta_high_debt": round(float(fit.params["dr_hi"]), 3),
            "se_high_debt": round(float(fit.bse["dr_hi"]), 3),
            "p_high_debt": round(float(fit.pvalues["dr_hi"]), 4),
            "beta_low_debt": round(float(fit.params["dr_lo"]), 3),
            "se_low_debt": round(float(fit.bse["dr_lo"]), 3),
            "p_low_debt": round(float(fit.pvalues["dr_lo"]), 4),
            "n_obs": int(fit.nobs),
            "n_countries": int(sub["iso3"].nunique()),
        })

    out_obj = {
        "n_countries": int(mdf["iso3"].nunique()),
        "n_monthly_obs": int(len(mdf)),
        "horizons": results,
    }
    (OUTPUT_DIR / "monthly_tier1_validation.json").write_text(json.dumps(out_obj, indent=2), encoding="utf-8")

    tex = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\footnotesize",
        r"\setlength{\tabcolsep}{4pt}",
        r"\caption{High-Frequency Monthly OECD 10-Year Sovereign Spread Validation ($h = 0 \dots 24$ Months)}",
        r"\label{tab:monthly_validation}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrr}",
        r"\toprule",
        r"Horizon (Months) & High-Debt $\beta$ (SE) & High-Debt $p$ & Low-Debt $\beta$ (SE) & Obs. & Economies \\",
        r"\midrule",
    ]
    for r in results:
        tex.append(
            f"$h = {r['horizon_months']}$ & ${r['beta_high_debt']:+.2f}$ ({r['se_high_debt']:.2f}) & {r['p_high_debt']:.3f} & "
            f"${r['beta_low_debt']:+.2f}$ ({r['se_low_debt']:.2f}) & {r['n_obs']:,} & {r['n_countries']} \\\\"
        )
    tex.extend([
        r"\bottomrule",
        r"\end{tabular*}",
        r"\vspace{4pt}",
        r"\begin{minipage}{\textwidth}",
        r"\footnotesize\textit{Notes:} Monthly local projections of cumulative 10-year sovereign yield spreads over U.S.\ Treasuries (OECD \texttt{IRLT}, bps) on monthly NASA POWER SPEI-12 drought anomalies, country fixed effects, three lags of monthly spread changes, lagged debt/GDP, and reserves, with country-clustered standard errors.",
        r"\end{minipage}",
        r"\end{table}",
    ])
    (TAB_DIR / "tab_monthly_validation.tex").write_text("\n".join(tex) + "\n", encoding="utf-8")
    print(f"[Stage 04c] Monthly Tier-1 validation complete ({out_obj['n_countries']} economies, {out_obj['n_monthly_obs']:,} obs)")


if __name__ == "__main__":
    main()
