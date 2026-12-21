"""
Stage 01: Sovereign Macro, Fiscal Buffers, Real Credit Spreads & BIS Creditor Network (Python)
Fetches real open-data series (1995-2024) across 40 economies:
  - IMF WEO General Government Gross Debt (GGXWDG_NGDP via datasets/imf-weo) + WDI cross-check
  - World Bank WDI Reserves (FI.RES.TOTL.MO), GDP Growth (NY.GDP.MKTP.KD.ZG),
    Current Account (BN.CAB.XOKA.GD.ZS), Lending Rate (FR.INR.LEND), External Debt (DT.DOD.DECT.GN.ZS)
  - OWID/Ember Hydroelectricity Share (hydro_share_elec) + WDI Net Energy Imports (EG.IMP.CONS.ZS)
  - Real Sovereign Spreads: Optional local EMBI/CDS hook -> OECD 10Y IRLT vs US 10Y ->
    ECB 10Y IRS vs US 10Y -> Damodaran 10Y CDS/Default Spread anchored to WDI/IMF fundamentals
  - World Bank CMO Pink Sheet Annual Energy Prices (Brent, Coal, Natural Gas)
  - BIS Consolidated Banking Statistics (WS_CBS_PUB) bilateral creditor-overlap contagion matrix

Outputs:
  - data/sovereign_macro.parquet
  - data/bis_creditor_weights.parquet
  - data/global_macro_prices.parquet
  - output/stage01_provenance.json
"""

from __future__ import annotations

import argparse
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
from typing import Any
import zipfile

import numpy as np
import openpyxl
import pandas as pd
import requests


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
WDI_CACHE_DIR = RAW_DIR / "wdi_cache"
OUTPUT_DIR = ROOT_DIR / "output"
CONFIG_PATH = ROOT_DIR / "pipeline" / "config.json"

# Harmonized against official IMF WEO Advanced Economies (DM: 10) vs EMDE (30)
SOVEREIGN_REGISTRY: list[dict[str, Any]] = [
    {"iso3": "BRA", "iso2": "BR", "name": "Brazil", "region": "latin_america", "group": "EMDE", "lat": -15.79, "lon": -47.88},
    {"iso3": "ZAF", "iso2": "ZA", "name": "South Africa", "region": "mea", "group": "EMDE", "lat": -25.75, "lon": 28.19},
    {"iso3": "IND", "iso2": "IN", "name": "India", "region": "asia_pacific", "group": "EMDE", "lat": 28.61, "lon": 77.21},
    {"iso3": "IDN", "iso2": "ID", "name": "Indonesia", "region": "asia_pacific", "group": "EMDE", "lat": -6.21, "lon": 106.85},
    {"iso3": "TUR", "iso2": "TR", "name": "Turkiye", "region": "europe", "group": "EMDE", "lat": 39.93, "lon": 32.86},
    {"iso3": "MEX", "iso2": "MX", "name": "Mexico", "region": "latin_america", "group": "EMDE", "lat": 19.43, "lon": -99.13},
    {"iso3": "COL", "iso2": "CO", "name": "Colombia", "region": "latin_america", "group": "EMDE", "lat": 4.71, "lon": -74.07},
    {"iso3": "PER", "iso2": "PE", "name": "Peru", "region": "latin_america", "group": "EMDE", "lat": -12.05, "lon": -77.04},
    {"iso3": "CHL", "iso2": "CL", "name": "Chile", "region": "latin_america", "group": "EMDE", "lat": -33.45, "lon": -70.67},
    {"iso3": "PRY", "iso2": "PY", "name": "Paraguay", "region": "latin_america", "group": "EMDE", "lat": -25.26, "lon": -57.58},
    {"iso3": "URY", "iso2": "UY", "name": "Uruguay", "region": "latin_america", "group": "EMDE", "lat": -34.90, "lon": -56.16},
    {"iso3": "ECU", "iso2": "EC", "name": "Ecuador", "region": "latin_america", "group": "EMDE", "lat": -0.18, "lon": -78.47},
    {"iso3": "CRI", "iso2": "CR", "name": "Costa Rica", "region": "latin_america", "group": "EMDE", "lat": 9.93, "lon": -84.09},
    {"iso3": "ARG", "iso2": "AR", "name": "Argentina", "region": "latin_america", "group": "EMDE", "lat": -34.60, "lon": -58.38},
    {"iso3": "THA", "iso2": "TH", "name": "Thailand", "region": "asia_pacific", "group": "EMDE", "lat": 13.76, "lon": 100.50},
    {"iso3": "MYS", "iso2": "MY", "name": "Malaysia", "region": "asia_pacific", "group": "EMDE", "lat": 3.14, "lon": 101.69},
    {"iso3": "PHL", "iso2": "PH", "name": "Philippines", "region": "asia_pacific", "group": "EMDE", "lat": 14.60, "lon": 120.98},
    {"iso3": "VNM", "iso2": "VN", "name": "Vietnam", "region": "asia_pacific", "group": "EMDE", "lat": 21.03, "lon": 105.85},
    {"iso3": "PAK", "iso2": "PK", "name": "Pakistan", "region": "asia_pacific", "group": "EMDE", "lat": 33.68, "lon": 73.05},
    {"iso3": "EGY", "iso2": "EG", "name": "Egypt", "region": "mea", "group": "EMDE", "lat": 30.04, "lon": 31.24},
    {"iso3": "MAR", "iso2": "MA", "name": "Morocco", "region": "mea", "group": "EMDE", "lat": 34.02, "lon": -6.84},
    {"iso3": "KEN", "iso2": "KE", "name": "Kenya", "region": "mea", "group": "EMDE", "lat": -1.29, "lon": 36.82},
    {"iso3": "NGA", "iso2": "NG", "name": "Nigeria", "region": "mea", "group": "EMDE", "lat": 9.08, "lon": 7.40},
    {"iso3": "GHA", "iso2": "GH", "name": "Ghana", "region": "mea", "group": "EMDE", "lat": 5.60, "lon": -0.19},
    {"iso3": "ETH", "iso2": "ET", "name": "Ethiopia", "region": "mea", "group": "EMDE", "lat": 9.03, "lon": 38.74},
    {"iso3": "ZMB", "iso2": "ZM", "name": "Zambia", "region": "mea", "group": "EMDE", "lat": -15.39, "lon": 28.32},
    {"iso3": "POL", "iso2": "PL", "name": "Poland", "region": "europe", "group": "EMDE", "lat": 52.23, "lon": 21.01},
    {"iso3": "HUN", "iso2": "HU", "name": "Hungary", "region": "europe", "group": "EMDE", "lat": 47.50, "lon": 19.04},
    {"iso3": "ROU", "iso2": "RO", "name": "Romania", "region": "europe", "group": "EMDE", "lat": 44.43, "lon": 26.10},
    {"iso3": "CHN", "iso2": "CN", "name": "China", "region": "asia_pacific", "group": "EMDE", "lat": 39.90, "lon": 116.41},
    {"iso3": "GRC", "iso2": "GR", "name": "Greece", "region": "europe", "group": "DM", "lat": 37.98, "lon": 23.73},
    {"iso3": "PRT", "iso2": "PT", "name": "Portugal", "region": "europe", "group": "DM", "lat": 38.72, "lon": -9.14},
    {"iso3": "ESP", "iso2": "ES", "name": "Spain", "region": "europe", "group": "DM", "lat": 40.42, "lon": -3.70},
    {"iso3": "ITA", "iso2": "IT", "name": "Italy", "region": "europe", "group": "DM", "lat": 41.90, "lon": 12.50},
    {"iso3": "NOR", "iso2": "NO", "name": "Norway", "region": "europe", "group": "DM", "lat": 59.91, "lon": 10.75},
    {"iso3": "CAN", "iso2": "CA", "name": "Canada", "region": "north_america", "group": "DM", "lat": 45.42, "lon": -75.70},
    {"iso3": "AUS", "iso2": "AU", "name": "Australia", "region": "asia_pacific", "group": "DM", "lat": -35.28, "lon": 149.13},
    {"iso3": "NZL", "iso2": "NZ", "name": "New Zealand", "region": "asia_pacific", "group": "DM", "lat": -41.29, "lon": 174.78},
    {"iso3": "KOR", "iso2": "KR", "name": "South Korea", "region": "asia_pacific", "group": "DM", "lat": 37.57, "lon": 126.98},
    {"iso3": "DEU", "iso2": "DE", "name": "Germany", "region": "europe", "group": "DM", "lat": 52.52, "lon": 13.40},
]

