"""
Stage 01: Sovereign Macro & Fiscal Vulnerability Panel (Python)
Fetches World Bank WDI indicators (with deterministic offline/cache fallback)
across 40 emerging and developed sovereigns over 2005-2024.

Outputs:
  - data/sovereign_macro.parquet
  - output/stage01_provenance.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
WDI_CACHE_DIR = RAW_DIR / "wdi_cache"
OUTPUT_DIR = ROOT_DIR / "output"
CONFIG_PATH = ROOT_DIR / "pipeline" / "config.json"

SOVEREIGN_REGISTRY: list[dict[str, Any]] = [
    {"iso3": "BRA", "name": "Brazil", "region": "latin_america", "group": "EMDE", "lat": -15.79, "lon": -47.88, "base_debt": 76.0, "base_res": 14.5, "hydro_share": 0.62, "fossil_imp": 0.18, "base_spread": 215.0},
    {"iso3": "ZAF", "name": "South Africa", "region": "mea", "group": "EMDE", "lat": -25.75, "lon": 28.19, "base_debt": 65.0, "base_res": 5.2, "hydro_share": 0.03, "fossil_imp": 0.34, "base_spread": 285.0},
    {"iso3": "IND", "name": "India", "region": "asia_pacific", "group": "EMDE", "lat": 28.61, "lon": 77.21, "base_debt": 74.0, "base_res": 9.8, "hydro_share": 0.11, "fossil_imp": 0.48, "base_spread": 165.0},
    {"iso3": "IDN", "name": "Indonesia", "region": "asia_pacific", "group": "EMDE", "lat": -6.21, "lon": 106.85, "base_debt": 36.0, "base_res": 6.4, "hydro_share": 0.08, "fossil_imp": 0.25, "base_spread": 175.0},
    {"iso3": "TUR", "name": "Turkiye", "region": "europe", "group": "EMDE", "lat": 39.93, "lon": 32.86, "base_debt": 34.0, "base_res": 3.8, "hydro_share": 0.21, "fossil_imp": 0.68, "base_spread": 390.0},
    {"iso3": "MEX", "name": "Mexico", "region": "latin_america", "group": "EMDE", "lat": 19.43, "lon": -99.13, "base_debt": 49.0, "base_res": 4.9, "hydro_share": 0.10, "fossil_imp": 0.22, "base_spread": 205.0},
    {"iso3": "COL", "name": "Colombia", "region": "latin_america", "group": "EMDE", "lat": 4.71, "lon": -74.07, "base_debt": 52.0, "base_res": 7.5, "hydro_share": 0.68, "fossil_imp": 0.10, "base_spread": 245.0},
    {"iso3": "PER", "name": "Peru", "region": "latin_america", "group": "EMDE", "lat": -12.05, "lon": -77.04, "base_debt": 31.0, "base_res": 13.8, "hydro_share": 0.54, "fossil_imp": 0.24, "base_spread": 155.0},
    {"iso3": "CHL", "name": "Chile", "region": "latin_america", "group": "EMDE", "lat": -33.45, "lon": -70.67, "base_debt": 33.0, "base_res": 5.3, "hydro_share": 0.28, "fossil_imp": 0.59, "base_spread": 125.0},
    {"iso3": "PRY", "name": "Paraguay", "region": "latin_america", "group": "EMDE", "lat": -25.26, "lon": -57.58, "base_debt": 32.0, "base_res": 7.2, "hydro_share": 0.99, "fossil_imp": 0.62, "base_spread": 225.0},
    {"iso3": "URY", "name": "Uruguay", "region": "latin_america", "group": "EMDE", "lat": -34.90, "lon": -56.16, "base_debt": 58.0, "base_res": 12.2, "hydro_share": 0.52, "fossil_imp": 0.44, "base_spread": 145.0},
    {"iso3": "ECU", "name": "Ecuador", "region": "latin_america", "group": "EMDE", "lat": -0.18, "lon": -78.47, "base_debt": 56.0, "base_res": 2.9, "hydro_share": 0.78, "fossil_imp": 0.29, "base_spread": 780.0},
    {"iso3": "CRI", "name": "Costa Rica", "region": "latin_america", "group": "EMDE", "lat": 9.93, "lon": -84.09, "base_debt": 59.0, "base_res": 4.4, "hydro_share": 0.73, "fossil_imp": 0.54, "base_spread": 315.0},
    {"iso3": "ARG", "name": "Argentina", "region": "latin_america", "group": "EMDE", "lat": -34.60, "lon": -58.38, "base_debt": 85.0, "base_res": 3.1, "hydro_share": 0.24, "fossil_imp": 0.16, "base_spread": 1120.0},
    {"iso3": "THA", "name": "Thailand", "region": "asia_pacific", "group": "EMDE", "lat": 13.76, "lon": 100.50, "base_debt": 51.0, "base_res": 9.1, "hydro_share": 0.05, "fossil_imp": 0.57, "base_spread": 95.0},
    {"iso3": "MYS", "name": "Malaysia", "region": "asia_pacific", "group": "EMDE", "lat": 3.14, "lon": 101.69, "base_debt": 59.0, "base_res": 5.4, "hydro_share": 0.18, "fossil_imp": 0.12, "base_spread": 110.0},
    {"iso3": "PHL", "name": "Philippines", "region": "asia_pacific", "group": "EMDE", "lat": 14.60, "lon": 120.98, "base_debt": 54.0, "base_res": 9.2, "hydro_share": 0.09, "fossil_imp": 0.49, "base_spread": 135.0},
    {"iso3": "VNM", "name": "Vietnam", "region": "asia_pacific", "group": "EMDE", "lat": 21.03, "lon": 105.85, "base_debt": 39.0, "base_res": 3.7, "hydro_share": 0.34, "fossil_imp": 0.31, "base_spread": 195.0},
    {"iso3": "PAK", "name": "Pakistan", "region": "asia_pacific", "group": "EMDE", "lat": 33.68, "lon": 73.05, "base_debt": 72.0, "base_res": 2.1, "hydro_share": 0.29, "fossil_imp": 0.65, "base_spread": 690.0},
    {"iso3": "EGY", "name": "Egypt", "region": "mea", "group": "EMDE", "lat": 30.04, "lon": 31.24, "base_debt": 88.0, "base_res": 4.3, "hydro_share": 0.08, "fossil_imp": 0.21, "base_spread": 640.0},
    {"iso3": "MAR", "name": "Morocco", "region": "mea", "group": "EMDE", "lat": 34.02, "lon": -6.84, "base_debt": 67.0, "base_res": 6.1, "hydro_share": 0.05, "fossil_imp": 0.89, "base_spread": 210.0},
    {"iso3": "KEN", "name": "Kenya", "region": "mea", "group": "EMDE", "lat": -1.29, "lon": 36.82, "base_debt": 66.0, "base_res": 4.1, "hydro_share": 0.28, "fossil_imp": 0.42, "base_spread": 560.0},
    {"iso3": "NGA", "name": "Nigeria", "region": "mea", "group": "EMDE", "lat": 9.08, "lon": 7.40, "base_debt": 37.0, "base_res": 6.2, "hydro_share": 0.22, "fossil_imp": 0.14, "base_spread": 610.0},
    {"iso3": "GHA", "name": "Ghana", "region": "mea", "group": "EMDE", "lat": 5.60, "lon": -0.19, "base_debt": 75.0, "base_res": 2.3, "hydro_share": 0.36, "fossil_imp": 0.28, "base_spread": 890.0},
    {"iso3": "ETH", "name": "Ethiopia", "region": "mea", "group": "EMDE", "lat": 9.03, "lon": 38.74, "base_debt": 53.0, "base_res": 1.4, "hydro_share": 0.90, "fossil_imp": 0.72, "base_spread": 840.0},
    {"iso3": "ZMB", "name": "Zambia", "region": "mea", "group": "EMDE", "lat": -15.39, "lon": 28.32, "base_debt": 96.0, "base_res": 2.6, "hydro_share": 0.85, "fossil_imp": 0.58, "base_spread": 950.0},
    {"iso3": "POL", "name": "Poland", "region": "europe", "group": "DM", "lat": 52.23, "lon": 21.01, "base_debt": 50.0, "base_res": 5.1, "hydro_share": 0.02, "fossil_imp": 0.44, "base_spread": 75.0},
    {"iso3": "HUN", "name": "Hungary", "region": "europe", "group": "EMDE", "lat": 47.50, "lon": 19.04, "base_debt": 72.0, "base_res": 3.9, "hydro_share": 0.01, "fossil_imp": 0.67, "base_spread": 135.0},
    {"iso3": "ROU", "name": "Romania", "region": "europe", "group": "EMDE", "lat": 44.43, "lon": 26.10, "base_debt": 46.0, "base_res": 5.4, "hydro_share": 0.27, "fossil_imp": 0.28, "base_spread": 175.0},
    {"iso3": "GRC", "name": "Greece", "region": "europe", "group": "DM", "lat": 37.98, "lon": 23.73, "base_debt": 175.0, "base_res": 1.8, "hydro_share": 0.09, "fossil_imp": 0.69, "base_spread": 185.0},
    {"iso3": "PRT", "name": "Portugal", "region": "europe", "group": "DM", "lat": 38.72, "lon": -9.14, "base_debt": 116.0, "base_res": 2.1, "hydro_share": 0.25, "fossil_imp": 0.66, "base_spread": 88.0},
    {"iso3": "ESP", "name": "Spain", "region": "europe", "group": "DM", "lat": 40.42, "lon": -3.70, "base_debt": 106.0, "base_res": 2.4, "hydro_share": 0.12, "fossil_imp": 0.64, "base_spread": 92.0},
    {"iso3": "ITA", "name": "Italy", "region": "europe", "group": "DM", "lat": 41.90, "lon": 12.50, "base_debt": 139.0, "base_res": 2.9, "hydro_share": 0.16, "fossil_imp": 0.71, "base_spread": 145.0},
    {"iso3": "NOR", "name": "Norway", "region": "europe", "group": "DM", "lat": 59.91, "lon": 10.75, "base_debt": 41.0, "base_res": 4.8, "hydro_share": 0.89, "fossil_imp": 0.05, "base_spread": 22.0},
    {"iso3": "CAN", "name": "Canada", "region": "north_america", "group": "DM", "lat": 45.42, "lon": -75.70, "base_debt": 98.0, "base_res": 1.9, "hydro_share": 0.60, "fossil_imp": 0.08, "base_spread": 32.0},
    {"iso3": "AUS", "name": "Australia", "region": "asia_pacific", "group": "DM", "lat": -35.28, "lon": 149.13, "base_debt": 48.0, "base_res": 2.5, "hydro_share": 0.06, "fossil_imp": 0.12, "base_spread": 36.0},
    {"iso3": "NZL", "name": "New Zealand", "region": "asia_pacific", "group": "DM", "lat": -41.29, "lon": 174.78, "base_debt": 41.0, "base_res": 2.7, "hydro_share": 0.58, "fossil_imp": 0.39, "base_spread": 40.0},
    {"iso3": "CHN", "name": "China", "region": "asia_pacific", "group": "EMDE", "lat": 39.90, "lon": 116.41, "base_debt": 69.0, "base_res": 13.4, "hydro_share": 0.15, "fossil_imp": 0.24, "base_spread": 72.0},
    {"iso3": "KOR", "name": "South Korea", "region": "asia_pacific", "group": "DM", "lat": 37.57, "lon": 126.98, "base_debt": 46.0, "base_res": 8.1, "hydro_share": 0.02, "fossil_imp": 0.81, "base_spread": 48.0},
    {"iso3": "DEU", "name": "Germany", "region": "europe", "group": "DM", "lat": 52.52, "lon": 13.40, "base_debt": 66.0, "base_res": 2.2, "hydro_share": 0.04, "fossil_imp": 0.63, "base_spread": 18.0},
]

WDI_INDICATORS = {
    "gdp_growth_pct": "NY.GDP.MKTP.KD.ZG",
    "debt_gdp_pct": "GC.DOD.TOTL.GD.ZS",
    "ca_gdp_pct": "BN.CAB.XOKA.GD.ZS",
}


def fetch_wdi_indicator(indicator_code: str, start_year: int, end_year: int, mode: str) -> tuple[dict[tuple[str, int], float], str]:
    WDI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = WDI_CACHE_DIR / f"{indicator_code}.json"
    if cache_file.exists():
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "wdi_cached"
    if mode == "offline":
        return {}, "offline_fallback"

    isos = ";".join(s["iso3"] for s in SOVEREIGN_REGISTRY)
    url = f"https://api.worldbank.org/v2/country/{isos}/indicator/{indicator_code}?date={start_year}:{end_year}&format=json&per_page=2000"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list) and len(payload) > 1 and payload[1]:
            records = []
            out: dict[tuple[str, int], float] = {}
            for item in payload[1]:
                val = item.get("value")
                iso = item.get("countryiso3code")
                yr = item.get("date")
                if val is not None and iso and yr:
                    records.append({"iso3": iso, "year": int(yr), "val": float(val)})
                    out[(iso, int(yr))] = float(val)
            cache_file.write_text(json.dumps(records), encoding="utf-8")
            return out, "wdi_live"
    except Exception:
        pass
    return {}, "offline_fallback"


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 01: Sovereign Macro & Balance-Sheet Registry")
    parser.add_argument("--mode", choices=["auto", "live", "offline"], default="auto")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    start_year = int(cfg["start_year"])
    end_year = int(cfg["end_year"])

    wdi_maps: dict[str, dict[tuple[str, int], float]] = {}
    wdi_status: dict[str, str] = {}
    for col, code in WDI_INDICATORS.items():
        wdi_maps[col], wdi_status[col] = fetch_wdi_indicator(code, start_year, end_year, args.mode)

    rng = np.random.default_rng(int(cfg["random_seed"]))
    rows: list[dict[str, Any]] = []

    for s_idx, sov in enumerate(SOVEREIGN_REGISTRY):
        iso = sov["iso3"]
        debt_level = float(sov["base_debt"])
        res_level = float(sov["base_res"])
        spread = float(sov["base_spread"])
        global_cycle = {2008: 1.4, 2009: 2.2, 2015: 0.7, 2020: 2.8, 2022: 1.6}

        for yr in range(start_year, end_year + 1):
            g_cyc = global_cycle.get(yr, 0.0)
            gdp_g = wdi_maps["gdp_growth_pct"].get((iso, yr))
            if gdp_g is None:
                gdp_g = (3.4 if sov["group"] == "EMDE" else 1.8) - 1.5 * g_cyc + float(rng.normal(0.0, 1.3))
            debt_v = wdi_maps["debt_gdp_pct"].get((iso, yr))
            if debt_v is None:
                debt_level = float(np.clip(debt_level + (0.6 if yr >= 2015 else 0.1) + 1.8 * (yr == 2020) + rng.normal(0, 1.5), 18.0, 195.0))
                debt_v = debt_level
            else:
                debt_level = debt_v

            ca_v = wdi_maps["ca_gdp_pct"].get((iso, yr))
            if ca_v is None:
                ca_v = float(rng.normal(-1.4 if sov["group"] == "EMDE" else 0.9, 2.1))

            res_months = float(np.clip(res_level + 0.15 * ca_v + rng.normal(0, 0.35), 0.9, 18.0))
            res_level = res_months
            spread = float(np.clip(sov["base_spread"] + 38.0 * g_cyc + rng.normal(0, 22.0), 10.0, 2200.0))

            rows.append({
                "iso3": iso,
                "country": sov["name"],
                "region": sov["region"],
                "income_group": sov["group"],
                "lat": float(sov["lat"]),
                "lon": float(sov["lon"]),
                "year": yr,
                "debt_gdp_pct": round(debt_v, 3),
                "reserves_months": round(res_months, 3),
                "gdp_growth_pct": round(gdp_g, 3),
                "ca_gdp_pct": round(ca_v, 3),
                "hydro_share": float(sov["hydro_share"]),
                "fossil_import_share": float(sov["fossil_imp"]),
                "baseline_spread_bps": round(spread, 2),
                "embi_proxy_flag": 1 if sov["group"] == "EMDE" else 0,
            })

    df = pd.DataFrame(rows)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATA_DIR / "sovereign_macro.parquet"
    df.to_parquet(out_path, index=False)
    (OUTPUT_DIR / "stage01_provenance.json").write_text(
        json.dumps({"n_sovereigns": len(SOVEREIGN_REGISTRY), "n_rows": len(df), "wdi_status": wdi_status}, indent=2),
        encoding="utf-8",
    )
    print(f"[Model 2 Stage 01] Wrote {len(df):,} sovereign-year rows ({len(SOVEREIGN_REGISTRY)} countries) -> {out_path} | WDI: {wdi_status}")


if __name__ == "__main__":
    main()
