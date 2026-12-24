# =============================================================================
# jrc_as_variables.R
# JR Validated Environment — Acceptance Sampling module
#
# Design a variables acceptance sampling plan using the k-method with
# unknown sigma. Compares efficiency against an equivalent attributes plan.
# Saves an OC curve PNG to the output directory
# (JR_OUT_DIR, default ~/Downloads).
#
# Usage: jrc_as_variables <lot_size> <aql> <rql> [--alpha 0.05] [--beta 0.10] [--sides 1]
#
# Arguments:
#   lot_size        Positive integer — lot size N
#   aql             AQL as fraction strictly between 0 and 1
#   rql             RQL as fraction strictly between 0 and 1, must be > aql
#   --alpha <val>   Producer's risk (default 0.05)
#   --beta  <val>   Consumer's risk (default 0.10)
#   --sides <val>   1 (one-sided, default) or 2 (two-sided)
#
# Two-sided plans: Pa is exact for the k-method applied to both limits, and the
# plan keeps both risks however the fraction defective is divided over the two
# limits (all beyond one limit, or spread over both). Up to v1.1 the sides were
# treated as independent with p split equally; the real consumer's risk was
# then above the printed one (known answers check, 2026-12). The ANSI/ASQ Z1.9
# / ISO 3951 two-sided (Form 2 / M-method) procedure is not implemented.
#
# Version: 1.2
# =============================================================================

# ---------------------------------------------------------------------------
# Validate arguments
# ---------------------------------------------------------------------------
args <- commandArgs(trailingOnly = TRUE)
if (length(args) == 0) {
  stop("Usage: jrc_as_variables <lot_size> <aql> <rql> [--alpha 0.05] [--beta 0.10] [--sides 1]")
}

if (length(args) < 3) {
  stop("Usage: jrc_as_variables <lot_size> <aql> <rql> [--alpha 0.05] [--beta 0.10] [--sides 1]")
}

lot_size_raw <- suppressWarnings(as.integer(args[1]))
aql          <- suppressWarnings(as.numeric(args[2]))
rql          <- suppressWarnings(as.numeric(args[3]))

if (is.na(lot_size_raw) || lot_size_raw < 2) {
  stop("lot_size must be a positive integer >= 2.")
}
if (is.na(aql) || aql <= 0 || aql >= 1) {
  stop("aql must be a fraction strictly between 0 and 1.")
}
if (is.na(rql) || rql <= 0 || rql >= 1) {
  stop("rql must be a fraction strictly between 0 and 1.")
}
if (aql >= rql) {
  stop("rql must be strictly greater than aql.")
}

N     <- lot_size_raw
alpha <- 0.05
beta  <- 0.10
sides <- 1L

i <- 4
while (i <= length(args)) {
  if (args[i] == "--alpha" && i < length(args)) {
    alpha <- suppressWarnings(as.numeric(args[i + 1]))
    if (is.na(alpha) || alpha <= 0 || alpha >= 1) stop("--alpha must be between 0 and 1.")
    i <- i + 2
  } else if (args[i] == "--beta" && i < length(args)) {
    beta <- suppressWarnings(as.numeric(args[i + 1]))
    if (is.na(beta) || beta <= 0 || beta >= 1) stop("--beta must be between 0 and 1.")
    i <- i + 2
  } else if (args[i] == "--sides" && i < length(args)) {
    sides <- suppressWarnings(as.integer(args[i + 1]))
    if (is.na(sides) || !(sides %in% c(1L, 2L))) stop("--sides must be 1 or 2.")
    i <- i + 2
  } else {
    # Unknown flags (e.g. typos) are errors, never silently ignored (X-05)
    stop(paste0("Unknown argument, or option without a value: ", args[i]))
  }
}

# ---------------------------------------------------------------------------
# Validated environment: pinned renv library + shared helpers (bin/)
# ---------------------------------------------------------------------------
if (!nzchar(Sys.getenv("RENV_PATHS_ROOT")) || !nzchar(Sys.getenv("JR_PROJECT_ROOT"))) {
  stop("\u274c RENV_PATHS_ROOT / JR_PROJECT_ROOT not set. Run this script via jrrun or its wrapper.")
}
source(file.path(Sys.getenv("JR_PROJECT_ROOT"), "bin", "jr_helpers.R"))
jr_use_renv_library()

SCRIPT_VERSION <- "1.2"   # single source for banner, report and JSON

suppressWarnings(suppressPackageStartupMessages({
  library(ggplot2)
  library(grid)
}))

# ---------------------------------------------------------------------------
# OC function for variables k-method (one-sided)
# ---------------------------------------------------------------------------

pa_var_1sided <- function(n, k, p) {
  ncp <- qnorm(1 - p) * sqrt(n)
  pt(k * sqrt(n), df = n - 1, ncp = ncp, lower.tail = FALSE)
}

