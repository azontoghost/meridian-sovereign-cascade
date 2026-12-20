# Meridian Sovereign Cascade (Model #2)

**Compound Physical–Transition Climate Shocks and Cascading Sovereign Debt Stress**

Reproducible polyglot research pipeline (**Python 3.10 + R 4.5.2 + Stata 17 MP + XeLaTeX**) and 5-tab interactive **Sovereign Contagion Workbench** linking IMF WEO fiscal buffers, World Bank WDI reserves and net energy imports, Our World in Data hydropower shares, OECD/ECB/Damodaran sovereign credit spreads, BIS Consolidated Banking Statistics (`WS_CBS_PUB`) bilateral creditor exposures, monthly basin-weighted NASA POWER SPEI-12 drought indices, World Bank Pink Sheet energy price shocks, and NOAA ONI/DMI climate-dipole instruments across 40 economies (30 EMDEs, 10 Advanced Economies; 1995–2024).

## Architecture

1. **Stage 01 — Macro, Spreads & BIS Network (`pipeline/python/01_sovereign_macro.py`):** Ingests IMF WEO gross debt, WDI buffers, OWID hydro shares, tiered sovereign credit spreads (with optional local EMBI/CDS CSV adapter), World Bank Pink Sheet energy prices, and BIS `WS_CBS_PUB` common-creditor contagion matrices.
2. **Stage 02 — Monthly SPEI-12 & ENSO/IOD IVs (`pipeline/python/02_compound_hazards.py`):** Computes monthly Hargreaves PET and SPEI-12/SPI-12 from NASA POWER grids alongside leave-one-out NOAA ONI and DMI shift-share drought instruments.
3. **Stage 03 — Extreme Value Copula & DebtRank (`pipeline/r/03_evt_network_contagion.R`):** Estimates Generalized Pareto tail risk (`extRemes::fevd`) with bootstrap confidence intervals, parametric tail copulas (`copula`), and time-varying Leontief DebtRank spillovers.
4. **Stage 04 — Nonlinear LP, LP-IV & 32-Spec Multiverse (`pipeline/stata/04_sovereign_lp.do`):** Estimates smooth-transition high- vs. low-debt and compound-regime local projections with Driscoll–Kraay standard errors, ENSO/IOD 2SLS LP-IV with placebo leads, and a 32-specification multiverse.
5. **Stage 04b — NGFS / IMF Stress Tests (`pipeline/python/04b_ngfs_stress_tests.py`):** Simulates 2025–2035 sovereign spread trajectories and debt-service savings across NGFS Phase V scenarios and policy relief regimes (IMF RST reserve buffers, CRDC standstills, targeted debt relief).
6. **Stage 05 — Publication Figures & Workbench Bundle (`pipeline/python/05_figures.py`):** Generates 4 main and 2 supplementary 300 DPI figures plus the aggregated workbench JSON bundle.

## Quickstart

```powershell
.\run_pipeline.ps1 -Mode auto
npm install
npm run dev
```

Run the 6-test integrity suite:

```powershell
pytest -v
```

## Author & Citation

- **Corresponding Author:** Samuel Asumadu Sarkodie (`Independent Researcher`)
- **Email:** [asumadusarkodiesamuel@yahoo.com](mailto:asumadusarkodiesamuel@yahoo.com)
- **ORCID:** [https://orcid.org/0000-0001-5035-5983](https://orcid.org/0000-0001-5035-5983)
- **Version:** `2.0.0` (2026-12-20)