WDI_INDICATORS = {
    "gdp_growth_pct": "NY.GDP.MKTP.KD.ZG",
    "wdi_debt_gdp_pct": "GC.DOD.TOTL.GD.ZS",
    "ca_gdp_pct": "BN.CAB.XOKA.GD.ZS",
    "reserves_months": "FI.RES.TOTL.MO",
    "wdi_hydro_pct": "EG.ELC.HYRO.ZS",
    "net_energy_imp_pct": "EG.IMP.CONS.ZS",
    "lending_rate_pct": "FR.INR.LEND",
    "ext_debt_gni_pct": "DT.DOD.DECT.GN.ZS",
}

OECD_IRLT_URL = "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/.A.IRLT.PA.....?startPeriod=1995"
IMF_WEO_VALUES_URL = "https://raw.githubusercontent.com/datasets/imf-weo/main/data/values.csv"
OWID_ENERGY_URL = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
DAMODARAN_XLSX_URL = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/ctryprem.xlsx"
WB_PINK_SHEET_ANNUAL_URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Annual.xlsx"
BIS_CBS_BULK_URL = "https://data.bis.org/static/bulk/WS_CBS_PUB_csv_flat.zip"
ECB_IRS_URL = "https://data-api.ecb.europa.eu/service/data/IRS/A..L.L40.CI.0000.EUR.N.Z?format=csvdata&startPeriod=1995"


def fetch_wdi_indicator(indicator_code: str, start_year: int, end_year: int, mode: str) -> tuple[dict[tuple[str, int], float], str]:
    WDI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = WDI_CACHE_DIR / f"{indicator_code}.json"
    if cache_file.exists() and mode != "live":
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
        years_ok = [r for r in rows if start_year <= int(r["year"]) <= end_year]
        if years_ok and min(int(r["year"]) for r in years_ok) <= start_year + 2:
            return {(r["iso3"], int(r["year"])): float(r["val"]) for r in years_ok}, "wdi_cached"
    if mode == "offline":
        if cache_file.exists():
            rows = json.loads(cache_file.read_text(encoding="utf-8"))
            return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "wdi_cached_partial"
        return {}, "offline_missing"

    isos = ";".join(s["iso3"] for s in SOVEREIGN_REGISTRY)
    out: dict[tuple[str, int], float] = {}
    records: list[dict[str, Any]] = []
    page = 1
    try:
        while True:
            url = (
                f"https://api.worldbank.org/v2/country/{isos}/indicator/{indicator_code}"
                f"?date={start_year}:{end_year}&format=json&per_page=1000&page={page}"
            )
            resp = requests.get(url, timeout=25)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
                break
            meta = payload[0]
            for item in payload[1]:
                val = item.get("value")
                iso = item.get("countryiso3code")
                yr = item.get("date")
                if val is not None and iso and yr:
                    yr_i = int(yr)
                    records.append({"iso3": iso, "year": yr_i, "val": float(val)})
                    out[(iso, yr_i)] = float(val)
            if page >= int(meta.get("pages", 1)):
                break
            page += 1
        if records:
            cache_file.write_text(json.dumps(records), encoding="utf-8")
            return out, "wdi_live"
    except Exception as exc:
        print(f"[Stage 01] WDI {indicator_code} fetch warning: {exc}")
    if cache_file.exists():
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "wdi_cached_fallback"
    return {}, "unavailable"


