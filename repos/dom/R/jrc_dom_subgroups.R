#!/usr/bin/env Rscript
#
# use as: Rscript jrc_dom_subgroups.R <predictions.csv> --score COL --label COL
#                 --threshold T [--sensitivity-at-least L] [--specificity-at-least L]
#                 [--dim COLUMN[=DIMENSION][:EDGES]]... [--patient COL]
#                 [--positive VALUE]... [--lower-is-positive]
#                 [--where COLUMN=VALUE[,VALUE]]... [--confidence C] [--boot B]
#
# Subgroup report (operating-domain guideline, stage 4): judge ONE frozen
# threshold in every part of the operating domain that the data describe.
#
# For the whole set and for each level of each --dim column the report gives
# sensitivity and specificity with one-sided exact Clopper-Pearson bounds.
# When patients have several records the bounds count independent patients,
# not records, and the lower one is never above the patient-cluster bootstrap
# bound. Verdicts:
#
#   met          the lower bound clears the limit
#   not met      the upper bound is below the limit: shown to be worse
#   not shown    neither: the data cannot decide; with an estimate above the
#                limit the report gives roughly how many cases would decide
#   too few      fewer cases than could prove the limit even with no errors
#
# It flags a THRESHOLD THAT NO LONGER FITS: AUROC holds (within 0.02 of the
# overall AUROC) while sensitivity or specificity falls (by more than 0.10
# against overall, or below the claim while the other rate has 0.05 to
# spare): the model still ranks the cases, but the scores have shifted, as on
# a new device. AUROC is reported, never judged.
#
# Input: one row per case, wide table (CSV, TSV or semicolon-separated);
# --where picks the validation rows. This module documents an exception to
# the two-column id,value convention.
#
# Output: a Markdown report, printed and written to the output folder as
# <YYYYMMDD_HHMMSS>_jrc_dom_subgroups.md (JR_OUT_DIR, default ~/Downloads).
#
# Arguments:
#   --threshold T             the frozen threshold, in the table's score units
#                             (from jrc_dom_threshold)
#   --dim COLUMN[=DIM][:E]    a domain column; DIM one of device, protocol,
#                             operator, population, setting, reference, user;
#                             E = comma-separated band edges for a numeric
#                             column, e.g. age=population:50,70 (repeatable)
#   --boot B                  patient-cluster bootstrap resamples, default
#                             2000 (0 = skip the bootstrap); fixed seed 0
#   other arguments as jrc_dom_threshold
#
# Statistics:
#   exact bounds    lower qbeta(1-C, k, n-k+1), upper qbeta(C, k+1, n-k)
#   several records n is replaced by the independent cases (sum m)^2/sum(m^2)
#   per patient     for m records per patient (the number of patients when all
#                   have equally many), k by the observed rate times that n
#   cluster bound   percentile (type 7) at 1-C of the pooled rate over B
#                   multinomial patient resamples
#   AUROC           Mann-Whitney with mid-ranks
#   cases needed    normal approximation, at least the zero-miss minimum
#
# References:
#   Clopper CJ, Pearson ES (1934), Biometrika 26:404-413.
#   Kish L (1965), Survey Sampling, Wiley (effective sample size).
#   Field CA, Welsh AH (2007), Bootstrapping clustered data, J R Stat Soc B
#   69:369-390.
#   JR Anchored, Operating-domain guideline for AI in medical devices, stage 4.
#
# Author: Joep Rous
# Version: 1.2

# ---------------------------------------------------------------------------
# Validated environment: pinned renv library + shared helpers (bin/)
# ---------------------------------------------------------------------------
if (!nzchar(Sys.getenv("RENV_PATHS_ROOT")) || !nzchar(Sys.getenv("JR_PROJECT_ROOT"))) {
  stop("\u274c RENV_PATHS_ROOT / JR_PROJECT_ROOT not set. Run this script via jrrun or its wrapper.")
}
source(file.path(Sys.getenv("JR_PROJECT_ROOT"), "bin", "jr_helpers.R"))
jr_use_renv_library()
source(file.path(Sys.getenv("JR_PROJECT_ROOT"), "repos", "dom", "R", "lib", "dom_core.R"))

