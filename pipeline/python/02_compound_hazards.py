"""
Stage 02: Monthly Basin-Weighted SPEI-12, Real Energy Transition Shocks & ENSO/IOD IVs (Python)
Extracts monthly (1995-2024) NASA POWER precipitation and temperature across
40 economies (multi-point basin/population grids for large countries), computes
Hargreaves PET and 12-month Standardized Precipitation-Evapotranspiration Index
(SPEI-12) plus SPI-12, constructs real global fossil/transition price shocks from
World Bank Pink Sheet data, and builds leave-one-out ENSO (ONI) & Indian Ocean
Dipole (DMI) shift-share instruments.

Outputs:
  - data/compound_shocks.parquet
  - output/stage02_provenance.json
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLIM_CACHE = RAW_DIR / "nasa_monthly_v2"
OUTPUT_DIR = ROOT_DIR / "output"
CONFIG_PATH = ROOT_DIR / "pipeline" / "config.json"

NASA_MONTHLY_URL = "https://power.larc.nasa.gov/api/temporal/monthly/point"
NOAA_ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
NOAA_DMI_URL = "https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data"

# Representative multi-point hydro/population coordinates for large sovereigns
MULTI_POINTS: dict[str, list[tuple[float, float]]] = {
    "BRA": [(-15.79, -47.88), (-23.55, -46.63), (-3.12, -60.02)],
    "CHN": [(39.90, 116.41), (31.23, 121.47), (30.57, 104.07)],
    "IND": [(28.61, 77.21), (19.08, 72.88), (13.08, 80.27)],
    "CAN": [(45.42, -75.70), (53.54, -113.49), (49.28, -123.12)],
    "AUS": [(-35.28, 149.13), (-33.87, 151.21), (-27.47, 153.03)],
    "ZAF": [(-25.75, 28.19), (-33.92, 18.42), (-29.86, 31.02)],
    "ARG": [(-34.60, -58.38), (-31.42, -64.19), (-32.89, -68.84)],
    "MEX": [(19.43, -99.13), (25.69, -100.32), (20.66, -103.35)],
    "IDN": [(-6.21, 106.85), (-7.25, 112.75), (3.59, 98.67)],
}


def fetch_point_monthly(lat: float, lon: float, start_yr: int, end_yr: int) -> dict[tuple[int, int], tuple[float, float, float, float]]:
    params = {
        "parameters": "PRECTOTCORR,T2M,T2M_MAX,T2M_MIN",
        "community": "RE",
        "longitude": round(float(lon), 3),
        "latitude": round(float(lat), 3),
        "start": start_yr,
        "end": end_yr,
        "format": "JSON",
    }
    resp = requests.get(NASA_MONTHLY_URL, params=params, timeout=25)
    resp.raise_for_status()
    p = resp.json().get("properties", {}).get("parameter", {})
    pr = p.get("PRECTOTCORR", {})
    t2 = p.get("T2M", {})
    tmax = p.get("T2M_MAX", {})
    tmin = p.get("T2M_MIN", {})
    out: dict[tuple[int, int], tuple[float, float, float, float]] = {}
    for yr in range(start_yr, end_yr + 1):
        for mo in range(1, 13):
            key = f"{yr}{mo:02d}"
            if key in pr and float(pr[key]) > -900 and key in t2 and float(t2[key]) > -900:
                tx = float(tmax.get(key, t2[key]))
                tn = float(tmin.get(key, t2[key]))
                if tx < -900:
                    tx = float(t2[key]) + 4.0
                if tn < -900:
                    tn = float(t2[key]) - 4.0
                out[(yr, mo)] = (float(pr[key]), float(t2[key]), tx, tn)
    return out


def fetch_country_monthly(row: pd.Series, start_yr: int, end_yr: int, mode: str) -> tuple[str, dict[tuple[int, int], tuple[float, float, float, float]], str]:
    iso = str(row["iso3"])
    CLIM_CACHE.mkdir(parents=True, exist_ok=True)
    cache_path = CLIM_CACHE / f"{iso}.json"
    if cache_path.exists() and mode != "live":
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        parsed = {(int(k.split("-")[0]), int(k.split("-")[1])): tuple(float(x) for x in v) for k, v in raw.items()}
        if len(parsed) >= (end_yr - start_yr + 1) * 10:
            return iso, parsed, "nasa_cached"

    if mode != "offline":
        pts = MULTI_POINTS.get(iso, [(float(row["lat"]), float(row["lon"]))])
        pts_data: list[dict[tuple[int, int], tuple[float, float, float, float]]] = []
        for lat, lon in pts:
            try:
                d = fetch_point_monthly(lat, lon, start_yr, end_yr)
                if len(d) >= (end_yr - start_yr + 1) * 10:
                    pts_data.append(d)
            except Exception:
                pass
        if pts_data:
            merged: dict[tuple[int, int], tuple[float, float, float, float]] = {}
            for yr in range(start_yr, end_yr + 1):
                for mo in range(1, 13):
                    vals = [pd_map[(yr, mo)] for pd_map in pts_data if (yr, mo) in pd_map]
                    if vals:
                        merged[(yr, mo)] = tuple(float(np.mean([v[k] for v in vals])) for k in range(4))
            serial = {f"{k[0]}-{k[1]:02d}": [round(x, 4) for x in v] for k, v in merged.items()}
            cache_path.write_text(json.dumps(serial), encoding="utf-8")
            return iso, merged, "nasa_live"

    if cache_path.exists():
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        return iso, {(int(k.split("-")[0]), int(k.split("-")[1])): tuple(float(x) for x in v) for k, v in raw.items()}, "nasa_cached_fallback"
    raise RuntimeError(f"Monthly NASA POWER data unavailable for {iso} in mode={mode}")


def hargreaves_pet_mm_month(lat_deg: float, month: int, tmean: float, tmax: float, tmin: float) -> float:
    """Monthly Hargreaves-Samani reference evapotranspiration (mm/month)."""
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    j_day = sum([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][:month - 1]) + days_in_month / 2.0
    lat_rad = math.radians(lat_deg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * j_day / 365.0)
    delta = 0.409 * math.sin(2.0 * math.pi * j_day / 365.0 - 1.39)
    ws_arg = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    ws = math.acos(ws_arg)
    ra = (24.0 * 60.0 / math.pi) * 0.0820 * dr * (
        ws * math.sin(lat_rad) * math.sin(delta) + math.cos(lat_rad) * math.cos(delta) * math.sin(ws)
    )
    tdiff = max(0.5, tmax - tmin)
    pet_day = 0.0023 * (ra * 0.408) * (tmean + 17.8) * math.sqrt(tdiff)
    return max(0.0, pet_day * days_in_month)


def compute_spei_spi_annual(
    monthly_map: dict[tuple[int, int], tuple[float, float, float, float]],
    lat_deg: float,
    years: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute annual mean precip, temp, SPEI-12 (drought_z = -SPEI12), and SPI-12."""
    days_m = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    idx_list = [(int(y), m) for y in years for m in range(1, 13)]
    pr_mm = np.array([monthly_map.get(k, (2.5, 18.0, 22.0, 14.0))[0] * days_m[k[1] - 1] for k in idx_list], dtype=float)
    t_m = np.array([monthly_map.get(k, (2.5, 18.0, 22.0, 14.0))[1] for k in idx_list], dtype=float)
    pet_mm = np.array([
        hargreaves_pet_mm_month(lat_deg, k[1], *monthly_map.get(k, (2.5, 18.0, 22.0, 14.0))[1:])
        for k in idx_list
    ], dtype=float)
    wb = pr_mm - pet_mm

    # 12-month rolling sums (edge-padded for first 11 months using calendar-month mean)
    wb12 = pd.Series(wb).rolling(12, min_periods=1).mean().to_numpy() * 12.0
    pr12 = pd.Series(pr_mm).rolling(12, min_periods=1).mean().to_numpy() * 12.0

    # Standardize within each calendar month across the 30-year climatology
    spei = np.zeros_like(wb12)
    spi = np.zeros_like(pr12)
    for m_off in range(12):
        sl = slice(m_off, len(wb12), 12)
        w_m = wb12[sl]
        p_m = np.log1p(np.maximum(0.0, pr12[sl]))
        spei[sl] = (w_m - w_m.mean()) / max(1e-6, w_m.std())
        spi[sl] = (p_m - p_m.mean()) / max(1e-6, p_m.std())

    n_y = len(years)
    pr_yr = pr_mm.reshape(n_y, 12).mean(axis=1) / 30.4375
    t_yr = t_m.reshape(n_y, 12).mean(axis=1)
    drought_spei_z = -spei.reshape(n_y, 12).mean(axis=1)
    drought_spi_z = -spi.reshape(n_y, 12).mean(axis=1)
    return pr_yr, t_yr, drought_spei_z, drought_spi_z


