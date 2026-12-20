# Model 2 Stage 03: GPD Tail Dependence, Copula & BIS Balance-Sheet Contagion (R 4.5.2)
# Outputs:
#   - data/sovereign_panel.csv (converted to data/sovereign_panel.parquet)
#   - output/r_cascade_summary.json

if (dir.exists(".r_lib")) {
  .libPaths(c(normalizePath(".r_lib"), .libPaths()))
}

library(jsonlite)
library(extRemes)
library(copula)
library(data.table)

fit_gpd_mle <- function(exceedances) {
  y <- sort(as.numeric(exceedances[exceedances > 0]))
  n <- length(y)
  if (n < 15) return(list(sigma = stats::sd(y), xi = 0.05, method = "fallback"))
  fit <- tryCatch(extRemes::fevd(y, threshold = 0, type = "GP", method = "MLE"), error = function(e) NULL)
  if (!is.null(fit) && all(is.finite(fit$results$par))) {
    return(list(
      sigma = as.numeric(fit$results$par["scale"]),
      xi = as.numeric(fit$results$par["shape"]),
      method = "extRemes::fevd (MLE)"
    ))
  }
  m0 <- mean(y)
  neg_ll <- function(par) {
    sig <- exp(par[1]); xi <- par[2]
    if (abs(xi) < 1e-5) return(n * log(sig) + sum(y) / sig)
    term <- 1 + xi * y / sig
    if (any(term <= 1e-8) || xi <= -0.45 || xi >= 0.90) return(1e12)
    n * log(sig) + (1 + 1 / xi) * sum(log(term))
  }
  opt <- stats::optim(c(log(max(0.05, m0)), 0.05), neg_ll, method = "BFGS")
  list(sigma = as.numeric(exp(opt$par[1])), xi = as.numeric(opt$par[2]), method = "Exact GPD MLE (stats::optim)")
}

calc_var_es <- function(u, sigma, xi, p_u, p_tail) {
  ratio <- (1.0 - p_tail) / (1.0 - p_u)
  if (abs(xi) < 1e-5) {
    var_q <- u + sigma * (-log(ratio))
  } else {
    # Signed xi quantile formula: positive increment above u when xi < 0 and ratio < 1
    var_q <- u + (sigma / xi) * (ratio^(-xi) - 1.0)
  }
  es_q <- if (xi < 0.95) (var_q + sigma - xi * u) / (1.0 - xi) else var_q + sigma
  list(var = as.numeric(var_q), es = as.numeric(es_q))
}

cfg <- jsonlite::fromJSON("pipeline/config.json")
set.seed(as.integer(cfg$random_seed))

macro  <- data.table::fread("data/_m2_macro.csv")
shocks <- data.table::fread("data/_m2_shocks.csv")
bis_dt <- data.table::fread("data/_m2_bis.csv")

panel <- merge(macro, shocks, by = c("iso3", "year"))
data.table::setorder(panel, iso3, year)
panel <- as.data.frame(panel)

# 1. Generalized Pareto Tail Fit + Threshold Stability + Bootstrap CIs
pct <- as.numeric(cfg$evt_threshold_percentile) / 100.0
x_stress <- panel$combined_stress_index
u90 <- as.numeric(stats::quantile(x_stress, pct, na.rm = TRUE))
exceed <- x_stress[x_stress > u90] - u90
gpd <- fit_gpd_mle(exceed)

q95 <- calc_var_es(u90, gpd$sigma, gpd$xi, pct, 0.95)
q99 <- calc_var_es(u90, gpd$sigma, gpd$xi, pct, 0.99)

# Bootstrap 95% CIs (300 replications)
n_boot <- 300
boot_var99 <- numeric(n_boot)
boot_es99  <- numeric(n_boot)
boot_chi   <- numeric(n_boot)
n_obs <- nrow(panel)
for (b in seq_len(n_boot)) {
  ix <- sample.int(n_obs, n_obs, replace = TRUE)
  xb <- x_stress[ix]
  ub <- as.numeric(stats::quantile(xb, pct, na.rm = TRUE))
  exb <- xb[xb > ub] - ub
  gb <- fit_gpd_mle(exb)
  qb <- calc_var_es(ub, gb$sigma, gb$xi, pct, 0.99)
  boot_var99[b] <- qb$var
  boot_es99[b]  <- qb$es

  qd_b <- stats::quantile(panel$drought_z[ix], 0.85, na.rm = TRUE)
  qt_b <- stats::quantile(panel$transition_z[ix], 0.85, na.rm = TRUE)
  boot_chi[b] <- mean(panel$drought_z[ix] >= qd_b & panel$transition_z[ix] >= qt_b, na.rm = TRUE) / 0.15
}