SCRIPT_VERSION <- "1.2"
SCRIPT <- "jrc_dom_subgroups"

SHIFT_AUROC <- 0.02
SHIFT_RATE <- 0.10
MIN_SHIFT_CASES <- 10
MAX_ROWS <- 25

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

usage <- paste(
  "Usage:",
  "  jrc_dom_subgroups <predictions.csv> --score COL --label COL --threshold T",
  "                    [--sensitivity-at-least L] [--specificity-at-least L]",
  "                    [--dim COLUMN[=DIMENSION][:EDGES]]... [--patient COL]",
  "                    [--positive VALUE]... [--lower-is-positive]",
  "                    [--where COLUMN=VALUE[,VALUE]]... [--confidence C] [--boot B]",
  "Example:",
  "  jrc_dom_subgroups demo_ecg_predictions.csv --score af_score --label af \\",
  "                    --patient patient_id --where role=test --threshold 0.6354 \\",
  "                    --sensitivity-at-least 0.90 --specificity-at-least 0.90 \\",
  "                    --dim cart_model=device --dim site=setting --dim age=population:50,70",
  sep = "\n")

args <- commandArgs(trailingOnly = TRUE)
table_path <- NULL; score <- NULL; label <- NULL; patient <- NULL
positive <- character(0); where <- character(0); dim_specs <- character(0)
lower_is_positive <- FALSE; threshold <- NA
sens_lim <- NA; spec_lim <- NA; confidence <- 0.95; boot <- 2000