# Two-sided k-method, exact: accept when LSL + k s <= x-bar <= USL - k s. In
# units of sigma, with the mean at 0, LSL = -qnorm(1 - p_low) and
# USL = qnorm(1 - p_high). Given s the probability is a normal interval; the
# result is averaged over the distribution of s.
pa_var_2sided <- function(n, k, p_low, p_high) {
  zl <- qnorm(1 - p_low)
  zu <- qnorm(1 - p_high)
  jr_mean_over_s(function(s) {
    pmax(0, pnorm(sqrt(n) * (zu - k * s)) - pnorm(sqrt(n) * (k * s - zl)))
  }, n - 1, s_max = if (k > 0) (zl + zu) / (2 * k) else Inf)
}

# The same total fraction p can lie beyond one limit or be divided over both.
# Lowest and highest Pa over the possible divisions (share beyond the LSL).
SPLITS <- c(0, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5)
pa_range_2sided <- function(n, k, p) {
  range(vapply(SPLITS, function(w) pa_var_2sided(n, k, p * w, p * (1 - w)), numeric(1)))
}

# ---------------------------------------------------------------------------
# Search for variables plan
# ---------------------------------------------------------------------------

k_one_sided <- function(n, aql, alpha) {
  qt(alpha, df = n - 1, ncp = qnorm(1 - aql) * sqrt(n), lower.tail = TRUE) / sqrt(n)
}

find_variables <- function(aql, rql, alpha, beta, sides) {
  for (n in 2L:500L) {
    k <- k_one_sided(n, aql, alpha)
    beta_act <- pa_var_1sided(n, k, rql)
    if (is.na(beta_act) || beta_act > beta) next
    if (sides == 1L) {
      return(list(n = n, k = k, alpha_act = 1 - pa_var_1sided(n, k, aql),
                  beta_act = beta_act))
    }
    # Two-sided: both risks must hold for every division of p over the limits.
    # All of p beyond one limit is the one-sided case, so a two-sided plan
    # never needs fewer units and k is never larger than the one-sided k.
    pa_aql <- function(kk) pa_range_2sided(n, kk, aql)[1]
    if (pa_aql(k) < 1 - alpha - 1e-6) {
      lo <- k - 1
      while (pa_aql(lo) < 1 - alpha) lo <- lo - 1
      k <- uniroot(function(kk) pa_aql(kk) - (1 - alpha), c(lo, k), tol = 1e-7)$root
    }
    beta_act <- pa_range_2sided(n, k, rql)[2]
    if (beta_act <= beta) {
      return(list(n = n, k = k, alpha_act = 1 - pa_aql(k), beta_act = beta_act))
    }
  }
  NULL
}

# ---------------------------------------------------------------------------
# Run searches
# ---------------------------------------------------------------------------

vp <- find_variables(aql, rql, alpha, beta, sides)

if (is.null(vp)) {
  stop("\u274c No variables plan found within n \u2264 500.")
}

sp_attr <- jr_as_find_single(N, aql, rql, alpha, beta)
n_attr  <- if (is.null(sp_attr)) NA_integer_ else sp_attr$n
reduction <- if (!is.na(n_attr)) n_attr - vp$n else NA_integer_
pct_reduction <- if (!is.na(n_attr) && n_attr > 0) 100 * reduction / n_attr else NA_real_

# ---------------------------------------------------------------------------
# OC curve table
# ---------------------------------------------------------------------------

p_grid <- c(0.001, 0.005, 0.010, 0.020, 0.050, 0.100, 0.150, 0.200)
p_grid <- sort(unique(c(p_grid, aql, rql)))
p_grid <- p_grid[p_grid < 1]

# One row per p: lowest and highest Pa (identical for one-sided plans)
oc_range <- function(p) {
  if (sides == 1L) rep(pa_var_1sided(vp$n, vp$k, p), 2)
  else pa_range_2sided(vp$n, vp$k, p)
}
oc_vals <- t(vapply(p_grid, oc_range, numeric(2)))

# ---------------------------------------------------------------------------
# Terminal output
# ---------------------------------------------------------------------------

cat("\n")
cat("=================================================================\n")
cat("  Variables Sampling Plan \u2014 k-method (unknown \u03c3)\n")
cat(sprintf("  Lot size N: %d   AQL: %.3f   RQL: %.3f   Sides: %d\n",
            N, aql, rql, sides))
cat(sprintf("  Producer's risk \u03b1: %.2f   Consumer's risk \u03b2: %.2f\n", alpha, beta))
cat("=================================================================\n\n")
if (sides == 2L) {
  cat("  Two-sided plan: k applies to both limits. Both risks hold for every\n")
  cat("  division of the fraction defective over the two limits.\n")
  cat("  Not the ISO 3951 / Z1.9 M-method.\n\n")
}