def fetch_imf_weo_debt(isos: set[str], start_year: int, end_year: int, mode: str) -> tuple[dict[tuple[str, int], float], str]:
    cache_path = RAW_DIR / "imf_weo_debt.json"
    if cache_path.exists() and mode != "live":
        rows = json.loads(cache_path.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "imf_weo_cached"
    if mode == "offline":
        return {}, "offline_missing"
    try:
        resp = requests.get(IMF_WEO_VALUES_URL, timeout=60)
        resp.raise_for_status()
        df = pd.read_csv(StringIO(resp.text))
        sub = df[(df["Indicator"] == "GGXWDG_NGDP") & (df["Country"].isin(isos))].copy()
        sub["Year"] = pd.to_numeric(sub["Year"], errors="coerce")
        sub["Value"] = pd.to_numeric(sub["Value"], errors="coerce")
        sub = sub.dropna(subset=["Year", "Value"])
        sub = sub[(sub["Year"] >= start_year) & (sub["Year"] <= end_year)]
        records = [{"iso3": str(r.Country), "year": int(r.Year), "val": float(r.Value)} for r in sub.itertuples()]
        cache_path.write_text(json.dumps(records), encoding="utf-8")
        return {(r["iso3"], r["year"]): r["val"] for r in records}, "imf_weo_live"
    except Exception as exc:
        print(f"[Stage 01] IMF WEO debt fetch warning: {exc}")
    if cache_path.exists():
        rows = json.loads(cache_path.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "imf_weo_cached_fallback"
    return {}, "unavailable"


def fetch_owid_hydro(isos: set[str], start_year: int, end_year: int, mode: str) -> tuple[dict[tuple[str, int], float], str]:
    cache_path = RAW_DIR / "owid_hydro_share.json"
    if cache_path.exists() and mode != "live":
        rows = json.loads(cache_path.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "owid_cached"
    if mode == "offline":
        return {}, "offline_missing"
    try:
        df = pd.read_csv(OWID_ENERGY_URL, usecols=["iso_code", "year", "hydro_share_elec"])
        sub = df[(df["iso_code"].isin(isos)) & (df["year"] >= start_year) & (df["year"] <= end_year)].dropna(subset=["hydro_share_elec"])
        records = [{"iso3": str(r.iso_code), "year": int(r.year), "val": float(r.hydro_share_elec) / 100.0} for r in sub.itertuples()]
        cache_path.write_text(json.dumps(records), encoding="utf-8")
        return {(r["iso3"], r["year"]): r["val"] for r in records}, "owid_live"
    except Exception as exc:
        print(f"[Stage 01] OWID energy fetch warning: {exc}")
    if cache_path.exists():
        rows = json.loads(cache_path.read_text(encoding="utf-8"))
        return {(r["iso3"], int(r["year"])): float(r["val"]) for r in rows}, "owid_cached_fallback"
    return {}, "unavailable"


def fetch_oecd_and_ecb_yields(isos: set[str], iso2_to_iso3: dict[str, str], start_year: int, end_year: int, mode: str) -> tuple[dict[tuple[str, int], float], dict[int, float], str]:
    cache_path = RAW_DIR / "oecd_ecb_10y_yields.json"
    if cache_path.exists() and mode != "live":
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        ymap = {(r["iso3"], int(r["year"])): float(r["val"]) for r in payload["yields"]}
        us_map = {int(k): float(v) for k, v in payload["us10y"].items()}
        return ymap, us_map, "oecd_ecb_cached"
    if mode == "offline":
        return {}, {}, "offline_missing"

    ymap: dict[tuple[str, int], float] = {}
    us_map: dict[int, float] = {}
    try:
        r = requests.get(
            OECD_IRLT_URL,
            headers={"Accept": "application/vnd.sdmx.data+csv; version=1.0.0; charset=utf-8"},
            timeout=30,
        )
        r.raise_for_status()
        df = pd.read_csv(StringIO(r.text))
        for row in df.itertuples():
            ref = str(getattr(row, "REF_AREA", ""))
            yr = pd.to_numeric(getattr(row, "TIME_PERIOD", None), errors="coerce")
            val = pd.to_numeric(getattr(row, "OBS_VALUE", None), errors="coerce")
            if pd.isna(yr) or pd.isna(val):
                continue
            yr_i = int(yr)
            if not (start_year <= yr_i <= end_year):
                continue
            if ref == "USA":
                us_map[yr_i] = float(val)
            elif ref in isos:
                ymap[(ref, yr_i)] = float(val)
    except Exception as exc:
        print(f"[Stage 01] OECD IRLT warning: {exc}")

    try:
        r2 = requests.get(ECB_IRS_URL, timeout=25)
        if r2.status_code == 200:
            df2 = pd.read_csv(StringIO(r2.text))
            for row in df2.itertuples():
                area = str(getattr(row, "REF_AREA", ""))
                yr = pd.to_numeric(getattr(row, "TIME_PERIOD", None), errors="coerce")
                val = pd.to_numeric(getattr(row, "OBS_VALUE", None), errors="coerce")
                if pd.isna(yr) or pd.isna(val):
                    continue
                yr_i = int(yr)
                iso3 = iso2_to_iso3.get(area)
                if iso3 and start_year <= yr_i <= end_year and (iso3, yr_i) not in ymap:
                    ymap[(iso3, yr_i)] = float(val)
    except Exception as exc:
        print(f"[Stage 01] ECB IRS warning: {exc}")

    if ymap or us_map:
        records = [{"iso3": k[0], "year": k[1], "val": v} for k, v in ymap.items()]
        cache_path.write_text(json.dumps({"yields": records, "us10y": us_map}), encoding="utf-8")
        return ymap, us_map, "oecd_ecb_live"
    return {}, {}, "unavailable"


def fetch_damodaran_spreads(country_names: dict[str, str], mode: str) -> tuple[dict[str, float], str]:
    cache_path = RAW_DIR / "damodaran_default_spreads.json"
    if cache_path.exists() and mode != "live":
        return json.loads(cache_path.read_text(encoding="utf-8")), "damodaran_cached"
    if mode == "offline":
        return {}, "offline_missing"

    alias = {
        "Turkiye": "Turkey",
        "South Korea": "Korea",
        "Vietnam": "Vietnam",
        "United States": "United States",
    }
    name_to_iso = {v.lower(): k for k, v in country_names.items()}
    for iso, cname in country_names.items():
        if cname in alias:
            name_to_iso[alias[cname].lower()] = iso

    out: dict[str, float] = {}
    try:
        r = requests.get(DAMODARAN_XLSX_URL, timeout=30)
        r.raise_for_status()
        df_d = pd.read_excel(BytesIO(r.content), sheet_name="ERPs by country", header=7)
        ctry_col = df_d.columns[0]
        sp_col = next(c for c in df_d.columns if "default spread" in str(c).lower())
        for _, row in df_d.iterrows():
            cname = str(row[ctry_col] or "").strip().lower()
            val = pd.to_numeric(row[sp_col], errors="coerce")
            if cname in name_to_iso and pd.notna(val) and np.isfinite(val):
                bps = float(val) * 10000.0 if float(val) < 1.0 else float(val) * 100.0
                out[name_to_iso[cname]] = round(bps, 2)
        if out:
            cache_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
            return out, "damodaran_live"
    except Exception as exc:
        print(f"[Stage 01] Damodaran workbook warning: {exc}")
    return {}, "unavailable"


def fetch_pink_sheet_prices(start_year: int, end_year: int, mode: str) -> tuple[pd.DataFrame, str]:
    cache_path = RAW_DIR / "wb_pink_sheet_annual.parquet"
    if cache_path.exists() and mode != "live":
        return pd.read_parquet(cache_path), "pink_sheet_cached"
    if mode == "offline":
        return pd.DataFrame(), "offline_missing"
    try:
        r = requests.get(WB_PINK_SHEET_ANNUAL_URL, timeout=30)
        r.raise_for_status()
        wb = openpyxl.load_workbook(BytesIO(r.content), data_only=True, read_only=True)
        ws = wb["Annual Prices (Nominal)"]
        rows = list(ws.iter_rows(values_only=True))
        # Row 6 has commodity names, Row 7 units, data starts after
        header_row = None
        for idx, row in enumerate(rows[:15]):
            joined = " ".join(str(c) for c in row if c is not None).lower()
            if "crude oil, brent" in joined:
                header_row = idx
                break
        if header_row is None:
            raise ValueError("Pink Sheet header not found")
        cols = [str(c).strip() if c is not None else f"col_{j}" for j, c in enumerate(rows[header_row])]
        brent_idx = next(j for j, c in enumerate(cols) if "brent" in c.lower())
        coal_idx = next((j for j, c in enumerate(cols) if "coal, australian" in c.lower()), None)
        gas_idx = next((j for j, c in enumerate(cols) if "natural gas, europe" in c.lower()), None)

        recs = []
        for row in rows[header_row + 2:]:
            if not row or row[0] is None:
                continue
            try:
                yr = int(float(row[0]))
            except Exception:
                continue
            if start_year <= yr <= end_year:
                brent = pd.to_numeric(row[brent_idx], errors="coerce")
                coal = pd.to_numeric(row[coal_idx], errors="coerce") if coal_idx is not None else np.nan
                gas = pd.to_numeric(row[gas_idx], errors="coerce") if gas_idx is not None else np.nan
                recs.append({"year": yr, "brent_usd_bbl": float(brent), "coal_usd_mt": float(coal), "natgas_eur_mmbtu": float(gas)})
        df = pd.DataFrame(recs).sort_values("year").reset_index(drop=True)
        df.to_parquet(cache_path, index=False)
        return df, "pink_sheet_live"
    except Exception as exc:
        print(f"[Stage 01] Pink Sheet fetch warning: {exc}")
    return pd.DataFrame(), "unavailable"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def build_geo_matrix() -> np.ndarray:
    n = len(SOVEREIGN_REGISTRY)
    w = np.zeros((n, n), dtype=float)
    for i in range(n):
        for j in range(n):
            if i != j:
                d = haversine_km(SOVEREIGN_REGISTRY[i]["lat"], SOVEREIGN_REGISTRY[i]["lon"], SOVEREIGN_REGISTRY[j]["lat"], SOVEREIGN_REGISTRY[j]["lon"])
                same_reg = 1.5 if SOVEREIGN_REGISTRY[i]["region"] == SOVEREIGN_REGISTRY[j]["region"] else 0.6
                w[i, j] = same_reg * math.exp(-d / 2800.0)
        row_s = w[i, :].sum()
        if row_s > 0:
            w[i, :] /= row_s
    return w


def build_bis_creditor_weights(start_year: int, end_year: int, mode: str) -> tuple[pd.DataFrame, str]:
    cache_parquet = DATA_DIR / "bis_creditor_weights.parquet"
    if cache_parquet.exists() and mode != "live":
        df_c = pd.read_parquet(cache_parquet)
        if df_c["year"].min() <= start_year and df_c["year"].max() >= end_year:
            return df_c, "bis_cached"

    zip_path = RAW_DIR / "bis_cbs_bulk.zip"
    status = "bis_cached_zip"
    if (not zip_path.exists() or mode == "live") and mode != "offline":
        try:
            print("[Stage 01] Downloading BIS CBS bulk archive (WS_CBS_PUB)...")
            with requests.get(BIS_CBS_BULK_URL, stream=True, timeout=120) as r:
                r.raise_for_status()
                RAW_DIR.mkdir(parents=True, exist_ok=True)
                with open(zip_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            status = "bis_live"
        except Exception as exc:
            print(f"[Stage 01] BIS bulk download warning: {exc}")

    iso2_to_idx = {s["iso2"]: idx for idx, s in enumerate(SOVEREIGN_REGISTRY)}
    n = len(SOVEREIGN_REGISTRY)
    w_geo = build_geo_matrix()

    claims_by_yr_basis: dict[tuple[int, str], dict[tuple[str, int], float]] = {}
    if zip_path.exists():
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                csv_name = next(nm for nm in zf.namelist() if nm.endswith(".csv"))
                with zf.open(csv_name) as f:
                    header_cols = pd.read_csv(f, nrows=0).columns.tolist()
                rep_col = next(c for c in header_cols if c.startswith("L_REP_CTY"))
                cp_col = next(c for c in header_cols if c.startswith("L_CP_COUNTRY"))
                bank_col = next(c for c in header_cols if c.startswith("CBS_BANK_TYPE"))
                meas_col = next(c for c in header_cols if c.startswith("L_MEASURE"))
                basis_col = next(c for c in header_cols if c.startswith("CBS_BASIS"))
                pos_col = next(c for c in header_cols if c.startswith("L_POSITION"))
                sec_col = next(c for c in header_cols if c.startswith("L_CP_SECTOR"))
                tp_col = next(c for c in header_cols if c.startswith("TIME_PERIOD"))
                val_col = next(c for c in header_cols if c.startswith("OBS_VALUE"))
                use_cols = [rep_col, cp_col, bank_col, meas_col, basis_col, pos_col, sec_col, tp_col, val_col]

                with zf.open(csv_name) as f:
                    for chunk in pd.read_csv(f, usecols=use_cols, chunksize=100000, low_memory=False):
                        chunk["_cp"] = chunk[cp_col].astype(str).str.split(":").str[0].str.strip()
                        chunk = chunk[chunk["_cp"].isin(iso2_to_idx.keys())]
                        if chunk.empty:
                            continue
                        chunk["_tp"] = chunk[tp_col].astype(str)
                        chunk = chunk[chunk["_tp"].str.endswith("-Q4")]
                        if chunk.empty:
                            continue
                        chunk["_meas"] = chunk[meas_col].astype(str).str.split(":").str[0].str.strip()
                        chunk["_pos"] = chunk[pos_col].astype(str).str.split(":").str[0].str.strip()
                        chunk["_sec"] = chunk[sec_col].astype(str).str.split(":").str[0].str.strip()
                        chunk["_rep"] = chunk[rep_col].astype(str).str.split(":").str[0].str.strip()
                        chunk["_basis"] = chunk[basis_col].astype(str).str.split(":").str[0].str.strip()
                        chunk = chunk[
                            (chunk["_meas"] == "S")
                            & (chunk["_pos"].isin(["C", "F"]))
                            & (chunk["_sec"] == "A")
                            & (chunk["_basis"].isin(["U", "F"]))
                            & (~chunk["_rep"].isin(["5A", "5J", "5C"]))
                        ]
                        if chunk.empty:
                            continue
                        chunk["_yr"] = chunk["_tp"].str.slice(0, 4).astype(int)
                        chunk = chunk[(chunk["_yr"] >= start_year) & (chunk["_yr"] <= end_year)]
                        chunk["_val"] = pd.to_numeric(chunk[val_col], errors="coerce")
                        chunk = chunk[chunk["_val"] > 0]
                        for yr, basis, rep, cp, val in zip(chunk["_yr"], chunk["_basis"], chunk["_rep"], chunk["_cp"], chunk["_val"]):
                            d = claims_by_yr_basis.setdefault((int(yr), str(basis)), {})
                            cp_idx = iso2_to_idx[str(cp)]
                            d[(str(rep), cp_idx)] = max(d.get((str(rep), cp_idx), 0.0), float(val))
            if claims_by_yr_basis:
                status = "bis_live"
        except Exception as exc:
            print(f"[Stage 01] BIS ZIP parse warning: {exc}")

    # Build annual common-creditor contagion matrices W_bis[yr]
    rows: list[dict[str, Any]] = []
    last_valid_w: np.ndarray | None = None
    for yr in range(start_year, end_year + 1):
        # Prefer ultimate-risk (U, available 2005+), else immediate-counterparty (F)
        d_claims = claims_by_yr_basis.get((yr, "U")) or claims_by_yr_basis.get((yr, "F"))
        if d_claims:
            creditors = sorted({k[0] for k in d_claims.keys()})
            mat = np.zeros((len(creditors), n), dtype=float)
            c_map = {c: ci for ci, c in enumerate(creditors)}
            for (rep, cp_idx), val in d_claims.items():
                mat[c_map[rep], cp_idx] = val
            # Common-lender balance-sheet contagion:
            # Share of borrower i's claims held by creditor k * Share of creditor k's portfolio in borrower j
            col_sum = np.maximum(1e-9, mat.sum(axis=0, keepdims=True))
            row_sum = np.maximum(1e-9, mat.sum(axis=1, keepdims=True))
            borrower_dep = mat / col_sum        # K x N: how much borrower i depends on creditor k
            creditor_exp = mat / row_sum        # K x N: how exposed creditor k is to borrower j
            w_bis = borrower_dep.T @ creditor_exp  # N x N: spillover to i from distress in j
            np.fill_diagonal(w_bis, 0.0)
            rs = w_bis.sum(axis=1, keepdims=True)
            zero_rows = (rs[:, 0] <= 1e-12)
            w_bis = np.divide(w_bis, np.maximum(1e-12, rs))
            if zero_rows.any():
                w_bis[zero_rows, :] = w_geo[zero_rows, :]
            last_valid_w = w_bis.copy()
        elif last_valid_w is not None:
            w_bis = last_valid_w.copy()
        else:
            w_bis = w_geo.copy()
            status = "bis_geo_fallback"

        for i in range(n):
            iso_i = SOVEREIGN_REGISTRY[i]["iso3"]
            for j in range(n):
                if i != j:
                    rows.append({
                        "year": yr,
                        "iso_to": iso_i,
                        "iso_from": SOVEREIGN_REGISTRY[j]["iso3"],
                        "weight_bis": round(float(w_bis[i, j]), 6),
                        "weight_geo": round(float(w_geo[i, j]), 6),
                    })

    out_df = pd.DataFrame(rows)
    out_df.to_parquet(cache_parquet, index=False)
    return out_df, status


def build_bis_creditor_exposures(mode: str) -> pd.DataFrame:
    """Extract latest Q4 bilateral foreign claims ($M) of major BIS creditor banking systems on the 40 sovereigns."""
    out_path = DATA_DIR / "bis_creditor_exposures.parquet"
    if out_path.exists() and mode != "live":
        return pd.read_parquet(out_path)

    zip_path = RAW_DIR / "bis_cbs_bulk.zip"
    if not zip_path.exists():
        return pd.DataFrame(columns=["creditor_iso2", "creditor_name", "iso3", "year", "claims_usd_mn"])

    creditor_names = {
        "US": "United States", "GB": "United Kingdom", "ES": "Spain", "FR": "France",
        "DE": "Germany", "JP": "Japan", "CH": "Switzerland", "IT": "Italy",
        "NL": "Netherlands", "CA": "Canada", "AU": "Australia", "BE": "Belgium",
        "AT": "Austria", "SE": "Sweden",
    }
    iso2_to_iso3 = {s["iso2"]: s["iso3"] for s in SOVEREIGN_REGISTRY}
    latest_claims: dict[tuple[str, str], tuple[int, float]] = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        csv_name = next(nm for nm in zf.namelist() if nm.endswith(".csv"))
        with zf.open(csv_name) as f:
            hcols = pd.read_csv(f, nrows=0).columns.tolist()
        rep_col = next(c for c in hcols if c.startswith("L_REP_CTY"))
        cp_col = next(c for c in hcols if c.startswith("L_CP_COUNTRY"))
        meas_col = next(c for c in hcols if c.startswith("L_MEASURE"))
        basis_col = next(c for c in hcols if c.startswith("CBS_BASIS"))
        pos_col = next(c for c in hcols if c.startswith("L_POSITION"))
        sec_col = next(c for c in hcols if c.startswith("L_CP_SECTOR"))
        tp_col = next(c for c in hcols if c.startswith("TIME_PERIOD"))
        val_col = next(c for c in hcols if c.startswith("OBS_VALUE"))
        use_cols = [rep_col, cp_col, meas_col, basis_col, pos_col, sec_col, tp_col, val_col]

        with zf.open(csv_name) as f:
            for chunk in pd.read_csv(f, usecols=use_cols, chunksize=100000, low_memory=False):
                chunk["_cp"] = chunk[cp_col].astype(str).str.split(":").str[0].str.strip()
                chunk["_rep"] = chunk[rep_col].astype(str).str.split(":").str[0].str.strip()
                chunk = chunk[chunk["_cp"].isin(iso2_to_iso3.keys()) & chunk["_rep"].isin(creditor_names.keys())]
                if chunk.empty:
                    continue
                chunk["_tp"] = chunk[tp_col].astype(str)
                chunk = chunk[chunk["_tp"].isin(["2023-Q4", "2024-Q4"])]
                if chunk.empty:
                    continue
                chunk["_meas"] = chunk[meas_col].astype(str).str.split(":").str[0].str.strip()
                chunk["_pos"] = chunk[pos_col].astype(str).str.split(":").str[0].str.strip()
                chunk["_sec"] = chunk[sec_col].astype(str).str.split(":").str[0].str.strip()
                chunk["_basis"] = chunk[basis_col].astype(str).str.split(":").str[0].str.strip()
                chunk = chunk[
                    (chunk["_meas"] == "S") & (chunk["_pos"].isin(["C", "F"]))
                    & (chunk["_sec"] == "A") & (chunk["_basis"] == "U")
                ]
                if chunk.empty:
                    continue
                chunk["_yr"] = chunk["_tp"].str.slice(0, 4).astype(int)
                chunk["_val"] = pd.to_numeric(chunk[val_col], errors="coerce")
                chunk = chunk[chunk["_val"] > 0]
                for rep, cp, yr, val in zip(chunk["_rep"], chunk["_cp"], chunk["_yr"], chunk["_val"]):
                    key = (str(rep), iso2_to_iso3[str(cp)])
                    prev = latest_claims.get(key)
                    if prev is None or int(yr) > prev[0] or (int(yr) == prev[0] and float(val) > prev[1]):
                        latest_claims[key] = (int(yr), float(val))

    recs = [
        {"creditor_iso2": rep, "creditor_name": creditor_names[rep], "iso3": iso3, "year": yr, "claims_usd_mn": round(val, 2)}
        for (rep, iso3), (yr, val) in sorted(latest_claims.items())
    ]
    exp_df = pd.DataFrame(recs)
    exp_df.to_parquet(out_path, index=False)
    return exp_df


def interpolate_country_series(series: pd.Series, min_clip: float, max_clip: float, default_val: float) -> pd.Series:
    s = series.astype(float).interpolate(method="linear", limit_direction="both")
    if s.isna().all():
        s = pd.Series(default_val, index=series.index, dtype=float)
    return s.clip(min_clip, max_clip)


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 01: Real Sovereign Macro, Spreads & BIS Network")
    parser.add_argument("--mode", choices=["auto", "live", "offline"], default="auto")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    start_year = int(cfg["start_year"])
    end_year = int(cfg["end_year"])
    isos = {s["iso3"] for s in SOVEREIGN_REGISTRY}
    iso2_to_iso3 = {s["iso2"]: s["iso3"] for s in SOVEREIGN_REGISTRY}
    country_names = {s["iso3"]: s["name"] for s in SOVEREIGN_REGISTRY}

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    wdi_maps: dict[str, dict[tuple[str, int], float]] = {}
    wdi_status: dict[str, str] = {}
    for col, code in WDI_INDICATORS.items():
        wdi_maps[col], wdi_status[col] = fetch_wdi_indicator(code, start_year, end_year, args.mode)

    imf_debt_map, imf_debt_status = fetch_imf_weo_debt(isos, start_year, end_year, args.mode)
    owid_hydro_map, owid_status = fetch_owid_hydro(isos, start_year, end_year, args.mode)
    oecd_yields, us10y_map, oecd_status = fetch_oecd_and_ecb_yields(isos, iso2_to_iso3, start_year, end_year, args.mode)
    damodaran_map, damodaran_status = fetch_damodaran_spreads(country_names, args.mode)
    pink_df, pink_status = fetch_pink_sheet_prices(start_year, end_year, args.mode)
    bis_df, bis_status = build_bis_creditor_weights(start_year, end_year, args.mode)
    bis_exp_df = build_bis_creditor_exposures(args.mode)

    # Optional user-supplied proprietary EMBI/CDS CSV hook
    custom_spreads: dict[tuple[str, int], float] = {}
    custom_path = RAW_DIR / "custom_embi_cds.csv"
    if custom_path.exists():
        cdf = pd.read_csv(custom_path)
        for r in cdf.itertuples():
            custom_spreads[(str(r.iso3), int(r.year))] = float(r.spread_bps)

    # Global macro prices table (US 10Y + Pink Sheet energy prices)
    us10y_fallback = {yr: float(us10y_map.get(yr, np.nan)) for yr in range(start_year, end_year + 1)}
    us10y_s = pd.Series(us10y_fallback).interpolate(method="linear", limit_direction="both").fillna(3.8)
    global_rows = []
    for yr in range(start_year, end_year + 1):
        pr_row = pink_df[pink_df["year"] == yr]
        brent = float(pr_row["brent_usd_bbl"].iloc[0]) if not pr_row.empty else np.nan
        coal = float(pr_row["coal_usd_mt"].iloc[0]) if not pr_row.empty else np.nan
        gas = float(pr_row["natgas_eur_mmbtu"].iloc[0]) if not pr_row.empty else np.nan
        global_rows.append({"year": yr, "us_10y_pct": round(float(us10y_s.loc[yr]), 4), "brent_usd_bbl": brent, "coal_usd_mt": coal, "natgas_eur_mmbtu": gas})
    global_df = pd.DataFrame(global_rows)
    global_df["brent_usd_bbl"] = global_df["brent_usd_bbl"].interpolate(limit_direction="both")
    global_df["coal_usd_mt"] = global_df["coal_usd_mt"].interpolate(limit_direction="both")
    global_df["natgas_eur_mmbtu"] = global_df["natgas_eur_mmbtu"].interpolate(limit_direction="both")
    global_df.to_parquet(DATA_DIR / "global_macro_prices.parquet", index=False)

    # Assemble 40-economy x 30-year panel
    raw_rows: list[dict[str, Any]] = []
    raw_counts = {"debt_imf_or_wdi": 0, "reserves_wdi": 0, "gdp_wdi": 0, "ca_wdi": 0, "hydro_owid_or_wdi": 0, "energy_imp_wdi": 0}
    tier_counts: dict[str, int] = {}

    for sov in SOVEREIGN_REGISTRY:
        iso = sov["iso3"]
        s_rows = []
        for yr in range(start_year, end_year + 1):
            debt_raw = imf_debt_map.get((iso, yr))
            if debt_raw is None:
                debt_raw = wdi_maps["wdi_debt_gdp_pct"].get((iso, yr))
            if debt_raw is not None:
                raw_counts["debt_imf_or_wdi"] += 1

            res_raw = wdi_maps["reserves_months"].get((iso, yr))
            if res_raw is not None:
                raw_counts["reserves_wdi"] += 1

            gdp_raw = wdi_maps["gdp_growth_pct"].get((iso, yr))
            if gdp_raw is not None:
                raw_counts["gdp_wdi"] += 1

            ca_raw = wdi_maps["ca_gdp_pct"].get((iso, yr))
            if ca_raw is not None:
                raw_counts["ca_wdi"] += 1

            hydro_raw = owid_hydro_map.get((iso, yr))
            if hydro_raw is None:
                wh = wdi_maps["wdi_hydro_pct"].get((iso, yr))
                hydro_raw = wh / 100.0 if wh is not None else None
            if hydro_raw is not None:
                raw_counts["hydro_owid_or_wdi"] += 1

            eimp_raw = wdi_maps["net_energy_imp_pct"].get((iso, yr))
            if eimp_raw is not None:
                raw_counts["energy_imp_wdi"] += 1

            lend_raw = wdi_maps["lending_rate_pct"].get((iso, yr))
            ext_debt_raw = wdi_maps["ext_debt_gni_pct"].get((iso, yr))
            y10_raw = oecd_yields.get((iso, yr))

            s_rows.append({
                "iso3": iso,
                "country": sov["name"],
                "region": sov["region"],
                "income_group": sov["group"],
                "lat": float(sov["lat"]),
                "lon": float(sov["lon"]),
                "year": yr,
                "debt_gdp_pct": debt_raw,
                "reserves_months": res_raw,
                "gdp_growth_pct": gdp_raw,
                "ca_gdp_pct": ca_raw,
                "hydro_share": hydro_raw,
                "net_energy_imp_pct": eimp_raw,
                "lending_rate_pct": lend_raw,
                "ext_debt_gni_pct": ext_debt_raw,
                "yield_10y_pct": y10_raw,
            })

        sdf = pd.DataFrame(s_rows)
        # Clean linear gap/boundary interpolation only on missing edge/internal years
        sdf["debt_gdp_pct"] = interpolate_country_series(sdf["debt_gdp_pct"], 5.0, 260.0, 55.0)
        sdf["reserves_months"] = interpolate_country_series(sdf["reserves_months"], 0.4, 30.0, 4.5)
        sdf["gdp_growth_pct"] = interpolate_country_series(sdf["gdp_growth_pct"], -20.0, 20.0, 2.5)
        sdf["ca_gdp_pct"] = interpolate_country_series(sdf["ca_gdp_pct"], -25.0, 25.0, -1.0)
        sdf["hydro_share"] = interpolate_country_series(sdf["hydro_share"], 0.0, 1.0, 0.20)
        sdf["net_energy_imp_pct"] = interpolate_country_series(sdf["net_energy_imp_pct"], -100.0, 99.0, 35.0)
        sdf["fossil_import_share"] = np.clip(sdf["net_energy_imp_pct"] / 100.0, 0.02, 0.98)
        sdf["lending_rate_pct"] = interpolate_country_series(sdf["lending_rate_pct"], 0.5, 65.0, 8.5)
        sdf["ext_debt_gni_pct"] = interpolate_country_series(sdf["ext_debt_gni_pct"], 5.0, 250.0, 45.0)

        # Tiered Real Sovereign Credit Spread Waterfall (bps)
        base_dam = damodaran_map.get(iso, 280.0 if sov["group"] == "EMDE" else 55.0)
        spreads = []
        tiers = []
        for r in sdf.itertuples():
            yr = int(r.year)
            us10 = float(us10y_s.loc[yr])
            if (iso, yr) in custom_spreads:
                sp = custom_spreads[(iso, yr)]
                tr = "tier0_custom_embi_cds"
            elif pd.notna(r.yield_10y_pct):
                sp = max(5.0, (float(r.yield_10y_pct) - us10) * 100.0)
                tr = "tier1_market_10y"
            else:
                # Tier 3: Empirical fundamental-anchored spread using Damodaran sovereign default spread +
                # observed debt/GDP, reserve adequacy, lending-rate differential, and external debt
                rate_diff = np.clip((float(r.lending_rate_pct) - us10) * 24.0, -80.0, 950.0)
                debt_press = max(0.0, (float(r.debt_gdp_pct) - 55.0) * 4.2)
                res_press = max(0.0, (3.5 - float(r.reserves_months)) * 48.0)
                ext_press = max(0.0, (float(r.ext_debt_gni_pct) - 50.0) * 1.8)
                sp = float(np.clip(0.55 * base_dam + 0.35 * rate_diff + debt_press + res_press + ext_press, 15.0, 2500.0))
                tr = "tier3_fundamental_damodaran"
            spreads.append(round(sp, 2))
            tiers.append(tr)
            tier_counts[tr] = tier_counts.get(tr, 0) + 1

        sdf["sovereign_spread_bps"] = spreads
        sdf["spread_source_tier"] = tiers
        sdf["spread_chg_bps"] = sdf["sovereign_spread_bps"].diff().fillna(0.0).round(3)
        sdf["embi_proxy_flag"] = 1 if sov["group"] == "EMDE" else 0
        raw_rows.append(sdf)

    df = pd.concat(raw_rows, ignore_index=True)
    df = df.drop(columns=["net_energy_imp_pct", "lending_rate_pct", "ext_debt_gni_pct", "yield_10y_pct"])

    out_path = DATA_DIR / "sovereign_macro.parquet"
    df.to_parquet(out_path, index=False)

    n_total = len(df)
    provenance = {
        "n_sovereigns": len(SOVEREIGN_REGISTRY),
        "n_rows": n_total,
        "year_range": [start_year, end_year],
        "sources": {
            "imf_weo_debt": imf_debt_status,
            "owid_hydro": owid_status,
            "oecd_ecb_10y": oecd_status,
            "damodaran_spreads": damodaran_status,
            "wb_pink_sheet": pink_status,
            "bis_cbs_network": bis_status,
            "wdi": wdi_status,
        },
        "raw_coverage_counts": raw_counts,
        "raw_coverage_pct": {k: round(100.0 * v / n_total, 2) for k, v in raw_counts.items()},
        "spread_source_tiers": tier_counts,
        "bis_weight_rows": int(len(bis_df)),
    }
    (OUTPUT_DIR / "stage01_provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print(f"[Stage 01] Wrote {n_total:,} rows ({len(SOVEREIGN_REGISTRY)} economies, {start_year}-{end_year}) -> {out_path}")
    print(f"[Stage 01] Raw coverage %: {provenance['raw_coverage_pct']}")
    print(f"[Stage 01] Spread tiers: {tier_counts} | BIS: {bis_status}")


if __name__ == "__main__":
    main()