# Threshold stability across 85th, 90th, 95th percentiles
thresh_stability <- lapply(c(0.85, 0.90, 0.95), function(pt) {
  ut <- as.numeric(stats::quantile(x_stress, pt, na.rm = TRUE))
  gt <- fit_gpd_mle(x_stress[x_stress > ut] - ut)
  qt <- calc_var_es(ut, gt$sigma, gt$xi, pt, 0.99)
  list(percentile = pt, threshold = round(ut, 4), xi = round(gt$xi, 4), sigma = round(gt$sigma, 4), var_99 = round(qt$var, 4), es_99 = round(qt$es, 4))
})

# 2. Nonparametric & Parametric Tail Copula on (drought_z, transition_z)
q_d <- stats::quantile(panel$drought_z, 0.85, na.rm = TRUE)
q_t <- stats::quantile(panel$transition_z, 0.85, na.rm = TRUE)
p_joint <- mean(panel$drought_z >= q_d & panel$transition_z >= q_t, na.rm = TRUE)
tail_dep_chi <- p_joint / 0.15
tail_dep_chibar <- (2.0 * log(0.15) / log(max(1e-6, p_joint))) - 1.0

u_mat <- copula::pobs(cbind(panel$drought_z, panel$transition_z))
fit_gumbel  <- tryCatch(copula::fitCopula(copula::gumbelCopula(1.2, dim = 2), u_mat, method = "mpl"), error = function(e) NULL)
fit_clayton <- tryCatch(copula::fitCopula(copula::claytonCopula(0.5, dim = 2), u_mat, method = "mpl"), error = function(e) NULL)
fit_t       <- tryCatch(copula::fitCopula(copula::tCopula(0.1, dim = 2, df = 4), u_mat, method = "mpl"), error = function(e) NULL)

cop_models <- list()
if (!is.null(fit_gumbel)) {
  th <- as.numeric(stats::coef(fit_gumbel)[1])
  cop_models[["gumbel"]] <- list(aic = round(AIC(fit_gumbel), 2), param = round(th, 4), upper_tail_lambda = round(2 - 2^(1 / th), 4))
}
if (!is.null(fit_clayton)) {
  th <- as.numeric(stats::coef(fit_clayton)[1])
  cop_models[["clayton"]] <- list(aic = round(AIC(fit_clayton), 2), param = round(th, 4), upper_tail_lambda = 0.0)
}
if (!is.null(fit_t)) {
  cf <- stats::coef(fit_t)
  lam <- as.numeric(copula::lambda(copula::tCopula(cf[1], dim = 2, df = round(cf[2])))["upper"])
  cop_models[["student_t"]] <- list(aic = round(AIC(fit_t), 2), rho = round(as.numeric(cf[1]), 4), df = round(as.numeric(cf[2]), 2), upper_tail_lambda = round(lam, 4))
}

# 3. Time-Varying BIS Creditor-Overlap & Geographic Balance-Sheet Contagion
isos <- sort(unique(panel$iso3))
n_c <- length(isos)
yrs <- sort(unique(panel$year))
lambda_dr <- 0.55

panel$spillover_r1_z <- 0.0
panel$spillover_r2_z <- 0.0
panel$network_spillover_z <- 0.0
panel$network_spillover_geo_z <- 0.0
max_spec_rad <- 0.0

W_bis_latest <- matrix(0, n_c, n_c)
for (yr in yrs) {
  sub_bis <- bis_dt[bis_dt$year == yr, ]
  W_bis <- matrix(0, n_c, n_c, dimnames = list(isos, isos))
  W_geo <- matrix(0, n_c, n_c, dimnames = list(isos, isos))
  r_idx <- match(sub_bis$iso_to, isos)
  c_idx <- match(sub_bis$iso_from, isos)
  valid <- !is.na(r_idx) & !is.na(c_idx)
  W_bis[cbind(r_idx[valid], c_idx[valid])] <- sub_bis$weight_bis[valid]
  W_geo[cbind(r_idx[valid], c_idx[valid])] <- sub_bis$weight_geo[valid]

  sr <- max(Mod(eigen(lambda_dr * W_bis, only.values = TRUE)$values))
  if (sr > max_spec_rad) max_spec_rad <- sr

  idx <- which(panel$year == yr)
  sub <- panel[idx, ]
  sub <- sub[match(isos, sub$iso3), ]
  v0 <- sub$combined_stress_index * (0.40 + 0.30 * pmin(3.0, sub$fiscal_vulnerability))

  r1 <- as.numeric(0.45 * (W_bis %*% v0))
  r2 <- as.numeric(0.18 * (W_bis %*% (W_bis %*% v0)))
  leontief_bis <- as.numeric(solve(diag(n_c) - lambda_dr * W_bis) %*% v0 - v0)
  leontief_geo <- as.numeric(solve(diag(n_c) - lambda_dr * W_geo) %*% v0 - v0)

  m_pos <- match(paste(sub$iso3, yr), paste(panel$iso3, panel$year))
  panel$spillover_r1_z[m_pos] <- round(r1, 4)
  panel$spillover_r2_z[m_pos] <- round(r2, 4)
  panel$network_spillover_z[m_pos] <- round(leontief_bis, 4)
  panel$network_spillover_geo_z[m_pos] <- round(leontief_geo, 4)

  if (yr == max(yrs)) W_bis_latest <- W_bis
}