i <- 1
while (i <= length(args)) {
  a <- args[i]
  has_val <- i < length(args)
  if (a == "--score" && has_val) { score <- args[i + 1]; i <- i + 2 }
  else if (a == "--label" && has_val) { label <- args[i + 1]; i <- i + 2 }
  else if (a == "--patient" && has_val) { patient <- args[i + 1]; i <- i + 2 }
  else if (a == "--positive" && has_val) { positive <- c(positive, args[i + 1]); i <- i + 2 }
  else if (a == "--where" && has_val) { where <- c(where, args[i + 1]); i <- i + 2 }
  else if (a == "--dim" && has_val) { dim_specs <- c(dim_specs, args[i + 1]); i <- i + 2 }
  else if (a == "--lower-is-positive") { lower_is_positive <- TRUE; i <- i + 1 }
  else if (a == "--threshold" && has_val) { threshold <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--sensitivity-at-least" && has_val) { sens_lim <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--specificity-at-least" && has_val) { spec_lim <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--confidence" && has_val) { confidence <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--boot" && has_val) { boot <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (!grepl("^--", a) && is.null(table_path)) { table_path <- a; i <- i + 1 }
  else dom_stop(paste0("Unknown or incomplete argument: ", a, "\n", usage))
}

if (is.null(table_path)) dom_stop(paste("A predictions table is required.\n", usage))
if (is.null(score) || is.null(label)) dom_stop(paste("--score and --label are required.\n", usage))
if (is.na(threshold)) dom_stop(paste("--threshold (the frozen threshold) is required.\n", usage))
for (v in list(list(sens_lim, "--sensitivity-at-least"), list(spec_lim, "--specificity-at-least"))) {
  if (!is.na(v[[1]]) && (v[[1]] <= 0 || v[[1]] >= 1)) {
    dom_stop(paste(v[[2]], "must be strictly between 0 and 1 (e.g. 0.90)."))
  }
}
if (confidence <= 0.5 || confidence >= 1) dom_stop("--confidence must be in (0.5, 1), e.g. 0.95.")
if (boot < 0 || boot != floor(boot)) dom_stop("--boot must be a whole number >= 0.")

dims <- dom_parse_dims(dim_specs)
data <- dom_read_predictions(table_path, score, label, positive, patient,
                             lower_is_positive, where)
for (d in dims) {
  if (!(d$column %in% names(data$rows))) dom_stop(sprintf("--dim column '%s' is not in the table", d$column))
}
cases <- data$cases
t <- if (lower_is_positive) -threshold else threshold
lim_or_null <- function(x) if (is.na(x)) NULL else x
SL <- lim_or_null(sens_lim); PL <- lim_or_null(spec_lim)

zmin_cache <- new.env()
zmin <- function(lim) {
  k <- as.character(lim)
  if (is.null(zmin_cache[[k]])) zmin_cache[[k]] <- dom_zero_miss_minimum(lim, confidence)
  zmin_cache[[k]]
}

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

evaluate <- function(idx, dim, level) {
  cs <- cases[idx, , drop = FALSE]
  list(dim = dim, level = level, n = nrow(cs),
       n_patients = length(unique(cs$patient)),
       sens = dom_rate(cs, t, "sens", confidence, boot),
       spec = dom_rate(cs, t, "spec", confidence, boot),
       auc = dom_auroc(cs$score, cs$positive),
       flagged = sum(cs$score >= t) / nrow(cs))
}

overall <- evaluate(seq_len(nrow(cases)), "all", "all records")
groups <- list()
for (d in dims) {
  v <- dom_dim_value(d, data$rows[[d$column]])
  v[v == ""] <- "(missing)"
  lv <- dom_band_order(unique(v))
  groups[[d$name]] <- lapply(lv, function(l) evaluate(which(v == l), d$name, l))
}

verdict <- function(r, limit) {
  if (r$n == 0) return("no cases")
  if (is.null(limit)) return("\u2013")
  if (r$lower >= limit) return("met")
  if (r$upper < limit) return("**not met**")
  if (r$est <= limit) return("not shown (estimate \u2264 limit)")
  unit <- if (r$n_ind < r$n) " patients" else ""
  if (r$n_ind < zmin(limit)) return(sprintf("too few (< %d%s)", zmin(limit), unit))
  need <- dom_approx_needed(limit, r$est, confidence)
  if (need > 10000) "not shown (estimate just above limit)" else sprintf("not shown (~%d%s needed)", need, unit)
}

judged <- function(g) {
  if (is.null(SL) && is.null(PL)) return(g$n >= 30)
  (!is.null(SL) && g$sens$n_ind >= zmin(SL)) || (!is.null(PL) && g$spec$n_ind >= zmin(PL))
}

# The ranking holds but the threshold does not: the rate that suffers, or NULL.
shifted <- function(g, ref) {
  if (is.na(g$auc) || g$sens$n < MIN_SHIFT_CASES || g$spec$n < MIN_SHIFT_CASES) return(NULL)
  if (!is.null(ref) && !is.na(ref$auc) && g$auc < ref$auc - SHIFT_AUROC) return(NULL)
  if (is.null(ref) && g$auc < 0.9) return(NULL)
  sides <- list(list("sensitivity", g$sens, SL, g$spec, PL, if (!is.null(ref)) ref$sens),
                list("specificity", g$spec, PL, g$sens, SL, if (!is.null(ref)) ref$spec))
  for (s in sides) {
    r <- s[[2]]; lim <- s[[3]]; other <- s[[4]]; olim <- s[[5]]; o <- s[[6]]
    short_of_claim <- !is.null(lim) && r$est < lim && !is.null(olim) && other$lower >= olim + 0.05
    short_of_overall <- !is.null(o) && o$n > 0 && r$est < o$est - SHIFT_RATE
    if (short_of_claim || short_of_overall) return(s[[1]])
  }
  NULL
}

findings <- function() {
  out <- character(0)
  w <- shifted(overall, NULL)
  if (!is.null(w)) {
    other <- if (w == "sensitivity") "specificity" else "sensitivity"
    r <- if (w == "sensitivity") overall$sens else overall$spec
    out <- c(out, sprintf("**All records: the threshold does not fit these data.** The model ranks the cases well (AUROC %.3f) and %s has room to spare, but %s is %.3f. The scores on these data are shifted against the calibration data. Usual cause: the threshold was set on another part of the domain (another device, site or population), or on too few cases. Check the threshold certificate; set a new threshold on calibration data from this domain, then validate again on new data.",
                          overall$auc, other, w, r$est))
  }
  for (dim in names(groups)) {
    gs <- groups[[dim]]
    crit <- list(list(SL, "sensitivity", "positives", "sens"),
                 list(PL, "specificity", "negatives", "spec"))
    for (cr in crit) {
      lim <- cr[[1]]; what <- cr[[2]]; cls <- cr[[3]]; key <- cr[[4]]
      if (is.null(lim)) next
      get <- function(g) g[[key]]
      have <- Filter(function(g) get(g)$n > 0, gs)
      is_bad <- vapply(have, function(g) get(g)$upper < lim, TRUE)
      bad <- have[is_bad]
      zm <- zmin(lim)
      low <- have[!is_bad & vapply(have, function(g) get(g)$n_ind >= zm && get(g)$lower < lim && get(g)$est <= lim, TRUE)]
      few <- have[!is_bad & vapply(have, function(g) get(g)$n_ind < zm, TRUE)]
      if (length(bad) && length(bad) == length(have) && length(have) > 1) {
        out <- c(out, paste0(sprintf("**%s: %s not met in any of its %d levels**: ", dim, what, length(have)),
                             paste(vapply(bad, function(g) sprintf("%s (%.3f)", g$level, get(g)$est), ""), collapse = ", "),
                             ". The shortfall is not in one part of this dimension; it is everywhere."))
      } else if (length(bad)) {
        out <- c(out, paste0(sprintf("**%s: %s not met in %d of %d levels**: ", dim, what, length(bad), length(have)),
                             paste(vapply(bad, function(g) sprintf("%s (%.3f, upper bound %.3f)", g$level, get(g)$est, get(g)$upper), ""), collapse = ", "),
                             ". These are shown to be worse than the limit: exclude them from the intended use, or fix the model for them."))
      }
      if (length(low)) {
        out <- c(out, paste0(sprintf("%s: %s estimate at or below %s in ", dim, what, dom_g(lim)),
                             paste(vapply(low, function(g) sprintf("%s (%d / %d)", g$level, as.integer(get(g)$k), as.integer(get(g)$n)), ""), collapse = ", "),
                             ". Not shown worse, but more cases are unlikely to make the claim."))
      }
      if (length(few)) {
        out <- c(out, paste0(sprintf("%s: %d of %d levels %s fewer than %d %s, so %s \u2265 %s cannot be shown there even with no errors",
                                     dim, length(few), length(have), if (length(few) == 1) "has" else "have", zm,
                                     if (any(vapply(few, function(g) get(g)$n_ind < get(g)$n, TRUE))) paste("patients with", cls) else cls, what, dom_g(lim)),
                             if (length(few) <= 8) paste0(": ", paste(vapply(few, function(g) g$level, ""), collapse = ", ")) else "",
                             ". Claim these only after collecting more cases, or pool them if the plan names the pool."))
      }
    }
    sh <- lapply(gs, function(g) shifted(g, overall))
    has_sh <- !vapply(sh, is.null, TRUE)
    big <- sum(vapply(gs, function(g) g$sens$n >= MIN_SHIFT_CASES && g$spec$n >= MIN_SHIFT_CASES, TRUE))
    if (any(has_sh) && sum(has_sh) < big) {
      items <- vapply(which(has_sh), function(k) {
        g <- gs[[k]]; x <- sh[[k]]
        sprintf("%s (%s %.3f, AUROC %.3f)", g$level, x, (if (x == "sensitivity") g$sens else g$spec)$est, g$auc)
      }, "")
      out <- c(out, paste0(sprintf("%s: the model ranks cases as well as overall, but the threshold fits worse in ", dim),
                           paste(items, collapse = ", "),
                           ". The scores have shifted there. A separate threshold for such a level needs its own calibration and validation data."))
    }
  }
  out
}

# Several records per patient: the bounds count patients.
by_patient <- function(r) r$n > 0 && r$n_ind < r$n

row_of <- function(g, first) {
  cell <- function(r) {
    if (r$n == 0) return(c("\u2013", "\u2013"))
    b <- dom_p3(r$lower)
    if (by_patient(r)) b <- paste0(b, "\u1d47")
    c(sprintf("%d / %d = %.3f", as.integer(r$k), as.integer(r$n), r$est), b)
  }
  s <- cell(g$sens); p <- cell(g$spec)
  sprintf("| %s | %d | %s | %s | %s | %s | %s | %s |", first, g$n_patients, s[1], s[2],
          verdict(g$sens, SL), p[1], p[2], verdict(g$spec, PL))
}

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

n_pos <- sum(cases$positive)
conf_txt <- jr_conf_pct(confidence)
claim <- c(if (!is.null(SL)) paste("sensitivity \u2265", dom_g(SL)),
           if (!is.null(PL)) paste("specificity \u2265", dom_g(PL)))
claim <- if (length(claim)) paste(claim, collapse = " and ") else "none (descriptive)"

out <- c(
  paste("# Subgroup report:", basename(table_path)), "",
  sprintf("Generated by jrc_dom_subgroups v%s (JR Anchored subgroup report). It judges one frozen threshold in every part of the operating domain that the data describe.", SCRIPT_VERSION), "",
  "## Overview", "", "| Item | Value |", "| --- | --- |",
  paste0("| Records | ", nrow(cases),
         if (length(data$filters)) paste0(" (", paste(data$filters, collapse = "; "), ")") else "", " |"),
  sprintf("| Patients | %d (records per patient %.2f) |", length(unique(cases$patient)), dom_records_per_patient(cases)),
  sprintf("| Positive / negative records | %d / %d |", n_pos, nrow(cases) - n_pos),
  sprintf("| Frozen threshold | %s |", dom_threshold_text(data, t)),
  sprintf("| Claim per subgroup | %s, one-sided %s |", claim, conf_txt),
  sprintf("| AUROC, all records (no claim) | %s |", dom_p3(overall$auc)), "")
for (why in names(data$skipped)) out <- c(out, sprintf("Left out: %d records (%s).", data$skipped[[why]], why))
notes <- data$notes(c(score, label, patient, vapply(dims, function(d) d$column, "")))
if (length(notes)) out <- c(out, paste("Note:", notes))
if (length(data$skipped) || length(notes)) out <- c(out, "")

every <- unlist(groups, recursive = FALSE, use.names = FALSE)
is_judged <- vapply(every, judged, TRUE)
judged_ <- every[is_judged]
tally <- integer(0)
for (g in judged_) {
  for (rl in list(list(g$sens, SL), list(g$spec, PL))) {
    if (!is.null(rl[[2]]) && rl[[1]]$n > 0) {
      v <- gsub("^\\*+|\\*+$", "", sub(" \\(.*$", "", verdict(rl[[1]], rl[[2]])))
      tally[v] <- if (is.na(tally[v])) 1L else tally[v] + 1L
    }
  }
}

out <- c(out, "## Summary", "",
         "| Subgroup | Patients | Sensitivity | Lower bound | Verdict | Specificity | Lower bound | Verdict |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |",
         row_of(overall, "**all records**"))
for (g in judged_) out <- c(out, row_of(g, sprintf("%s = %s", g$dim, g$level)))
if (any(!is_judged)) {
  sk <- table(factor(vapply(every[!is_judged], function(g) g$dim, ""), levels = names(groups)))
  sk <- sk[sk > 0]
  out <- c(out, "", paste0("Not in this table, because no criterion has enough cases to be met at all: ",
                           paste(sprintf("%d levels of %s", as.integer(sk), names(sk)), collapse = ", "),
                           ". They are listed under Per dimension."))
}
out <- c(out, "", paste0("Verdicts over the subgroup criteria in this table: ",
                         if (length(tally)) paste(sprintf("%s %d", names(tally), tally), collapse = ", ") else "none", "."))
if (any(vapply(c(list(overall), judged_), function(g) by_patient(g$sens) || by_patient(g$spec), TRUE))) {
  out <- c(out, "Bounds marked \u1d47 count patients, not records, because patients have several records: the exact bound on the number of independent patients, or the patient-cluster bootstrap bound if that is lower. The upper bound behind \"not met\" counts patients too.")
}
out <- c(out, "")

f <- findings()
out <- c(out, "## Findings", "",
         if (length(f)) paste("-", f),
         if (length(f)) "",
         if (!length(dims)) "Subgroups were not tested: no `--dim` was given."
         else if (!length(f)) "No subgroup was shown to be worse and none showed a threshold shift.", "")

if (length(dims) == 0) {
  out <- c(out, "## Per dimension", "",
           "**No subgroups were given** (`--dim`), so only the whole set was judged. A threshold that fits overall can still fail on one device, site or population: run again with the columns that describe the domain.", "")
} else {
  out <- c(out, "## Per dimension", "")
}
for (d in dims) {
  dim_text <- if (!is.na(d$dimension)) sprintf(" \u2014 %s: %s", d$dimension, DOM_DIMENSION_TEXT[[d$dimension]]) else ""
  out <- c(out, sprintf("### %s%s", d$name, dim_text), "",
           "| Level | Records | Positives | Flagged | AUROC (no claim) | Sensitivity | Specificity |",
           "| --- | --- | --- | --- | --- | --- | --- |")
  gs <- groups[[d$name]]
  sizes <- vapply(gs, function(g) g$n, 0)
  keep <- seq_along(gs) %in% head(order(-sizes, method = "radix"), MAX_ROWS)
  for (k in which(keep)) {
    g <- gs[[k]]
    out <- c(out, sprintf("| %s | %d | %d | %s | %s | %s | %s |", g$level, g$n, as.integer(g$sens$n),
                          dom_pct(g$flagged, 1), dom_p3(g$auc), dom_p3(g$sens$est), dom_p3(g$spec$est)))
  }
  if (any(!keep)) {
    rest <- gs[!keep]
    out <- c(out, sprintf("| %d smaller levels | %d | %d | | | | |", length(rest),
                          sum(vapply(rest, function(g) g$n, 0)), sum(vapply(rest, function(g) g$sens$n, 0))))
  }
  if (length(gs) == 1) {
    out <- c(out, "", "Only one level: this dimension does not vary in these data, so they say nothing about the others.")
  }
  out <- c(out, "")
}

m <- sum(tally)
out <- c(out, "## How to read this", "",
  "- A criterion is met only when the lower bound, not the estimate, clears the limit.",
  "- **not met** means the subgroup is shown to be worse than the limit. **not shown** means the data cannot decide; it is not evidence that the subgroup is fine.",
  sprintf("- Each criterion is tested at %s confidence, so a subgroup that is truly worse is rarely called met. The other way round, if each criterion has 80 %% probability of being met, all %d together have about %s: claim only the subgroups the validation plan names, sized with the sample-size calculator, and treat the rest as description.",
          conf_txt, as.integer(m), dom_pct(0.8^max(m, 1))),
  "- Subgroups found here after the data were seen are exploratory. A claim for a subgroup must be in the signed plan before the analysis.",
  "- AUROC says how well the model ranks cases, not how well the frozen threshold works.", "")

path <- dom_write_report(out, SCRIPT)
cat(out, sep = "\n")
jr_say(paste0("\u2705 Report written: ", path))
