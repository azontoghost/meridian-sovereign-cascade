import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_schema_and_real_data_provenance() -> None:
    macro = pd.read_parquet(ROOT / "data" / "sovereign_macro.parquet")
    shocks = pd.read_parquet(ROOT / "data" / "compound_shocks.parquet")
    panel = pd.read_parquet(ROOT / "data" / "sovereign_panel.parquet")

    assert macro["iso3"].nunique() == 40
    assert macro["year"].min() == 1995
    assert macro["year"].max() == 2024
    assert len(macro) == 1200
    assert len(shocks) == 1200
    assert len(panel) == 1200
    assert (macro.drop_duplicates("iso3")["income_group"] == "EMDE").sum() == 30
    assert (macro.drop_duplicates("iso3")["income_group"] == "DM").sum() == 10

    prov1 = json.loads((ROOT / "output" / "stage01_provenance.json").read_text(encoding="utf-8"))
    cov = prov1["raw_coverage_pct"]
    assert cov["debt_imf_or_wdi"] >= 85.0
    assert cov["reserves_wdi"] >= 80.0
    assert cov["gdp_wdi"] >= 95.0
    assert cov["hydro_owid_or_wdi"] >= 85.0
    assert "synthetic" not in json.dumps(prov1).lower()


def test_evt_and_copula_mathematical_invariants() -> None:
    r_sum = json.loads((ROOT / "output" / "r_cascade_summary.json").read_text(encoding="utf-8"))
    gpd = r_sum["gpd"]
    assert gpd["var_95"] < gpd["var_99"] < gpd["es_99"]
    assert gpd["var_99"] > gpd["threshold_u90"]
    assert -0.5 < gpd["xi_shape"] < 0.9
    assert gpd["var_99_ci"][0] <= gpd["var_99"] <= gpd["var_99_ci"][1]
    assert gpd["es_99_ci"][0] <= gpd["es_99"] <= gpd["es_99_ci"][1]

    chi = r_sum["tail_dependence_chi"]
    assert 0.0 <= chi <= 1.0
    assert r_sum["tail_dependence_chi_ci"][0] <= chi <= r_sum["tail_dependence_chi_ci"][1]
    assert len(gpd["threshold_stability"]) == 3


def test_bis_network_and_debtrank_stability() -> None:
    bis = pd.read_parquet(ROOT / "data" / "bis_creditor_weights.parquet")
    assert (bis["weight_bis"] >= 0.0).all()
    assert (bis["iso_to"] != bis["iso_from"]).all()

    r_sum = json.loads((ROOT / "output" / "r_cascade_summary.json").read_text(encoding="utf-8"))
    diag = r_sum["network_diagnostics"]
    assert 0.0 < diag["max_spectral_radius"] < 1.0
    # Verify BIS creditor matrix genuinely differs from naive geographic distance
    assert abs(diag["spearman_bis_vs_geo"]) < 0.95
    assert len(r_sum["bis_top_edges"]) >= 20


def test_nonlinear_lp_iv_and_multiverse_32() -> None:
    lp = pd.read_csv(ROOT / "output" / "tables" / "stata_sovereign_lp.csv")
    assert len(lp) == 20  # 5 horizons x 2 pairs x 2 regimes
    assert not lp[["beta", "se", "ci_lower", "ci_upper"]].isna().any().any()
    assert (lp["ci_lower"] < lp["beta"]).all() and (lp["beta"] < lp["ci_upper"]).all()

    iv = pd.read_csv(ROOT / "output" / "tables" / "stata_lp_iv.csv", na_values=["."])
    assert len(iv) == 22  # 5 OLS + 5 LP-IV + 5 LP-IV high + 5 LP-IV low + 2 placebo leads
    lp_iv_rows = iv[iv["estimator"] == "lp_iv"]
    assert (lp_iv_rows["first_stage_f"] > 5.0).all()
    assert not lp_iv_rows[["beta", "se", "ar_p_value"]].isna().any().any()

    t1 = pd.read_csv(ROOT / "output" / "tables" / "stata_tier1_validation.csv")
    assert len(t1) == 5
    m_val = json.loads((ROOT / "output" / "monthly_tier1_validation.json").read_text(encoding="utf-8"))
    assert m_val["n_countries"] >= 10
    assert len(m_val["horizons"]) == 6

    mv = pd.read_csv(ROOT / "output" / "tables" / "stata_multiverse_32.csv")
    assert len(mv) == 32
    assert mv["spec_id"].nunique() == 32
    assert not mv[["beta", "se", "p_value"]].isna().any().any()


def test_ngfs_counterfactual_dominance() -> None:
    ngfs = json.loads((ROOT / "output" / "ngfs_counterfactuals.json").read_text(encoding="utf-8"))
    assert len(ngfs["scenarios"]) == 4
    for sc in ngfs["scenarios"].values():
        regs = sc["regimes"]
        unmit_peak = regs["unmitigated"]["peak_emde_spread_bps"]
        for pol in ("imf_rst_buffer", "crdc_standstill", "targeted_debt_relief"):
            assert regs[pol]["peak_emde_spread_bps"] <= unmit_peak
            assert regs[pol]["avoided_peak_bps"] >= 0.0
            assert regs[pol].get("avoided_debt_pp", 0.0) >= 0.0
            assert np.isfinite(regs[pol]["fiscal_savings_usd_bn"])
    assert (ROOT / "data" / "bis_creditor_exposures.parquet").exists()


def test_artifacts_latex_timestamps_and_bundle_hygiene() -> None:
    def _reject_nonfinite(const: str) -> None:
        raise ValueError(f"Non-standard JSON constant found in cascade_bundle.json: {const}")

    bundle = json.loads(
        (ROOT / "public" / "data" / "cascade_bundle.json").read_text(encoding="utf-8"),
        parse_constant=_reject_nonfinite,
    )
    ts = bundle["generatedAt"]
    assert not ts.endswith("+00:00Z")
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", ts)

    for tex_name in ("tab_sovereign_main.tex", "tab_lp_iv.tex", "tab_ngfs_counterfactuals.tex", "tab_creditor_losses.tex", "tab_monthly_validation.tex"):
        tex_txt = (ROOT / "output" / "tables" / tex_name).read_text(encoding="utf-8")
        assert "($)" not in tex_txt
        assert "(^+" not in tex_txt
        assert "/ ^2$" not in tex_txt

    expected_figs = [
        "fig01_global_cascade_map",
        "fig02_tail_copula_climatology",
        "fig03_nonlinear_iv_irf",
        "fig04_ngfs_counterfactuals",
        "fig05_doom_loop_creditor_losses",
        "fig06_regional_tier1_mechanism",
        "figS1_multiverse_32",
        "figS2_diagnostics_iv_validation",
    ]
    for stem in expected_figs:
        assert (ROOT / "output" / "figures" / f"{stem}.png").exists()
        assert (ROOT / "output" / "figures" / f"{stem}.pdf").exists()
