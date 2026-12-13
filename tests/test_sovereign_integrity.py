from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def test_sovereign_panels_and_outputs() -> None:
    macro = pd.read_parquet(ROOT / "data" / "sovereign_macro.parquet")
    shocks = pd.read_parquet(ROOT / "data" / "compound_shocks.parquet")
    panel = pd.read_parquet(ROOT / "data" / "sovereign_panel.parquet")
    assert macro["iso3"].nunique() == 40
    assert len(macro) == 800
    assert len(shocks) == 800
    assert len(panel) == 800

    r_sum = json.loads((ROOT / "output" / "r_cascade_summary.json").read_text(encoding="utf-8"))
    assert r_sum["n_sovereigns"] == 40
    assert r_sum["tail_dependence_chi"] > 0.0

    lp = pd.read_csv(ROOT / "output" / "tables" / "stata_sovereign_lp.csv")
    assert len(lp) == 10
    assert not lp["beta"].isna().any()

    assert (ROOT / "output" / "figures" / "fig01_sovereign_network.png").exists()
    assert (ROOT / "output" / "figures" / "fig02_compound_irf.png").exists()
    assert (ROOT / "public" / "data" / "cascade_bundle.json").exists()
