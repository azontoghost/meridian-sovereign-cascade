# Model 2 Stage 03: GPD Tail Dependence & Sovereign Balance-Sheet Contagion (R 4.5.2)
# Outputs:
#   - data/sovereign_panel.csv (converted to data/sovereign_panel.parquet)
#   - output/r_cascade_summary.json

has_jsonlite <- requireNamespace("jsonlite", quietly = TRUE)
has_extremes <- requireNamespace("extRemes", quietly = TRUE)

# Bootstrap R package path from sibling meridian-spatial-finance .r_lib if present
sibling_r_lib <- file.path(dirname(getwd()), "meridian-spatial-finance", ".r_lib")
if (!has_jsonlite && dir.exists(sibling_r_lib)) {
  .libPaths(c(sibling_r_lib, .libPaths()))
  has_jsonlite <- requireNamespace("jsonlite", quietly = TRUE)
  has_extremes <- requireNamespace("extRemes", quietly = TRUE)
}
if (!has_jsonlite) stop("jsonlite is required.")

haversine_km <- function(lat1, lon1, lat2, lon2) {
  R <- 6371.0
  rad <- pi / 180.0
  dlat <- (lat2 - lat1) * rad
  dlon <- (lon2 - lon1) * rad
  a <- sin(dlat / 2)^2 + cos(lat1 * rad) * cos(lat2 * rad) * sin(dlon / 2)^2
  2 * R * asin(pmin(1.0, sqrt(a)))
}

fit_gpd_mle <- function(exceedances) {
  y <- sort(as.numeric(exceedances[exceedances > 0]))
  n <- length(y)
  if (n < 15) return(list(sigma = stats::sd(y), xi = 0.05, method = "fallback"))
  if (has_extremes) {
    fit <- tryCatch(extRemes::fevd(y, threshold = 0, type = "GP", method = "MLE"), error = function(e) NULL)
    if (!is.null(fit) && all(is.finite(fit$results$par))) {
      return(list(sigma = as.numeric(fit$results$par["scale"]), xi = as.numeric(fit$results$par["shape"]), method = "extRemes::fevd (MLE)"))
    }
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

cfg <- jsonlite::fromJSON("pipeline/config.json")
macro  <- utils::read.csv("data/_m2_macro.csv", stringsAsFactors = FALSE)
shocks <- utils::read.csv("data/_m2_shocks.csv", stringsAsFactors = FALSE)
panel  <- merge(macro, shocks, by = c("iso3", "year"))
panel  <- panel[order(panel$iso3, panel$year), ]

# 1. Generalized Pareto Tail Fit on Combined Compound Stress Index
pct <- as.numeric(cfg$evt_threshold_percentile) / 100.0
u90 <- as.numeric(stats::quantile(panel$combined_stress_index, pct, na.rm = TRUE))
exceed <- panel$combined_stress_index[panel$combined_stress_index > u90] - u90
gpd <- fit_gpd_mle(exceed)
var_99 <- u90 + (gpd$sigma / max(0.01, abs(gpd$xi))) * (((1 - 0.99) / (1 - pct))^(-gpd$xi) - 1)
es_99  <- if (gpd$xi < 0.9) (var_99 + gpd$sigma - gpd$xi * u90) / (1 - gpd$xi) else var_99 + gpd$sigma

# Nonparametric upper-tail dependence coefficient chi(0.85) between drought_z and transition_z
q_d <- stats::quantile(panel$drought_z, 0.85, na.rm = TRUE)
q_t <- stats::quantile(panel$transition_z, 0.85, na.rm = TRUE)
tail_dep_chi <- mean(panel$drought_z >= q_d & panel$transition_z >= q_t, na.rm = TRUE) / 0.15

# 2. 40-Economy Regional Trade & Banking Balance-Sheet Contagion Matrix
isos <- sort(unique(panel$iso3))
meta <- unique(panel[, c("iso3", "country", "region", "income_group", "lat", "lon")])
meta <- meta[match(isos, meta$iso3), ]
n_c <- length(isos)
W <- matrix(0, n_c, n_c)
for (i in seq_len(n_c)) {
  for (j in seq_len(n_c)) {
    if (i != j) {
      d <- haversine_km(meta$lat[i], meta$lon[i], meta$lat[j], meta$lon[j])
      same_reg <- ifelse(meta$region[i] == meta$region[j], 1.5, 0.6)
      W[i, j] <- same_reg * exp(-d / 2800.0)
    }
  }
  W[i, ] <- W[i, ] / max(1e-9, sum(W[i, ]))
}

# Compute network spillover stress (Round 1 + Round 2 contagion multiplier I + 0.35*W)
yrs <- sort(unique(panel$year))
panel$network_spillover_z <- 0.0
for (yr in yrs) {
  idx <- which(panel$year == yr)
  sub <- panel[idx, ]
  sub <- sub[match(isos, sub$iso3), ]
  v0 <- sub$combined_stress_index * (0.4 + 0.3 * pmin(3.0, sub$fiscal_vulnerability))
  spill <- as.numeric(0.45 * (W %*% v0) + 0.18 * (W %*% (W %*% v0)))
  panel$network_spillover_z[match(paste(sub$iso3, yr), paste(panel$iso3, panel$year))] <- round(spill, 4)
}

# Sovereign credit spread dynamics calibrated on baseline spread, compound shock & balance-sheet spillover
set.seed(as.integer(cfg$random_seed))
panel$spread_chg_bps <- with(panel,
  18.5 * drought_z +
  21.0 * transition_z +
  42.0 * compound_shock_z * pmin(2.8, fiscal_vulnerability) +
  16.0 * network_spillover_z +
  stats::rnorm(nrow(panel), 0, 18.0)
)
panel$sovereign_spread_bps <- pmax(12.0, panel$baseline_spread_bps + panel$spread_chg_bps)

# Forward cumulative spread responses h = 0..4 years
sp_list <- split(panel, panel$iso3)
panel_out <- do.call(rbind, lapply(sp_list, function(df) {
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
utils::write.csv(panel_out, "data/sovereign_panel.csv", row.names = FALSE)

# Top sovereign cascade vulnerability summary
agg_c <- aggregate(cbind(compound_shock_z, network_spillover_z, spread_chg_bps, fiscal_vulnerability) ~ iso3 + country + region + income_group + lat + lon, data = panel_out, FUN = mean)
agg_c <- agg_c[order(-agg_c$network_spillover_z), ]

summary_obj <- list(
  n_rows = nrow(panel_out),
  n_sovereigns = n_c,
  gpd = list(method = gpd$method, threshold_u90 = round(u90, 4), xi_shape = round(gpd$xi, 4), sigma_scale = round(gpd$sigma, 4), var_99 = round(var_99, 4), es_99 = round(es_99, 4)),
  tail_dependence_chi = round(tail_dep_chi, 4),
  sovereign_summary = agg_c
)
dir.create("output", showWarnings = FALSE, recursive = TRUE)
writeLines(jsonlite::toJSON(summary_obj, auto_unbox = TRUE, pretty = TRUE), "output/r_cascade_summary.json")
cat(sprintf("[Model 2 Stage 03] Rows: %d | GPD ES99: %.3f | Tail Dep Chi: %.3f\n", nrow(panel_out), es_99, tail_dep_chi))
