* Model 2 Stage 04: State-Dependent Nonlinear Sovereign Debt Local Projections (Stata 17 MP)
clear all
set more off
capture mkdir "output"
capture mkdir "output/tables"
capture mkdir "output/logs"
log using "output/logs/04_sovereign_lp.log", replace text

import delimited using "data/_s4_panel.csv", clear varnames(1)
xtset iso_num year

file open flp using "output/tables/stata_sovereign_lp.csv", write replace
file write flp "horizon,regime,beta,se,ci_lower,ci_upper,p_value,n_obs" _n

forvalues h = 0/4 {
    * Normal-regime linear response (combined_stress_index when compound_regime_flag == 0)
    quietly regress spread_h`h' combined_stress_index debt_gdp_pct reserves_months gdp_growth_pct i.iso_num i.year if compound_regime_flag == 0, vce(cluster iso_num)
    local bn = _b[combined_stress_index]
    local sn = _se[combined_stress_index]
    local pn = 2 * ttail(e(df_r), abs(`bn'/`sn'))
    local ciln = `bn' - 1.96 * `sn'
    local cihn = `bn' + 1.96 * `sn'
    file write flp "`h',normal," %10.4f (`bn') "," %10.4f (`sn') "," %10.4f (`ciln') "," %10.4f (`cihn') "," %10.6f (`pn') "," %10.0f (e(N)) _n

    * Compound-shock regime amplification (interacting with fiscal_vulnerability & spillover)
    quietly regress spread_h`h' combined_stress_index compound_shock_z network_spillover_z debt_gdp_pct reserves_months gdp_growth_pct i.iso_num i.year, vce(cluster iso_num)
    local bc = _b[compound_shock_z]
    local sc = _se[compound_shock_z]
    local pc = 2 * ttail(e(df_r), abs(`bc'/`sc'))
    local cilc = `bc' - 1.96 * `sc'
    local cihc = `bc' + 1.96 * `sc'
    file write flp "`h',compound," %10.4f (`bc') "," %10.4f (`sc') "," %10.4f (`cilc') "," %10.4f (`cihc') "," %10.6f (`pc') "," %10.0f (e(N)) _n
}
file close flp

* Write booktabs summary table at h = 2 years
quietly regress spread_h2 drought_z transition_z compound_shock_z network_spillover_z debt_gdp_pct reserves_months i.iso_num i.year, vce(cluster iso_num)
local bd : display %6.2f _b[drought_z]
local sd : display %5.2f _se[drought_z]
local bt : display %6.2f _b[transition_z]
local st : display %5.2f _se[transition_z]
local bc : display %6.2f _b[compound_shock_z]
local sc : display %5.2f _se[compound_shock_z]
local bn : display %6.2f _b[network_spillover_z]
local sn : display %5.2f _se[network_spillover_z]
local nobs = e(N)
local r2 : display %5.3f e(r2)

file open ftex using "output/tables/tab_sovereign_main.tex", write replace
file write ftex "\begin{table}[htbp]" _n
file write ftex "\centering" _n
file write ftex "\caption{Compound Climate Shocks and 2-Year Sovereign Credit Spreads (bps)}" _n
file write ftex "\begin{tabular}{lc}" _n
file write ftex "\toprule" _n
file write ftex "Regressor & Cumulative 2-Yr Spread $\Delta$ (bps) \\" _n
file write ftex "\midrule" _n
file write ftex "Hydrological Drought ($Z$) & `bd' (`sd') \\" _n
file write ftex "Transition Energy Shock ($Z$) & `bt' (`st') \\" _n
file write ftex "Compound Interaction ($D^+ \times T^+$) & `bc' (`sc') \\" _n
file write ftex "Balance-Sheet Network Spillover & `bn' (`sn') \\" _n
file write ftex "\midrule" _n
file write ftex "Country \& Year Fixed Effects & Yes \\" _n
file write ftex "Observations / $R^2$ & `nobs' / `r2' \\" _n
file write ftex "\bottomrule" _n
file write ftex "\end{tabular}" _n
file write ftex "\end{table}" _n
file close ftex

di "=== Model 2 Stage 04 Complete | N = `nobs' | R2 = `r2' ==="
log close