cat("--- Variables Plan (k-method) --------------------------------------\n")
cat(sprintf("  Sample size (n):              %d\n", vp$n))
cat(sprintf("  Acceptability constant (k):   %.4f\n", vp$k))
cat("\n")
cat(sprintf("  Achieved producer's risk (\u03b1):  %.4f   [target \u2264 %.3f]\n",
            vp$alpha_act, alpha))
cat(sprintf("  Achieved consumer's risk  (\u03b2):  %.4f   [target \u2264 %.3f]\n",
            vp$beta_act, beta))
cat("\n")

if (!is.na(n_attr)) {
  cat("--- Comparison with Attributes Plan --------------------------------\n")
  cat(sprintf("  Variables plan:   n = %d\n", vp$n))
  cat(sprintf("  Attributes plan:  n = %d\n", n_attr))
  if (reduction > 0) {
    cat(sprintf("  Sample reduction: %d units (%.1f%%)\n\n", reduction, pct_reduction))
    cat("  The variables plan requires fewer samples because it uses the\n")
    cat("  actual measurement values, not just pass/fail, giving more\n")
    cat("  information per unit inspected.\n")
  } else {
    cat("  No sample size reduction for these parameters.\n")
  }
  cat("\n")
}

cat("--- OC Curve -------------------------------------------------------\n")
if (sides == 1L) {
  cat(sprintf("  %-10s %s\n", "p", "Pa"))
  for (j in seq_along(p_grid)) {
    cat(sprintf("  %-10s %.4f\n", sprintf("%.3f", p_grid[j]), oc_vals[j, 1]))
  }
} else {
  cat(sprintf("  %-10s %-12s %s\n", "p", "Pa lowest", "Pa highest"))
  for (j in seq_along(p_grid)) {
    cat(sprintf("  %-10s %-12.4f %.4f\n", sprintf("%.3f", p_grid[j]),
                oc_vals[j, 1], oc_vals[j, 2]))
  }
  cat("  (lowest and highest over all divisions of p over the two limits)\n")
}
cat("=================================================================\n\n")

# ---------------------------------------------------------------------------
# Plot
# ---------------------------------------------------------------------------

COL_CL   <- "#2E5BBA"
BG       <- "#FFFFFF"
GRID_COL <- "#EEEEEE"

theme_jr <- jr_theme(10)

p_dense <- seq(0.001, min(0.5, rql * 3), by = 0.001)
pa_v    <- t(vapply(p_dense, oc_range, numeric(2)))

plot_df <- data.frame(p = p_dense, pa = pa_v[, 1], pa_hi = pa_v[, 2])

p_oc <- ggplot(plot_df, aes(x = p, y = pa)) +
  geom_line(color = COL_CL, linewidth = 1) +
  geom_line(aes(y = pa_hi), color = COL_CL, linewidth = 1) +
  geom_vline(xintercept = aql, linetype = "dashed", color = "#555555", linewidth = 0.6) +
  geom_vline(xintercept = rql, linetype = "dashed", color = "#555555", linewidth = 0.6) +
  annotate("text", x = aql, y = 0.05, label = "AQL", angle = 90,
           vjust = -0.3, size = 3, color = "#555555") +
  annotate("text", x = rql, y = 0.05, label = "RQL", angle = 90,
           vjust = -0.3, size = 3, color = "#555555") +
  labs(
    title = sprintf("OC Curve — Variables Plan (n=%d, k=%.4f, sides=%d)",
                    vp$n, vp$k, sides),
    subtitle = if (sides == 2L) "Lowest and highest Pa over all divisions of p over the two limits" else NULL,
    x = "Fraction Nonconforming (p)",
    y = "Probability of Acceptance (Pa)"
  ) +
  scale_y_continuous(limits = c(0, 1)) +
  theme_jr

# ---------------------------------------------------------------------------
# Save PNG
# ---------------------------------------------------------------------------

datetime_pfx <- format(Sys.time(), "%Y%m%d_%H%M%S")
out_file <- file.path(jr_out_dir(),
                      paste0(datetime_pfx, "_jrc_as_variables.png"))

cat(sprintf("\u2728 Saving plot to: %s\n\n", out_file))

jr_save_titled_png(
  out_file,
  sprintf("Variables Sampling Plan  |  N=%d  AQL=%.3f  RQL=%.3f  Sides=%d  |  n=%d, k=%.4f",
          N, aql, rql, sides, vp$n, vp$k),
  list(p_oc),
  width = 2400,
  height = 1600,
  res = 180
)

cat(sprintf("\u2705 Done. Open %s to view your report.\n", basename(out_file)))
jr_log_output_hashes(c(out_file))
