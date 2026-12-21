* Model 2 Stage 04: State-Dependent Nonlinear LP, ENSO/IOD LP-IV & 32-Spec Multiverse (Stata 17 MP)
clear all
set more off
capture mkdir "output"
capture mkdir "output/tables"
capture mkdir "output/logs"
capture log close _all
log using "output/logs/04_sovereign_lp.log", replace text

* Native Mata Driscoll-Kraay (Bartlett HAC across time scores) on within-FE demeaned variables
mata:
void dk_vcov(string scalar depv, string scalar indepvars, string scalar tvar, string scalar panelvar, string scalar touse, real scalar maxlag) {
    real colvector y, t, id, e, u_t
    real matrix X, XXinv, S, G_j
    real scalar n, k, i, j, T, w
    
    y  = st_data(., depv, touse)
    X  = st_data(., tokens(indepvars), touse)
    t  = st_data(., tvar, touse)
    id = st_data(., panelvar, touse)
    
    // Within-panel demean y and X
    real colvector uid
    uid = uniqrows(id)
    for (i = 1; i <= rows(uid); i++) {
        real colvector sel
        sel = selectindex(id :== uid[i])
        y[sel] = y[sel] :- mean(y[sel])
        X[sel, .] = X[sel, .] :- mean(X[sel, .])
    }
    
    n = rows(X)
    k = cols(X)
    XXinv = invsym(cross(X, X))
    real colvector b
    b = XXinv * cross(X, y)
    e = y - X * b
    
    u_t = uniqrows(t)
    T = rows(u_t)
    real matrix H
    H = J(T, k, 0)
    for (i = 1; i <= T; i++) {
        real colvector selt
        selt = selectindex(t :== u_t[i])
        H[i, .] = colsum(X[selt, .] :* e[selt])
    }
    
    S = cross(H, H)
    for (j = 1; j <= maxlag; j++) {
        if (j >= T) break
        w = 1.0 - j / (maxlag + 1.0)
        G_j = cross(H[(j+1)..T, .], H[1..(T-j), .])
        S = S + w * (G_j + G_j')
    }
    
    real matrix V
    real scalar dof_adj
    dof_adj = n / max((1, n - k - rows(uid)))
    V = XXinv * S * XXinv * dof_adj
    
    st_matrix("r(dk_b)", b')
    st_matrix("r(dk_V)", V)
    st_numscalar("r(dk_N)", n)
    st_numscalar("r(dk_T)", T)
}
end

import delimited using "data/_s4_panel.csv", clear varnames(1)
xtset iso_num year

* Pre-compute lagged macro controls and smooth/hard debt regime weights
gen double l_spread_chg = L.spread_chg_bps
gen double l_debt       = L.debt_gdp_pct
gen double l_reserves   = L.reserves_months
gen double l_gdp_g      = L.gdp_growth_pct
gen double l_stress     = L.combined_stress_index
gen double l2_spread    = L2.spread_chg_bps
gen double f_spread1    = L.spread_chg_bps
gen double f_spread2    = L2.spread_chg_bps

quietly summarize l_debt, detail
local debt_med = r(p50)
gen double debt_weight_smooth = 1.0 / (1.0 + exp(-0.15 * (l_debt - `debt_med')))
gen byte   debt_weight_hard   = (l_debt >= 60.0) if !missing(l_debt)

gen double stress_low_debt  = (1.0 - debt_weight_smooth) * combined_stress_index
gen double stress_high_debt = debt_weight_smooth * combined_stress_index
gen double stress_normal    = (1.0 - compound_regime_flag) * combined_stress_index
gen double stress_compound  = compound_regime_flag * combined_stress_index

* 1. State-Dependent Nonlinear Local Projections (h = 0..4)
file open flp using "output/tables/stata_sovereign_lp.csv", write replace
file write flp "horizon,regime_pair,regime,beta,se,ci_lower,ci_upper,p_value,wald_p,n_obs" _n

forvalues h = 0/4 {
    * Pair A: High- vs Low-Debt Regime (Smooth Transition, Driscoll-Kraay SEs)
    gen byte _touse_a = !missing(spread_h`h', stress_low_debt, stress_high_debt, network_spillover_z, l_spread_chg, l_debt, l_reserves, l_gdp_g)
    mata: dk_vcov("spread_h`h'", "stress_low_debt stress_high_debt network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g", "year", "iso_num", "_touse_a", 3)
    matrix ba = r(dk_b)
    matrix Va = r(dk_V)
    local na = r(dk_N)
    local ta = r(dk_T)
    
    local b_ld = ba[1, 1]
    local s_ld = sqrt(Va[1, 1])
    local b_hd = ba[1, 2]
    local s_hd = sqrt(Va[2, 2])
    local cov_hl = Va[1, 2]
    local se_diff = sqrt(max(1e-9, Va[1,1] + Va[2,2] - 2 * `cov_hl'))
    local wald_debt = 2 * ttail(`ta' - 1, abs((`b_hd' - `b_ld') / `se_diff'))
    
    local p_ld = 2 * ttail(`ta' - 1, abs(`b_ld' / `s_ld'))
    local p_hd = 2 * ttail(`ta' - 1, abs(`b_hd' / `s_hd'))
    file write flp "`h',debt_regime,low_debt,"  %10.4f (`b_ld') "," %10.4f (`s_ld') "," %10.4f (`b_ld'-1.96*`s_ld') "," %10.4f (`b_ld'+1.96*`s_ld') "," %10.6f (`p_ld') "," %10.6f (`wald_debt') "," %8.0f (`na') _n
    file write flp "`h',debt_regime,high_debt," %10.4f (`b_hd') "," %10.4f (`s_hd') "," %10.4f (`b_hd'-1.96*`s_hd') "," %10.4f (`b_hd'+1.96*`s_hd') "," %10.6f (`p_hd') "," %10.6f (`wald_debt') "," %8.0f (`na') _n
    drop _touse_a

    * Pair B: Normal vs Compound Shock Regime (Driscoll-Kraay SEs)
    gen byte _touse_b = !missing(spread_h`h', stress_normal, stress_compound, network_spillover_z, l_spread_chg, l_debt, l_reserves, l_gdp_g)
    mata: dk_vcov("spread_h`h'", "stress_normal stress_compound network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g", "year", "iso_num", "_touse_b", 3)
    matrix bb = r(dk_b)
    matrix Vb = r(dk_V)
    local nb = r(dk_N)
    local tb = r(dk_T)
    
    local b_nm = bb[1, 1]
    local s_nm = sqrt(Vb[1, 1])
    local b_cp = bb[1, 2]
    local s_cp = sqrt(Vb[2, 2])
    local se_diff_b = sqrt(max(1e-9, Vb[1,1] + Vb[2,2] - 2 * Vb[1,2]))
    local wald_comp = 2 * ttail(`tb' - 1, abs((`b_cp' - `b_nm') / `se_diff_b'))
    
    local p_nm = 2 * ttail(`tb' - 1, abs(`b_nm' / `s_nm'))
    local p_cp = 2 * ttail(`tb' - 1, abs(`b_cp' / `s_cp'))
    file write flp "`h',shock_regime,normal,"   %10.4f (`b_nm') "," %10.4f (`s_nm') "," %10.4f (`b_nm'-1.96*`s_nm') "," %10.4f (`b_nm'+1.96*`s_nm') "," %10.6f (`p_nm') "," %10.6f (`wald_comp') "," %8.0f (`nb') _n
    file write flp "`h',shock_regime,compound," %10.4f (`b_cp') "," %10.4f (`s_cp') "," %10.4f (`b_cp'-1.96*`s_cp') "," %10.4f (`b_cp'+1.96*`s_cp') "," %10.6f (`p_cp') "," %10.6f (`wald_comp') "," %8.0f (`nb') _n
    drop _touse_b
}
file close flp

* 2. ENSO / IOD Instrumental Variables Local Projections (LP-IV, h = 0..4 + Placebo Leads h = -2, -1)
file open fiv using "output/tables/stata_lp_iv.csv", write replace
file write fiv "horizon,estimator,beta,se,ci_lower,ci_upper,p_value,first_stage_f,ar_p_value,n_obs" _n

forvalues h = 0/4 {
    * OLS benchmark on drought_z
    quietly regress spread_h`h' drought_z transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    local b_ols = _b[drought_z]
    local s_ols = _se[drought_z]
    local p_ols = 2 * ttail(e(df_r), abs(`b_ols'/`s_ols'))
    file write fiv "`h',ols," %10.4f (`b_ols') "," %10.4f (`s_ols') "," %10.4f (`b_ols'-1.96*`s_ols') "," %10.4f (`b_ols'+1.96*`s_ols') "," %10.6f (`p_ols') ",.,.," %8.0f (e(N)) _n

    * First-stage F-stat for drought_z instrumented by iv_enso_iod_drought
    quietly regress drought_z iv_enso_iod_drought transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    quietly test iv_enso_iod_drought
    local fs_f = r(F)
    
    * Reduced-form Anderson-Rubin weak-IV test
    quietly regress spread_h`h' iv_enso_iod_drought transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    quietly test iv_enso_iod_drought
    local ar_p = r(p)

    * 2SLS LP-IV (Unconditional Drought)
    quietly ivregress 2sls spread_h`h' (drought_z = iv_enso_iod_drought) transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    local b_iv = _b[drought_z]
    local s_iv = _se[drought_z]
    local p_iv = 2 * normal(-abs(`b_iv'/`s_iv'))
    file write fiv "`h',lp_iv," %10.4f (`b_iv') "," %10.4f (`s_iv') "," %10.4f (`b_iv'-1.96*`s_iv') "," %10.4f (`b_iv'+1.96*`s_iv') "," %10.6f (`p_iv') "," %10.3f (`fs_f') "," %10.6f (`ar_p') "," %8.0f (e(N)) _n

    * State-Dependent 2SLS LP-IV (High- vs Low-Debt Regimes)
    gen double _dr_hi = debt_weight_smooth * drought_z
    gen double _dr_lo = (1.0 - debt_weight_smooth) * drought_z
    gen double _iv_hi = debt_weight_smooth * iv_enso_iod_drought
    gen double _iv_lo = (1.0 - debt_weight_smooth) * iv_enso_iod_drought
    quietly ivregress 2sls spread_h`h' (_dr_hi _dr_lo = _iv_hi _iv_lo) transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    local bhi = _b[_dr_hi]
    local shi = _se[_dr_hi]
    local phi = 2 * normal(-abs(`bhi'/`shi'))
    local blo = _b[_dr_lo]
    local slo = _se[_dr_lo]
    local plo = 2 * normal(-abs(`blo'/`slo'))
    file write fiv "`h',lp_iv_high_debt," %10.4f (`bhi') "," %10.4f (`shi') "," %10.4f (`bhi'-1.96*`shi') "," %10.4f (`bhi'+1.96*`shi') "," %10.6f (`phi') "," %10.3f (`fs_f') "," %10.6f (`ar_p') "," %8.0f (e(N)) _n
    file write fiv "`h',lp_iv_low_debt,"  %10.4f (`blo') "," %10.4f (`slo') "," %10.4f (`blo'-1.96*`slo') "," %10.4f (`blo'+1.96*`slo') "," %10.6f (`plo') "," %10.3f (`fs_f') "," %10.6f (`ar_p') "," %8.0f (e(N)) _n
    drop _dr_hi _dr_lo _iv_hi _iv_lo
}

* Placebo pre-trend tests at h = -1 and h = -2
foreach lead in 1 2 {
    local hneg = -`lead'
    quietly regress f_spread`lead' iv_enso_iod_drought transition_z l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
    local b_pl = _b[iv_enso_iod_drought]
    local s_pl = _se[iv_enso_iod_drought]
    local p_pl = 2 * ttail(e(df_r), abs(`b_pl'/`s_pl'))
    file write fiv "`hneg',placebo_rf," %10.4f (`b_pl') "," %10.4f (`s_pl') "," %10.4f (`b_pl'-1.96*`s_pl') "," %10.4f (`b_pl'+1.96*`s_pl') "," %10.6f (`p_pl') ",.,.," %8.0f (e(N)) _n
}
file close fiv

* 2b. Tier-1 Pure Market 10Y Bond Spread Validation (Subsample Check, h = 0..4)
file open ft1 using "output/tables/stata_tier1_validation.csv", write replace
file write ft1 "horizon,beta_high_debt,se_high_debt,p_high_debt,beta_low_debt,se_low_debt,n_obs" _n
forvalues h = 0/4 {
    quietly regress spread_h`h' stress_high_debt stress_low_debt network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num if spread_source_tier == "tier1_market_10y", vce(cluster iso_num)
    local bh1 = _b[stress_high_debt]
    local sh1 = _se[stress_high_debt]
    local ph1 = 2 * ttail(e(df_r), abs(`bh1'/`sh1'))
    local bl1 = _b[stress_low_debt]
    local sl1 = _se[stress_low_debt]
    file write ft1 "`h'," %10.4f (`bh1') "," %10.4f (`sh1') "," %10.6f (`ph1') "," %10.4f (`bl1') "," %10.4f (`sl1') "," %8.0f (e(N)) _n
}
file close ft1

* 3. 32-Specification Multiverse at h = 2 Years (2^5 = 32 Grid)
file open fmv using "output/tables/stata_multiverse_32.csv", write replace
file write fmv "spec_id,drought_metric,debt_regime,network_weight,se_estimator,sample_scope,beta,se,ci_lower,ci_upper,p_value,n_obs" _n

local spec_id = 0
foreach dm in spei12 spi12 {
    foreach dr in smooth hard60 {
        foreach nw in bis_cbs geo_dist {
            foreach se in driscoll_kraay twoway_cluster {
                foreach sm in all_40 emde_only {
                    local spec_id = `spec_id' + 1
                    
                    local dcol = cond("`dm'" == "spei12", "drought_z", "drought_spi_z")
                    local nwcol = cond("`nw'" == "bis_cbs", "network_spillover_z", "network_spillover_geo_z")
                    local dwt = cond("`dr'" == "smooth", "debt_weight_smooth", "debt_weight_hard")
                    
                    gen double _mv_comp = max(0, `dcol') * max(0, transition_z)
                    gen double _mv_idx  = 0.50 * `dcol' + 0.50 * transition_z + 0.65 * _mv_comp
                    gen double _mv_hi   = `dwt' * _mv_idx
                    gen double _mv_lo   = (1.0 - `dwt') * _mv_idx
                    
                    gen byte _mv_use = !missing(spread_h2, _mv_hi, _mv_lo, `nwcol', l_spread_chg, l_debt, l_reserves, l_gdp_g)
                    if "`sm'" == "emde_only" {
                        replace _mv_use = 0 if embi_proxy_flag != 1
                    }
                    
                    if "`se'" == "driscoll_kraay" {
                        mata: dk_vcov("spread_h2", "_mv_hi _mv_lo `nwcol' l_spread_chg l_debt l_reserves l_gdp_g", "year", "iso_num", "_mv_use", 3)
                        matrix bm = r(dk_b)
                        matrix Vm = r(dk_V)
                        local nm = r(dk_N)
                        local tm = r(dk_T)
                        local b_mv = bm[1, 1]
                        local s_mv = sqrt(Vm[1, 1])
                        local p_mv = 2 * ttail(`tm' - 1, abs(`b_mv' / `s_mv'))
                    }
                    else {
                        * Cameron-Gelbach-Miller two-way cluster (country + year)
                        quietly regress spread_h2 _mv_hi _mv_lo `nwcol' l_spread_chg l_debt l_reserves l_gdp_g i.iso_num if _mv_use, vce(cluster iso_num)
                        local b_mv = _b[_mv_hi]
                        local v1 = _se[_mv_hi]^2
                        local nm = e(N)
                        quietly regress spread_h2 _mv_hi _mv_lo `nwcol' l_spread_chg l_debt l_reserves l_gdp_g i.iso_num if _mv_use, vce(cluster year)
                        local v2 = _se[_mv_hi]^2
                        quietly regress spread_h2 _mv_hi _mv_lo `nwcol' l_spread_chg l_debt l_reserves l_gdp_g i.iso_num if _mv_use, robust
                        local v3 = _se[_mv_hi]^2
                        local s_mv = sqrt(max(1e-6, `v1' + `v2' - `v3'))
                        local p_mv = 2 * normal(-abs(`b_mv' / `s_mv'))
                    }
                    
                    file write fmv "`spec_id',`dm',`dr',`nw',`se',`sm'," %10.4f (`b_mv') "," %10.4f (`s_mv') "," %10.4f (`b_mv'-1.96*`s_mv') "," %10.4f (`b_mv'+1.96*`s_mv') "," %10.6f (`p_mv') "," %8.0f (`nm') _n
                    drop _mv_comp _mv_idx _mv_hi _mv_lo _mv_use
                }
            }
        }
    }
}
file close fmv

* 4. Clean LaTeX Booktabs Tables (pass char(36) as separate expression so Stata never expands $macros)
quietly regress spread_h2 drought_z transition_z compound_shock_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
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
file write ftex "\label{tab:sovereign_main}" _n
file write ftex "\begin{tabular}{lc}" _n
file write ftex "\toprule" _n
file write ftex "Regressor & Cumulative 2-Yr Spread " (char(36)) "\Delta" (char(36)) " (bps) \\" _n
file write ftex "\midrule" _n
file write ftex "Hydrological Drought (" (char(36)) "Z" (char(36)) ") & `bd' (`sd') \\" _n
file write ftex "Transition Energy Shock (" (char(36)) "Z" (char(36)) ") & `bt' (`st') \\" _n
file write ftex "Compound Interaction (" (char(36)) "D^+ \times T^+" (char(36)) ") & `bc' (`sc') \\" _n
file write ftex "BIS Balance-Sheet Spillover & `bn' (`sn') \\" _n
file write ftex "\midrule" _n
file write ftex "Country Fixed Effects \& Lagged Macro Controls & Yes \\" _n
file write ftex "Observations / " (char(36)) "R^2" (char(36)) " & `nobs' / `r2' \\" _n
file write ftex "\bottomrule" _n
file write ftex "\end{tabular}" _n
file write ftex "\end{table}" _n
file close ftex

* IV Table at h = 2
quietly regress drought_z iv_enso_iod_drought transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
quietly test iv_enso_iod_drought
local fsf2 : display %6.2f r(F)
quietly regress spread_h2 iv_enso_iod_drought transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
quietly test iv_enso_iod_drought
local arp2 : display %6.4f r(p)
quietly ivregress 2sls spread_h2 (drought_z = iv_enso_iod_drought) transition_z network_spillover_z l_spread_chg l_debt l_reserves l_gdp_g i.iso_num, vce(cluster iso_num)
local biv2 : display %6.2f _b[drought_z]
local siv2 : display %5.2f _se[drought_z]
local niv2 = e(N)

file open ftex2 using "output/tables/tab_lp_iv.tex", write replace
file write ftex2 "\begin{table}[htbp]" _n
file write ftex2 "\centering" _n
file write ftex2 "\caption{ENSO/IOD Instrumental Variable Local Projections at 2-Year Horizon}" _n
file write ftex2 "\label{tab:lp_iv}" _n
file write ftex2 "\begin{tabular}{lc}" _n
file write ftex2 "\toprule" _n
file write ftex2 "Statistic & 2SLS Estimate (bps) \\" _n
file write ftex2 "\midrule" _n
file write ftex2 "Hydrological Drought (" (char(36)) "Z" (char(36)) ", IV) & `biv2' (`siv2') \\" _n
file write ftex2 "First-Stage Effective " (char(36)) "F" (char(36)) "-Statistic & `fsf2' \\" _n
file write ftex2 "Anderson-Rubin Weak-IV " (char(36)) "p" (char(36)) "-Value & `arp2' \\" _n
file write ftex2 "Observations & `niv2' \\" _n
file write ftex2 "\bottomrule" _n
file write ftex2 "\end{tabular}" _n
file write ftex2 "\end{table}" _n
file close ftex2

di "=== Stage 04 Complete | Main N = `nobs' | R2 = `r2' | IV First-Stage F = `fsf2' ==="
log close _all