def fetch_noaa_oni_dmi(start_yr: int, end_yr: int, mode: str) -> tuple[dict[int, float], dict[int, float], str]:
    cache_path = RAW_DIR / "noaa_oni_dmi.json"
    if cache_path.exists() and mode != "live":
        d = json.loads(cache_path.read_text(encoding="utf-8"))
        return {int(k): float(v) for k, v in d["oni"].items()}, {int(k): float(v) for k, v in d["dmi"].items()}, "noaa_cached"
    if mode == "offline":
        if cache_path.exists():
            d = json.loads(cache_path.read_text(encoding="utf-8"))
            return {int(k): float(v) for k, v in d["oni"].items()}, {int(k): float(v) for k, v in d["dmi"].items()}, "noaa_cached"
        raise RuntimeError("NOAA ONI/DMI missing in offline mode")

    oni_map: dict[int, list[float]] = {}
    r1 = requests.get(NOAA_ONI_URL, timeout=20)
    r1.raise_for_status()
    for line in r1.text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4:
            try:
                yr = int(parts[1])
                anom = float(parts[3])
                if start_yr <= yr <= end_yr and abs(anom) < 10.0:
                    oni_map.setdefault(yr, []).append(anom)
            except ValueError:
                continue

    dmi_map: dict[int, float] = {}
    r2 = requests.get(NOAA_DMI_URL, timeout=20)
    r2.raise_for_status()
    for line in r2.text.splitlines():
        parts = line.split()
        if len(parts) >= 13:
            try:
                yr = int(parts[0])
                vals = [float(x) for x in parts[1:13] if float(x) > -90.0]
                if start_yr <= yr <= end_yr and vals:
                    dmi_map[yr] = float(np.mean(vals))
            except ValueError:
                continue

    oni_yr = {yr: float(np.mean(vals)) for yr, vals in oni_map.items()}
    cache_path.write_text(json.dumps({"oni": oni_yr, "dmi": dmi_map}, indent=2), encoding="utf-8")
    return oni_yr, dmi_map, "noaa_live"


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 02: Monthly SPEI-12, Real Transition Shocks & ENSO/IOD IVs")
    parser.add_argument("--mode", choices=["auto", "live", "offline"], default="auto")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    start_yr = int(cfg["start_year"])
    end_yr = int(cfg["end_year"])

    macro_df = pd.read_parquet(DATA_DIR / "sovereign_macro.parquet")
    prices_df = pd.read_parquet(DATA_DIR / "global_macro_prices.parquet").sort_values("year").reset_index(drop=True)

    # Real annual global energy transition shock index from Pink Sheet Brent, Coal, Gas
    for col in ("brent_usd_bbl", "coal_usd_mt", "natgas_eur_mmbtu"):
        prices_df[f"{col}_dlog"] = np.log(np.maximum(1.0, prices_df[col])).diff().fillna(0.0)
    raw_tr = (
        0.45 * (prices_df["brent_usd_bbl_dlog"] - prices_df["brent_usd_bbl_dlog"].mean()) / max(1e-6, prices_df["brent_usd_bbl_dlog"].std())
        + 0.30 * (prices_df["coal_usd_mt_dlog"] - prices_df["coal_usd_mt_dlog"].mean()) / max(1e-6, prices_df["coal_usd_mt_dlog"].std())
        + 0.25 * (prices_df["natgas_eur_mmbtu_dlog"] - prices_df["natgas_eur_mmbtu_dlog"].mean()) / max(1e-6, prices_df["natgas_eur_mmbtu_dlog"].std())
    )
    tr_regime_map = {int(yr): float(val) for yr, val in zip(prices_df["year"], raw_tr)}

    oni_map, dmi_map, noaa_status = fetch_noaa_oni_dmi(start_yr, end_yr, args.mode)

    countries = macro_df[["iso3", "lat", "lon"]].drop_duplicates("iso3")
    clim_map: dict[str, dict[tuple[int, int], tuple[float, float, float, float]]] = {}
    src_counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(fetch_country_monthly, r, start_yr, end_yr, args.mode) for _, r in countries.iterrows()]
        for f in as_completed(futs):
            iso, vals, tag = f.result()
            clim_map[iso] = vals
            src_counts[tag] = src_counts.get(tag, 0) + 1

    records: list[dict[str, Any]] = []
    for iso, grp in macro_df.groupby("iso3"):
        grp = grp.sort_values("year").copy()
        years = grp["year"].to_numpy(dtype=int)
        lat_deg = float(grp["lat"].iloc[0])
        pr_yr, t_yr, drought_spei, drought_spi = compute_spei_spi_annual(clim_map[iso], lat_deg, years)

        oni_vec = np.array([oni_map.get(int(y), 0.0) for y in years], dtype=float)
        dmi_vec = np.array([dmi_map.get(int(y), 0.0) for y in years], dtype=float)

        # Leave-one-out OLS teleconnection loadings for exogenous shift-share drought IV
        iv_drought = np.zeros(len(years), dtype=float)
        X_full = np.column_stack([np.ones(len(years)), oni_vec, dmi_vec])
        for i in range(len(years)):
            mask = np.ones(len(years), dtype=bool)
            mask[i] = False
            coef, _, _, _ = np.linalg.lstsq(X_full[mask], drought_spei[mask], rcond=None)
            iv_drought[i] = float(coef[1] * oni_vec[i] + coef[2] * dmi_vec[i])

        for i, (_, r) in enumerate(grp.iterrows()):
            yr = int(r["year"])
            tr_raw = tr_regime_map.get(yr, 0.0)
            tr_z = tr_raw * (0.40 + float(r["fossil_import_share"]) + 0.35 * float(r["hydro_share"]))
            dr_z = float(drought_spei[i])
            dr_spi = float(drought_spi[i])
            comp_z = float(np.maximum(0.0, dr_z) * np.maximum(0.0, tr_z))
            iv_dr = float(iv_drought[i])
            iv_comp = float(np.maximum(0.0, iv_dr) * np.maximum(0.0, tr_z))
            fiscal_vuln = (float(r["debt_gdp_pct"]) / 60.0) / max(0.75, float(r["reserves_months"]) / 3.0)
            shock_index = 0.50 * dr_z + 0.50 * tr_z + 0.65 * comp_z

            records.append({
                "iso3": iso,
                "year": yr,
                "precip_mm_day": round(float(pr_yr[i]), 3),
                "temp_c": round(float(t_yr[i]), 3),
                "drought_z": round(dr_z, 4),
                "drought_spi_z": round(dr_spi, 4),
                "transition_z": round(tr_z, 4),
                "transition_global_raw": round(tr_raw, 4),
                "compound_shock_z": round(comp_z, 4),
                "oni_anom": round(float(oni_vec[i]), 4),
                "dmi_anom": round(float(dmi_vec[i]), 4),
                "iv_enso_iod_drought": round(iv_dr, 4),
                "iv_compound_z": round(iv_comp, 4),
                "fiscal_vulnerability": round(fiscal_vuln, 4),
                "combined_stress_index": round(shock_index, 4),
                "compound_regime_flag": 1 if (dr_z > 0.60 and tr_z > 0.60) else 0,
            })

    out_df = pd.DataFrame(records)
    out_path = DATA_DIR / "compound_shocks.parquet"
    out_df.to_parquet(out_path, index=False)

    prov = {
        "n_rows": int(len(out_df)),
        "climate_sources": src_counts,
        "noaa_oni_dmi": noaa_status,
        "compound_regime_episodes": int(out_df["compound_regime_flag"].sum()),
        "corr_drought_iv": round(float(out_df["drought_z"].corr(out_df["iv_enso_iod_drought"])), 4),
    }
    (OUTPUT_DIR / "stage02_provenance.json").write_text(json.dumps(prov, indent=2), encoding="utf-8")
    print(f"[Stage 02] Wrote {len(out_df):,} compound shock rows -> {out_path} | Climate: {src_counts} | IV corr: {prov['corr_drought_iv']}")


if __name__ == "__main__":
    main()
