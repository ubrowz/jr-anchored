#!/usr/bin/env Rscript
#
# use as: Rscript jrc_dom_threshold.R <predictions.csv> --score COL --label COL
#                 [--sensitivity-at-least L] [--specificity-at-least L]
#                 [--patient COL] [--positive VALUE]... [--lower-is-positive]
#                 [--where COLUMN=VALUE[,VALUE]]... [--confidence C] [--boot B]
#
# Threshold certifier (operating-domain guideline, stage 2): choose a decision
# threshold on CALIBRATION data that carries a guarantee on new cases from the
# same domain.
#
# The usual way to set a threshold, "the score that gives 90 % sensitivity on
# the calibration set", gives a threshold that reaches the target on new data
# well under half the time. The certifier instead allows only as many misses
# among the calibration positives as would still PROVE the limit with the
# exact one-sided Clopper-Pearson rule (the rule of the sample-size
# calculator, jrc_clinical_dx_ss --exact). With the stated confidence, the
# true sensitivity on new exchangeable cases is then at least the limit.
#
#   --sensitivity-at-least L   the highest threshold that still guarantees
#                              sensitivity >= L
#   --specificity-at-least L   the lowest threshold that still guarantees
#                              specificity >= L
#   both                       the range that guarantees both, if there is one
#
# Records of one patient are not independent: the rule counts patients
# (n = min(records, patients) of the class), which allows fewer errors.
#
# Input: one row per case, wide table (CSV, TSV or semicolon-separated) with
# a score column and a reference-label column; --where picks the calibration
# rows from a larger table. This module documents an exception to the
# two-column id,value convention: the domain needs score, label, patient,
# role and subgroup columns together.
#
# Output: a Markdown certificate, printed and written to the output folder as
# <YYYYMMDD_HHMMSS>_jrc_dom_threshold.md (JR_OUT_DIR, default ~/Downloads).
#
# Arguments:
#   --score COL               model score column
#   --label COL               reference-label column
#   --positive VALUE          label value meaning positive (repeatable);
#                             default 1, true, yes, y, pos, positive
#   --lower-is-positive       a LOWER score means positive
#   --patient COL             patient column (records counted once per patient)
#   --where COLUMN=V[,V]      keep only rows where COLUMN is one of the values
#                             (repeatable; all must hold)
#   --confidence C            one-sided confidence, default 0.95
#   --boot B                  patient resamples for the stability range,
#                             default 1000 (0 = skip)
#
# Statistics:
#   allowed errors  f* = largest f with exact upper bound on the error rate
#                   qbeta(C, f+1, n-f) <= 1 - L, n = independent cases
#   sensitivity     threshold = (f*+1)-th lowest positive score
#   specificity     threshold just above the (f*+1)-th highest negative score
#   written value   the shortest number on the safe side of that position that
#                   decides every calibration case the same way, so that the
#                   printed threshold can be frozen as it stands
#   confidence of a nearby threshold with j errors = P(Binom(n, 1-L) > j)
#   stability       5th-95th percentile (type 6) of the certified threshold
#                   over B patient-cluster resamples (fixed seed 0)
#
# References:
#   Clopper CJ, Pearson ES (1934), Biometrika 26:404-413.
#   JR Anchored, Operating-domain guideline for AI in medical devices, stage 2.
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
SCRIPT <- "jrc_dom_threshold"

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

usage <- paste(
  "Usage:",
  "  jrc_dom_threshold <predictions.csv> --score COL --label COL",
  "                    [--sensitivity-at-least L] [--specificity-at-least L]",
  "                    [--patient COL] [--positive VALUE]... [--lower-is-positive]",
  "                    [--where COLUMN=VALUE[,VALUE]]... [--confidence C] [--boot B]",
  "Example:",
  "  jrc_dom_threshold demo_ecg_predictions.csv --score af_score --label af \\",
  "                    --patient patient_id --where role=calibration \\",
  "                    --sensitivity-at-least 0.90 --specificity-at-least 0.90",
  sep = "\n")

args <- commandArgs(trailingOnly = TRUE)
table_path <- NULL; score <- NULL; label <- NULL; patient <- NULL
positive <- character(0); where <- character(0); lower_is_positive <- FALSE
sens_lim <- NA; spec_lim <- NA; confidence <- 0.95; boot <- 1000