# 4. Forward Cumulative Real Spread Responses h = 0..4 Years (NO synthetic DGP!)
sp_list <- split(panel, panel$iso3)
panel_out <- do.call(rbind, lapply(sp_list, function(df) {
  df <- df[order(df$year), ]
  n <- nrow(df)
  sc <- df$spread_chg_bps
  cs <- c(0, cumsum(ifelse(is.na(sc), 0, sc)))
  for (h in 0:4) {
    v <- rep(NA_real_, n)
    if (n > h) {
      ix <- seq_len(n - h)
      v[ix] <- cs[ix + h + 1] - cs[ix]
    }
    df[[paste0("spread_h", h)]] <- round(v, 3)
  }
  df
}))
panel_out$iso_num <- as.integer(factor(panel_out$iso3))
data.table::fwrite(panel_out, "data/sovereign_panel.csv")

# Sovereign summary + top bilateral BIS edges for workbench
agg_c <- aggregate(
  cbind(compound_shock_z, spillover_r1_z, spillover_r2_z, network_spillover_z, network_spillover_geo_z, spread_chg_bps, sovereign_spread_bps, fiscal_vulnerability, debt_gdp_pct, reserves_months) ~ iso3 + country + region + income_group + lat + lon,
  data = panel_out,
  FUN = mean
)
agg_c <- agg_c[order(-agg_c$network_spillover_z), ]
spearman_bis_geo <- stats::cor(agg_c$network_spillover_z, agg_c$network_spillover_geo_z, method = "spearman")

edge_df <- expand.grid(iso_to = isos, iso_from = isos, stringsAsFactors = FALSE)
edge_df$weight <- as.numeric(W_bis_latest)
edge_df <- edge_df[edge_df$iso_to != edge_df$iso_from & edge_df$weight > 0, ]
edge_df <- edge_df[order(-edge_df$weight), ]
top_edges <- utils::head(edge_df, 45)
top_edges$weight <- round(top_edges$weight, 4)

summary_obj <- list(
  n_rows = nrow(panel_out),
  n_sovereigns = n_c,
  gpd = list(
    method = gpd$method,
    threshold_u90 = round(u90, 4),
    xi_shape = round(gpd$xi, 4),
    sigma_scale = round(gpd$sigma, 4),
    var_95 = round(q95$var, 4),
    var_99 = round(q99$var, 4),
    var_99_ci = round(as.numeric(stats::quantile(boot_var99, c(0.025, 0.975), na.rm = TRUE)), 4),
    es_99 = round(q99$es, 4),
    es_99_ci = round(as.numeric(stats::quantile(boot_es99, c(0.025, 0.975), na.rm = TRUE)), 4),
    threshold_stability = thresh_stability
  ),
  tail_dependence_chi = round(tail_dep_chi, 4),
  tail_dependence_chi_ci = round(as.numeric(stats::quantile(boot_chi, c(0.025, 0.975), na.rm = TRUE)), 4),
  tail_dependence_chibar = round(tail_dep_chibar, 4),
  copula_models = cop_models,
  network_diagnostics = list(
    lambda_debtrank = lambda_dr,
    max_spectral_radius = round(max_spec_rad, 4),
    spearman_bis_vs_geo = round(spearman_bis_geo, 4)
  ),
  bis_top_edges = top_edges,
  sovereign_summary = agg_c
)
dir.create("output", showWarnings = FALSE, recursive = TRUE)
writeLines(jsonlite::toJSON(summary_obj, auto_unbox = TRUE, pretty = TRUE), "output/r_cascade_summary.json")
cat(sprintf("[Stage 03] Rows: %d | VaR99: %.3f | ES99: %.3f | Chi: %.3f | MaxSpecRad: %.3f\n",
            nrow(panel_out), q99$var, q99$es, tail_dep_chi, max_spec_rad))