i <- 1
while (i <= length(args)) {
  a <- args[i]
  has_val <- i < length(args)
  if (a == "--score" && has_val) { score <- args[i + 1]; i <- i + 2 }
  else if (a == "--label" && has_val) { label <- args[i + 1]; i <- i + 2 }
  else if (a == "--patient" && has_val) { patient <- args[i + 1]; i <- i + 2 }
  else if (a == "--positive" && has_val) { positive <- c(positive, args[i + 1]); i <- i + 2 }
  else if (a == "--where" && has_val) { where <- c(where, args[i + 1]); i <- i + 2 }
  else if (a == "--lower-is-positive") { lower_is_positive <- TRUE; i <- i + 1 }
  else if (a == "--sensitivity-at-least" && has_val) { sens_lim <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--specificity-at-least" && has_val) { spec_lim <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--confidence" && has_val) { confidence <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--boot" && has_val) { boot <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (!grepl("^--", a) && is.null(table_path)) { table_path <- a; i <- i + 1 }
  else dom_stop(paste0("Unknown or incomplete argument: ", a, "\n", usage))
}

if (is.null(table_path)) dom_stop(paste("A predictions table is required.\n", usage))
if (is.null(score) || is.null(label)) dom_stop(paste("--score and --label are required.\n", usage))
if (is.na(sens_lim) && is.na(spec_lim)) {
  dom_stop(paste("Give --sensitivity-at-least and/or --specificity-at-least.\n", usage))
}
for (v in list(list(sens_lim, "--sensitivity-at-least"), list(spec_lim, "--specificity-at-least"))) {
  if (!is.na(v[[1]]) && (v[[1]] <= 0 || v[[1]] >= 1)) {
    dom_stop(paste(v[[2]], "must be strictly between 0 and 1 (e.g. 0.90)."))
  }
}
if (confidence <= 0.5 || confidence >= 1) dom_stop("--confidence must be in (0.5, 1), e.g. 0.95.")
if (boot < 0 || boot != floor(boot)) dom_stop("--boot must be a whole number >= 0.")

data <- dom_read_predictions(table_path, score, label, positive, patient,
                             lower_is_positive, where)
cases <- data$cases

# ---------------------------------------------------------------------------
# The certified threshold, per side
# ---------------------------------------------------------------------------

allowed_cache <- new.env()
allowed_errors <- function(n, limit) {
  if (n == 0) return(-1L)
  key <- paste(n, limit)
  if (is.null(allowed_cache[[key]])) allowed_cache[[key]] <- dom_max_failures(n, 1 - limit, confidence)
  allowed_cache[[key]]
}

# Probability that the true rate is >= limit when the threshold sits at the
# (errors+1)-th case.
confidence_of <- function(errors, n, limit) 1 - stats::pbinom(errors, n, 1 - limit)

cand_rows <- function(allowed, n, limit) {
  point <- floor((1 - limit) * n)
  js <- sort(unique(c(0, point, allowed + (-2:2))))
  js[js >= 0 & js < n]
}

# Oriented threshold from the sorted scores of one class.
side_threshold <- function(sorted, allowed, which) {
  if (allowed < 0 || allowed >= length(sorted)) return(NA_real_)
  x <- sorted[allowed + 1]
  if (which == "sens") x else dom_next_up(x)
}

# The same, as a number that can be written down and typed over without
# changing the decision on any calibration case.
written_threshold <- function(sorted, allowed, which) {
  if (allowed < 0 || allowed >= length(sorted)) return(NA_real_)
  dom_writable_threshold(sorted[allowed + 1], which, cases$score)
}

make_side <- function(which, limit) {
  want_pos <- which == "sens"
  sel <- cases[cases$positive == want_pos, , drop = FALSE]
  sorted <- sort(sel$score, decreasing = !want_pos, method = "radix")
  n_rec <- length(sorted)
  n_pat <- length(unique(sel$patient))
  n_eff <- min(n_rec, n_pat)
  allowed <- allowed_errors(n_eff, limit)
  point <- floor((1 - limit) * n_rec)
  js <- cand_rows(allowed, n_rec, limit)
  cands <- lapply(js, function(j) {
    tags <- c(if (j == allowed) "**certified**", if (j == point) "calibration estimate = limit")
    list(tag = paste(tags, collapse = ", "), j = j,
         t = written_threshold(sorted, j, which), conf = confidence_of(j, n_eff, limit))
  })
  list(which = which, limit = limit, n_records = n_rec, n_patients = n_pat,
       allowed = allowed, threshold = written_threshold(sorted, allowed, which),
       position = side_threshold(sorted, allowed, which),
       needed = dom_zero_miss_minimum(limit, confidence), candidates = cands)
}

# 5th-95th percentile of the certified threshold when patients are resampled.
# A patient drawn twice counts as two patients, as in any cluster bootstrap.
stability <- function(which, limit) {
  want_pos <- which == "sens"
  pats <- unique(cases$patient)
  by <- split(cases$score[cases$positive == want_pos],
              factor(cases$patient[cases$positive == want_pos], levels = pats))
  cnt <- lengths(by)
  P <- length(pats)
  set.seed(0)
  ts <- numeric(0)
  for (b in seq_len(boot)) {
    d <- sample.int(P, P, replace = TRUE)
    sc <- unlist(by[d], use.names = FALSE)
    n_eff <- min(length(sc), sum(cnt[d] > 0))
    allowed <- allowed_errors(n_eff, limit)
    t <- side_threshold(sort(sc, decreasing = !want_pos, method = "radix"), allowed, which)
    if (!is.na(t)) ts <- c(ts, t)
  }
  if (length(ts) < boot / 2) return(NULL)
  q <- stats::quantile(ts, c(0.05, 0.95), type = 6, names = FALSE)
  q
}

sides <- list()
if (!is.na(sens_lim)) sides$sens <- make_side("sens", sens_lim)
if (!is.na(spec_lim)) sides$spec <- make_side("spec", spec_lim)

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

tu <- function(t) dom_to_table_units(data, t)
source_name <- basename(table_path)
n_pos <- sum(cases$positive)
conf_txt <- jr_conf_pct(confidence)
# Rounded down: a candidate just below --confidence must not seem to reach it.
conf_floor <- function(p) if (p > 0.999) ">99.9%" else paste0(jr_round_down(100 * p, 1), "%")

out <- c(
  paste("# Threshold certificate:", source_name), "",
  sprintf("Generated by jrc_dom_threshold v%s (JR Anchored threshold certifier). It chooses a threshold on calibration data so that the claim holds, with the stated confidence, on new cases from the same domain.", SCRIPT_VERSION), "",
  "## Calibration data", "",
  "| Item | Value |", "| --- | --- |",
  paste0("| Records used | ", nrow(cases),
         if (length(data$filters)) paste0(" (", paste(data$filters, collapse = "; "), ")") else "", " |"),
  sprintf("| Patients | %d |", length(unique(cases$patient))),
  sprintf("| Positive / negative records | %d / %d |", n_pos, nrow(cases) - n_pos),
  sprintf("| AUROC (ranking only, no claim) | %s |", dom_p3(dom_auroc(cases$score, cases$positive))),
  sprintf("| Score direction | %s |", if (lower_is_positive) "lower score = positive" else "higher score = positive"),
  sprintf("| Confidence | one-sided %s |", conf_txt), "")
for (why in names(data$skipped)) out <- c(out, sprintf("Left out: %d records (%s).", data$skipped[[why]], why))
notes <- data$notes(c(score, label, patient))
if (length(notes)) out <- c(out, paste("Note:", notes))
if (length(data$skipped) || length(notes)) out <- c(out, "")

names_of <- list(sens = c("sensitivity", "positives", "missed"),
                 spec = c("specificity", "negatives", "flagged"))
cap1 <- function(s) paste0(toupper(substr(s, 1, 1)), substr(s, 2, nchar(s)))

for (s in sides) {
  what <- names_of[[s$which]][1]; cls <- names_of[[s$which]][2]; err <- names_of[[s$which]][3]
  out <- c(out, sprintf("## %s at least %s", cap1(what), dom_g(s$limit)), "")
  if (s$n_patients < s$n_records) {
    out <- c(out, sprintf("The %d calibration %s come from %d patients. Records of one patient are not independent, so the rule counts patients: fewer %s are allowed.",
                          s$n_records, cls, s$n_patients, err), "")
  }
  n_ind <- min(s$n_records, s$n_patients)
  if (is.na(s$threshold)) {
    out <- c(out, sprintf("**No threshold can guarantee this.** Even with no %s %s, %d independent %s prove a %s of at most %.3f. At least %d independent %s are needed before any threshold can carry this guarantee.",
                          cls, err, n_ind, cls, what, dom_lower_bound(n_ind, n_ind, confidence), s$needed, cls), "")
  } else {
    out <- c(out, sprintf("**Certified threshold: %s.** At most %d of %d calibration %s %s. With %s confidence the %s on new cases from the same domain is at least %s.",
                          dom_threshold_text(data, s$threshold), s$allowed, s$n_records, cls, err,
                          conf_txt, what, dom_g(s$limit)), "")
  }
  out <- c(out,
           sprintf("| Rule | %s %s | Threshold | Calibration %s | Confidence that true %s \u2265 %s |",
                   cap1(cls), err, what, what, dom_g(s$limit)),
           "| --- | --- | --- | --- | --- |")
  for (cd in s$candidates) {
    out <- c(out, sprintf("| %s | %d | %s | %.3f | %s |", cd$tag, cd$j, dom_fmt_exact(tu(cd$t)),
                          (s$n_records - cd$j) / s$n_records, conf_floor(cd$conf)))
  }
  out <- c(out, "")
  if (boot > 0 && !is.na(s$threshold)) {
    st <- stability(s$which, s$limit)
    if (!is.null(st)) {
      ab <- sort(c(tu(st[1]), tu(st[2])))
      out <- c(out, sprintf("Stability: when the calibration patients are resampled (%d times), the certified threshold lies between %s and %s in 90 %% of resamples.",
                            as.integer(boot), dom_fmt_t(ab[1]), dom_fmt_t(ab[2])), "")
    }
  }
  if (s$n_records < 3 * s$needed && !is.na(s$threshold)) {
    out <- c(out, sprintf("Few %s: the threshold sits at the score of one case and the next few cases are far apart. Expect it to move when the calibration set changes; more %s make it steadier.",
                          cls, cls), "")
  }
}

out <- c(out, "## Decision", "")
sens <- sides$sens; spec <- sides$spec
chosen <- NA_real_
if (!is.null(sens) && !is.null(spec)) {
  if (is.na(sens$threshold) || is.na(spec$threshold)) {
    out <- c(out, "Both guarantees cannot be given: see above. Collect more calibration cases first.")
  } else if (spec$position <= sens$position) {
    chosen <- sens$threshold
    lohi <- sort(c(tu(spec$threshold), tu(sens$threshold)))
    out <- c(out, sprintf("Thresholds from %s to %s carry both guarantees. Use **%s** to favour specificity, or the other end to favour sensitivity; write the choice in the plan before the validation data are opened.",
                          dom_fmt_exact(lohi[1]), dom_fmt_exact(lohi[2]), dom_threshold_text(data, chosen)))
  } else {
    out <- c(out, sprintf("No threshold carries both guarantees on this calibration set: the threshold needed for sensitivity (%s) gives too many false alarms. Lower one of the limits, improve the model, or narrow the domain.",
                          dom_fmt_exact(tu(sens$threshold))))
  }
} else {
  s <- if (!is.null(sens)) sens else spec
  chosen <- s$threshold
  out <- c(out, if (is.na(chosen)) "No threshold can carry the guarantee: see above."
                else sprintf("Use **%s**.", dom_threshold_text(data, chosen)))
}
out <- c(out, "")
if (!is.na(chosen)) {
  for (which in c("sens", "spec")) {
    r <- dom_rate(cases, chosen, which, confidence, boot = 0)
    if (r$n) {
      out <- c(out, sprintf("At this threshold the calibration %s is %d / %d = %.3f.",
                            names_of[[which]][1], as.integer(r$k), as.integer(r$n), r$est))
    }
  }
  out <- c(out, "")
}
out <- c(out, "## What this certificate does not show", "",
  "- It covers new cases like the calibration cases. On another device, site, operator or population the scores shift and the guarantee does not hold: test that on the validation data with `jrc_dom_subgroups`.",
  "- The calibration cases must not be part of the validation data, and the threshold must be frozen before the validation data are opened.",
  "- The guarantee assumes the calibration cases are independent. Several records of one patient are counted once; cases from one video, session or day may still be alike.",
  "")

# Machine-readable line for the GUI (stage 2 -> stage 4 hand-over).
if (!is.na(chosen)) out <- c(out, sprintf("<!-- jr-dom-threshold: %s -->", dom_fmt_exact(tu(chosen))), "")

path <- dom_write_report(out, SCRIPT)
cat(out, sep = "\n")
jr_say(paste0("\u2705 Report written: ", path))
