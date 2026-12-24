#!/usr/bin/env Rscript
#
# use as: Rscript jrc_dom_check.R <predictions.csv> --check COL
#                 (--correct COL [--correct-value V]... |
#                  --pred COL --label COL |
#                  --score COL --label COL --threshold T [--positive V]... [--lower-is-positive])
#                 (--accept-values V... | --in-domain {low|high} (--cut C | --cut-on COLUMN=VALUE [--pass-share S]))
#                 [--where COLUMN=VALUE[,VALUE]]... [--reference COLUMN=VALUE]
#                 [--error-at-most L] [--dim COLUMN[=DIMENSION][:EDGES]]...
#                 [--patient COL] [--confidence C] [--boot B]
#
# Domain-check evaluator (operating-domain guideline, stage 4): does a
# run-time check (a quality check, an out-of-domain detector, a confidence
# rule) refuse the cases on which the model is WRONG? That a check passes
# 95 % of familiar data shows nothing; it is a safety measure only where it
# refuses the errors, in particular in the parts of the domain where the
# model fails.
#
# Per subgroup the report gives the share passed, the error among passed and
# among refused cases, the share of all errors refused, and with
# --error-at-most whether the error among passed cases stays at most the
# limit (exact one-sided Clopper-Pearson upper bound on the number of
# independent patients, never below the patient-cluster bootstrap bound). It
# flags:
#
#   silent failure          passes >= 80 % of a subgroup, while the error
#                           among passed cases is shown (lower bound)
#                           above 2 x the reference error and above the limit
#   passes the wrong cases  the same, where the check refuses more than 20 %
#   refuses the errors      refuses >= 20 %, refused cases >= 2 x as often
#                           wrong as passed ones (the check works there)
#   refuses for nothing     refuses >= 20 % with refused cases < 1.5 x as
#                           often wrong, or never wrong (costs availability, protects nothing)
#   weak relation           AUROC of the check value for an error < 0.70
#
# and gives a table of stricter and looser cuts (pass shares 100 % .. 50 %).
#
# How to tell an error (exactly one):
#   --correct COL            1/true when the model was right (--correct-value
#                            sets other values meaning right)
#   --pred COL --label COL   an error is pred != label
#   --score COL --label COL --threshold T
#                            an error is (score >= T) != label
#
# The check (one):
#   --accept-values V        values of --check meaning pass (pass/fail check;
#                            repeatable)
#   --in-domain low|high     a numeric check: low values pass (a distance) or
#                            high values pass (a confidence), with the frozen
#                            --cut C, or --cut-on COLUMN=VALUE[,VALUE] to set
#                            the cut so that --pass-share (default 0.95) of
#                            those rows pass
#   A missing check value counts as refused.
#
# Input: one row per case, wide table (CSV, TSV or semicolon-separated); a
# documented exception to the two-column id,value convention.
#
# Output: a Markdown report, printed and written to the output folder as
# <YYYYMMDD_HHMMSS>_jrc_dom_check.md (JR_OUT_DIR, default ~/Downloads).
#
# References:
#   Clopper CJ, Pearson ES (1934), Biometrika 26:404-413.
#   JR Anchored, Operating-domain guideline for AI in medical devices, stage 4.
#
# Deviation from the prototype (jr_domain/domaincheck.py): when nothing in a
# subgroup passes and the subgroup is flagged "refuses for nothing", the
# prototype stops with a TypeError formatting the empty passed rate; this
# script prints "\u2013" for it (TC-DOM-CHK-010).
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
SCRIPT <- "jrc_dom_check"

SILENT_PASS <- 0.80
SILENT_FACTOR <- 2.0
REFUSE_SHARE <- 0.20
CATCH_FACTOR <- 2.0
NOTHING_FACTOR <- 1.5
MIN_CASES <- 10
WEAK_AUROC <- 0.70
MAX_ROWS <- 25
PASS_SHARES <- c(1.0, 0.99, 0.95, 0.90, 0.80, 0.70, 0.60, 0.50)

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

usage <- paste(
  "Usage:",
  "  jrc_dom_check <predictions.csv> --check COL",
  "      (--correct COL | --pred COL --label COL | --score COL --label COL --threshold T)",
  "      (--accept-values V... | --in-domain {low|high} (--cut C | --cut-on COLUMN=VALUE [--pass-share S]))",
  "      [--where COLUMN=VALUE[,VALUE]]... [--reference COLUMN=VALUE] [--error-at-most L]",
  "      [--dim COLUMN[=DIMENSION][:EDGES]]... [--patient COL] [--confidence C] [--boot B]",
  "Example:",
  "  jrc_dom_check demo_ecg_predictions.csv --score af_score --label af --threshold 0.6354 \\",
  "      --check domain_distance --in-domain low --cut-on role=calibration --pass-share 0.95 \\",
  "      --where role=test --error-at-most 0.10 --patient patient_id \\",
  "      --dim cart_model=device --dim site=setting",
  sep = "\n")

args <- commandArgs(trailingOnly = TRUE)
a <- list(table = NULL, correct = NULL, correct_value = character(0), pred = NULL,
          score = NULL, label = NULL, threshold = NA, positive = character(0),
          lower_is_positive = FALSE, check = NULL, accept_values = character(0),
          in_domain = NULL, cut = NA, cut_on = NULL, pass_share = 0.95,
          patient = NULL, where = character(0), reference = NULL,
          error_at_most = NA, dim = character(0), confidence = 0.95, boot = 2000)
text_flags <- c("--correct" = "correct", "--pred" = "pred", "--score" = "score",
                "--label" = "label", "--check" = "check", "--in-domain" = "in_domain",
                "--cut-on" = "cut_on", "--patient" = "patient", "--reference" = "reference")
multi_flags <- c("--correct-value" = "correct_value", "--positive" = "positive",
                 "--accept-values" = "accept_values", "--where" = "where", "--dim" = "dim")
num_flags <- c("--threshold" = "threshold", "--cut" = "cut", "--pass-share" = "pass_share",
               "--error-at-most" = "error_at_most", "--confidence" = "confidence", "--boot" = "boot")

i <- 1
while (i <= length(args)) {
  f <- args[i]
  has_val <- i < length(args)
  if (f %in% names(text_flags) && has_val) { a[[text_flags[[f]]]] <- args[i + 1]; i <- i + 2 }
  else if (f %in% names(multi_flags) && has_val) {
    k <- multi_flags[[f]]; a[[k]] <- c(a[[k]], args[i + 1]); i <- i + 2
  }
  else if (f %in% names(num_flags) && has_val) { a[[num_flags[[f]]]] <- dom_num_flag(args[i + 1], f); i <- i + 2 }
  else if (f == "--lower-is-positive") { a$lower_is_positive <- TRUE; i <- i + 1 }
  else if (!grepl("^--", f) && is.null(a$table)) { a$table <- f; i <- i + 1 }
  else dom_stop(paste0("Unknown or incomplete argument: ", f, "\n", usage))
}

if (is.null(a$table)) dom_stop(paste("A predictions table is required.\n", usage))
if (is.null(a$check)) dom_stop(paste("--check (the check's column) is required.\n", usage))
if (sum(!vapply(list(a$correct, a$pred, a$score), is.null, TRUE)) != 1) {
  dom_stop("give exactly one of --correct, --pred (with --label) or --score (with --label and --threshold)")
}
if (!is.null(a$score) && (is.null(a$label) || is.na(a$threshold))) dom_stop("--score needs --label and --threshold")
if (!is.null(a$pred) && is.null(a$label)) dom_stop("--pred needs --label")
if (!length(a$accept_values) && is.na(a$cut) && is.null(a$cut_on)) {
  dom_stop("give --cut, --cut-on or --accept-values")
}
if (!is.null(a$in_domain) && !(a$in_domain %in% c("low", "high"))) dom_stop("--in-domain must be low or high")
if (!is.na(a$error_at_most) && (a$error_at_most <= 0 || a$error_at_most >= 1)) {
  dom_stop("--error-at-most must be strictly between 0 and 1 (e.g. 0.10).")
}
if (a$pass_share <= 0 || a$pass_share > 1) dom_stop("--pass-share must be in (0, 1], e.g. 0.95.")
if (a$confidence <= 0.5 || a$confidence >= 1) dom_stop("--confidence must be in (0.5, 1), e.g. 0.95.")
if (a$boot < 0 || a$boot != floor(a$boot)) dom_stop("--boot must be a whole number >= 0.")
confidence <- a$confidence; boot <- a$boot
LIM <- if (is.na(a$error_at_most)) NULL else a$error_at_most

# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

rows <- dom_read_table(a$table, c(
  dom_named_values(c(a$where, a$cut_on, a$reference)),
  stats::setNames(list(a$accept_values), a$check),
  if (!is.null(a$correct)) stats::setNames(list(a$correct_value), a$correct),
  if (!is.null(a$label)) stats::setNames(list(a$positive), a$label)))
cols <- names(rows)
if (!(a$check %in% cols)) {
  dom_stop(sprintf("--check column '%s' is not in the table; columns are: %s", a$check, paste(cols, collapse = ", ")))
}
need <- function(...) {
  for (c in c(...)) {
    if (!(c %in% cols)) dom_stop(sprintf("column '%s' is not in the table; columns are: %s", c, paste(cols, collapse = ", ")))
  }
}

need(a$patient)

# Number or NA (prototype number(): NaN counts as missing).
num_or_na <- function(v) {
  x <- suppressWarnings(as.numeric(v))
  x[is.nan(x)] <- NA
  x
}

# Error per row: TRUE / FALSE / NA (cannot tell).
yes_note <- function(use) NULL
if (!is.null(a$correct)) {
  need(a$correct)
  v <- rows[[a$correct]]
  yes <- dom_is_yes(v, a$correct_value, a$correct, "--correct-value")
  yes_note <- function(use) if (length(a$correct_value)) dom_other_note(v[use], yes[use], a$correct, "wrong")
  err <- ifelse(v == "", NA, !yes)
} else if (!is.null(a$pred)) {
  need(a$pred, a$label)
  p <- rows[[a$pred]]; l <- rows[[a$label]]
  err <- ifelse(p == "" | l == "", NA, dom_normalise(p) != dom_normalise(l))
} else {
  need(a$score, a$label)
  s <- num_or_na(rows[[a$score]]); l <- rows[[a$label]]
  flagged <- if (a$lower_is_positive) s <= a$threshold else s >= a$threshold
  yes <- dom_is_yes(l, a$positive, a$label, "--positive")
  yes_note <- function(use) if (length(a$positive)) dom_other_note(l[use], yes[use], a$label, "negative")
  err <- ifelse(is.na(s) | l == "", NA, flagged != yes)
}

keep <- dom_filter_rows(rows, a$where, "--where")
if (length(a$accept_values)) {
  ok <- dom_normalise(a$accept_values)
  rule <- list(text = sprintf("passes if %s is one of %s", a$check, paste(a$accept_values, collapse = ", ")),
               basis = "given", numeric = FALSE)
  value <- rep(NA_real_, nrow(rows))
  accepted <- dom_normalise(rows[[a$check]]) %in% ok
} else {
  if (is.null(a$in_domain)) {
    dom_stop("a numeric check needs --in-domain low (e.g. a distance) or high (e.g. a confidence)")
  }
  low <- a$in_domain == "low"
  x <- num_or_na(rows[[a$check]])
  # Text is not a refusal: it would give a report on a check that was not read.
  all_numbers <- function(use) {
    v <- rows[[a$check]][use & is.na(x) & rows[[a$check]] != ""]
    if (length(v)) {
      dom_stop(sprintf("--check column '%s' has text where a number is expected in %d record(s): %s. Write numbers with a decimal point, leave the cell empty when the check gave no value, or use --accept-values.",
                       a$check, length(v), dom_list_values(v)))
    }
  }
  all_numbers(keep)
  if (!is.na(a$cut)) {
    cut <- a$cut; basis <- "given"
  } else {
    sel <- dom_filter_rows(rows, a$cut_on, "--cut-on")
    all_numbers(sel)
    vals <- sort(x[sel & !is.na(x)], method = "radix")
    if (!length(vals)) dom_stop(sprintf("--cut-on %s: no rows with a numeric '%s'", a$cut_on, a$check))
    k <- max(0, ceiling(a$pass_share * length(vals)) - 1)
    cut <- if (low) vals[k + 1] else vals[length(vals) - k]
    basis <- sprintf("%s of the %d rows with %s pass", dom_pct(a$pass_share), length(vals), a$cut_on)
  }
  rule <- list(text = sprintf("passes if %s %s %s", a$check, if (low) "<=" else ">=", dom_fmt_exact(cut)),
               basis = basis, numeric = TRUE)
  value <- if (low) x else -x                # oriented: higher = further from the domain
  accepted <- !is.na(value) & value <= (if (low) cut else -cut)
}

filters <- dom_parse_where(a$where)
skipped <- integer(0)                         # first-occurrence order, as the prototype
note_skip <- function(why) skipped[why] <<- if (is.na(skipped[why])) 1L else skipped[why] + 1L
use <- rep(FALSE, nrow(rows))
for (r in which(keep)) {
  if (is.na(err[r])) { note_skip("correctness unknown"); next }
  if (rows[[a$check]][r] == "") note_skip("check value missing (counted as refused)")
  use[r] <- TRUE
}
if (!any(use)) dom_stop("no records left after reading and filtering")
pid <- if (!is.null(a$patient)) dom_patient_ids(rows[[a$patient]], a$patient, use) else paste0("#row", seq_len(nrow(rows)) - 1L)
idx_all <- which(use)
items <- data.frame(error = err[idx_all], value = value[idx_all], accepted = accepted[idx_all],
                    patient = pid[idx_all], stringsAsFactors = FALSE)
item_rows <- rows[idx_all, , drop = FALSE]
filt_txt <- vapply(filters, function(f) sprintf("%s in {%s}", f$col, dom_join_values(f$vals)), "")

dims <- dom_parse_dims(a$dim)
for (d in dims) {
  if (!(d$column %in% cols)) dom_stop(sprintf("--dim column '%s' is not in the table", d$column))
}

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

evaluate <- function(name, idx) {
  it <- items[idx, , drop = FALSE]
  acc <- it[it$accepted, , drop = FALSE]
  ref <- it[!it$accepted, , drop = FALSE]
  hv <- !is.na(it$value)
  auc <- if (any(hv)) dom_auroc(it$value[hv], it$error[hv]) else NA_real_
  all_ <- dom_error_rate(it$error, it$patient, confidence, boot)
  passed <- dom_error_rate(acc$error, acc$patient, confidence, boot)
  refused <- dom_error_rate(ref$error, ref$patient, confidence, 0)
  list(name = name, idx = idx, all = all_, passed = passed, refused = refused, auc = auc,
       pass_share = passed$n / all_$n,
       caught = if (all_$k > 0) refused$k / all_$k else NA_real_)
}

verdict <- function(r, limit) {
  if (is.null(limit)) return("\u2013")
  if (r$n == 0) return("nothing passes")
  if (r$upper <= limit) return("met")
  if (r$lower > limit) return("**not met**")
  need <- dom_zero_fail_minimum(limit, confidence)
  if (r$n_ind < need) sprintf("too few (< %d%s)", need, if (r$n_ind < r$n) " patients" else "") else "not shown"
}

overall <- evaluate("all records", seq_len(nrow(items)))
reference <- NULL
if (!is.null(a$reference)) {
  dom_filter_rows(rows, a$reference, "--reference")
  rf <- dom_parse_where(a$reference)[[1]]
  rv <- if (rf$col %in% cols) item_rows[[rf$col]] else rep("", nrow(items))
  sel <- which(rv %in% rf$vals)
  if (!length(sel)) dom_stop(sprintf("--reference %s: no such rows among the evaluated records", a$reference))
  reference <- evaluate(a$reference, sel)
}
groups <- list()
for (d in dims) {
  v <- dom_dim_value(d, item_rows[[d$column]])
  v[v == ""] <- "(missing)"
  lv <- dom_band_order(unique(v))
  groups[[d$name]] <- lapply(lv, function(l) evaluate(l, which(v == l)))
}

pct <- function(x) if (is.null(x) || is.na(x)) "\u2013" else dom_pct(x, 1)

findings <- function() {
  out <- character(0)
  ref <- if (!is.null(reference)) reference else overall
  # Without a passed reference case its error is unknown, not zero: subgroups are
  # then compared with --error-at-most only.
  ref_err <- ref$passed$est
  silent_limit <- max(if (is.na(ref_err)) -Inf else SILENT_FACTOR * ref_err, if (is.null(LIM)) -Inf else LIM)
  ref_name <- if (!is.null(reference)) reference$name else "all records"
  if (!is.na(overall$auc) && overall$auc < WEAK_AUROC) {
    out <- c(out, sprintf("**The check value relates only weakly to the errors** (AUROC %.2f; 0.5 = chance). It may still detect unfamiliar input, but it does not tell when the model will be wrong.",
                          overall$auc))
  }
  if (is.na(ref_err)) {
    out <- c(out, sprintf("**No case of %s passes the check**, so the error among passed cases there is unknown and cannot be compared with. %s",
                          ref_name, if (is.null(LIM)) "Silent failure was not tested: choose another `--reference` or give `--error-at-most`."
                          else "Silent failure was judged against `--error-at-most` only."))
  }
  # The same records under another name (e.g. a missing value): report once.
  seen <- list(); aliases <- list(); is_alias <- list()
  for (dim in names(groups)) {
    for (k in seq_along(groups[[dim]])) {
      g <- groups[[dim]][[k]]
      key <- paste(sort(g$idx), collapse = ",")
      id <- paste(dim, k, sep = "\r")
      if (!is.null(seen[[key]])) {
        aliases[[seen[[key]]]] <- c(aliases[[seen[[key]]]], sprintf("%s = %s", dim, g$name))
        is_alias[[id]] <- TRUE
      } else {
        seen[[key]] <- id; aliases[[id]] <- character(0); is_alias[[id]] <- FALSE
      }
    }
  }
  fails <- list(); catch <- list(); nothing <- list()
  for (dim in names(groups)) {
    for (k in seq_along(groups[[dim]])) {
      g <- groups[[dim]][[k]]; id <- paste(dim, k, sep = "\r")
      if (is_alias[[id]] || g$all$n < MIN_CASES) next
      if (g$passed$n >= MIN_CASES && is.finite(silent_limit) && g$passed$lower > silent_limit) {
        fails[[length(fails) + 1]] <- list(dim = dim, g = g, aliases = aliases[[id]])
        next
      }
      if (1 - g$pass_share >= REFUSE_SHARE && g$refused$n >= MIN_CASES) {
        p <- if (g$passed$n > 0) g$passed$est else if (is.na(ref_err)) 0 else ref_err
        r <- g$refused$est
        if (r >= CATCH_FACTOR * p && r > p) catch[[dim]] <- c(catch[[dim]], list(g))
        else if (r == 0 || r < NOTHING_FACTOR * p) nothing[[length(nothing) + 1]] <- list(dim = dim, g = g)
      }
    }
  }
  for (fl in fails) {
    g <- fl$g
    also <- if (length(fl$aliases)) sprintf(" (the same records as %s)", paste(fl$aliases, collapse = ", ")) else ""
    wrong <- sprintf("the model is wrong on %s of the %d cases it passes (at least %s), against %s",
                     dom_pct(g$passed$est, 1), as.integer(g$passed$n), dom_pct(g$passed$lower, 1),
                     if (is.na(ref_err)) paste("a limit of", dom_g(LIM)) else sprintf("%s for %s", dom_pct(ref_err, 1), ref_name))
    text <- if (g$pass_share >= SILENT_PASS) {
      sprintf("**Silent failure \u2014 %s = %s%s:** the check passes %s of these cases, but %s.",
              fl$dim, g$name, also, dom_pct(g$pass_share), wrong)
    } else {
      sprintf("**The check passes the wrong cases \u2014 %s = %s%s:** it refuses %s, yet %s.",
              fl$dim, g$name, also, dom_pct(1 - g$pass_share), wrong)
    }
    out <- c(out, paste0(text, " The check does not protect this part of the domain. Exclude it from the intended use, or find a check that recognises it."))
  }
  for (dim in names(catch)) {
    out <- c(out, paste0(sprintf("%s: the check refuses the errors in ", dim),
                         paste(vapply(catch[[dim]], function(g) sprintf("%s (refuses %s, catching %s of the errors)",
                                                                       g$name, dom_pct(1 - g$pass_share), dom_pct(g$caught)), ""),
                               collapse = ", "),
                         ". Report these refusal rates: users there will often get no answer."))
  }
  for (nt in nothing) {
    g <- nt$g
    out <- c(out, sprintf("%s = %s: the check refuses %s without lowering the error (refused %s, passed %s). This costs availability and protects nothing here.",
                          nt$dim, g$name, dom_pct(1 - g$pass_share), pct(g$refused$est), pct(g$passed$est)))
  }
  if (!is.null(LIM)) {
    for (dim in names(groups)) {
      rs <- groups[[dim]][!vapply(seq_along(groups[[dim]]), function(k) is_alias[[paste(dim, k, sep = "\r")]], TRUE)]
      bad <- Filter(function(g) verdict(g$passed, LIM) == "**not met**", rs)
      if (length(bad) && length(bad) == length(rs) && length(rs) > 1) {
        out <- c(out, sprintf("**%s: error among passed cases shown above %s in all %d levels.**", dim, dom_g(LIM), length(rs)))
      } else if (length(bad)) {
        out <- c(out, paste0(sprintf("**%s: error among passed cases shown above %s** in ", dim, dom_g(LIM)),
                             paste(vapply(bad, function(g) sprintf("%s (%d / %d = %.3f)", g$name, as.integer(g$passed$k),
                                                                   as.integer(g$passed$n), g$passed$est), ""), collapse = ", "), "."))
      }
    }
  }
  out
}

coverage_table <- function(sign) {
  hv <- !is.na(items$value)
  vals <- sort(items$value[hv], method = "radix")
  if (!length(vals)) return(character(0))
  out <- c("| Share passed | Cut | Error among passed | Upper bound | Errors refused |",
           "| --- | --- | --- | --- | --- |")
  n_err <- sum(items$error)
  for (q in PASS_SHARES) {
    cut <- vals[max(0, ceiling(q * length(vals)) - 1) + 1]
    acc <- hv & items$value <= cut
    acc[is.na(acc)] <- FALSE
    k <- sum(items$error[acc]); n <- sum(acc)
    up <- dom_error_rate(items$error[acc], items$patient[acc], confidence, boot)$upper
    caught <- if (n_err > 0) (n_err - k) / n_err else NA_real_
    out <- c(out, sprintf("| %s | %s | %s | %s | %s |", dom_pct(n / nrow(items)), dom_fmt_exact(sign * cut),
                          dom_pct(k / n, 1), dom_p3(up), if (is.na(caught)) "\u2013" else dom_pct(caught)))
  }
  out
}

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

out <- c(
  paste("# Domain-check evaluation:", basename(a$table)), "",
  sprintf("Generated by jrc_dom_check v%s (JR Anchored domain-check evaluator). It tests whether a run-time check refuses the cases on which the model is wrong, per part of the operating domain.", SCRIPT_VERSION), "",
  "## Overview", "", "| Item | Value |", "| --- | --- |",
  paste0("| Records | ", nrow(items), if (length(filt_txt)) paste0(" (", paste(filt_txt, collapse = "; "), ")") else "", " |"),
  sprintf("| Patients | %d |", length(unique(items$patient))),
  sprintf("| Check | %s (cut: %s) |", rule$text, rule$basis),
  sprintf("| Passed | %d (%s) |", as.integer(overall$passed$n), dom_pct(overall$pass_share, 1)),
  paste0("| Claim on passed cases | ",
         if (!is.null(LIM)) sprintf("error \u2264 %s, one-sided %s", dom_g(LIM), jr_conf_pct(confidence)) else "none (descriptive)", " |"),
  "")
for (why in names(skipped)) out <- c(out, sprintf("Note: %d records \u2014 %s.", skipped[[why]], why))
notes <- dom_missing_notes(rows, c(a$check, a$correct, a$pred, a$score, a$label, a$patient,
                                   vapply(dims, function(d) d$column, "")))
notes <- c(yes_note(use), notes)
if (length(notes)) out <- c(out, paste("Note:", notes))
if (length(skipped) || length(notes)) out <- c(out, "")

out <- c(out, "## Does the check refuse the errors?", "",
         "| Cases | Records | Errors | Error rate | Upper bound |", "| --- | --- | --- | --- | --- |")
for (nm in c("all", "passed", "refused")) {
  r <- overall[[nm]]
  out <- c(out, sprintf("| %s | %d | %d | %s | %s |", nm, as.integer(r$n), as.integer(r$k), pct(r$est), dom_p3(r$upper)))
}
out <- c(out, "")
line <- sprintf("The check refuses %s of the cases and %s of the errors.", dom_pct(1 - overall$pass_share, 1), pct(overall$caught))
if (!is.na(overall$auc)) {
  line <- c(line, sprintf("AUROC of the check value for an error: %.2f (0.5 = chance, 1 = it ranks every error first).", overall$auc))
}
if (!is.null(LIM)) line <- c(line, sprintf("Error among passed cases: %s.", verdict(overall$passed, LIM)))
out <- c(out, paste(line, collapse = " "), "")
if (!is.null(reference)) {
  out <- c(out, sprintf("Reference (%s): %s pass, error among passed %s.", reference$name,
                        dom_pct(reference$pass_share, 1), pct(reference$passed$est)), "")
}

f <- findings()
level_n <- unlist(lapply(groups, function(gs) vapply(gs, function(g) g$all$n, 0)))
n_small <- sum(level_n < MIN_CASES)
out <- c(out, "## Findings", "",
         if (length(f)) paste("-", f),
         if (length(f)) "",
         if (!length(dims)) "Subgroups were not tested for silent failure: no `--dim` was given."
         else if (n_small == length(level_n)) sprintf("Subgroups were not tested: every level has fewer than %d cases.", MIN_CASES)
         else if (!length(f)) "No silent failure, and no subgroup where the check refuses for nothing.",
         if (n_small > 0 && n_small < length(level_n)) c("", sprintf("Not tested: %d level(s) with fewer than %d cases.", n_small, MIN_CASES)),
         "")

if (length(dims) == 0) {
  out <- c(out, "## Per dimension", "",
           "**No subgroups were given** (`--dim`). A silent failure shows only per part of the domain: overall numbers can look fine while one device, site or population fails. Run again with the columns that describe the domain.", "")
} else {
  out <- c(out, "## Per dimension", "")
}
for (d in dims) {
  dim_text <- if (!is.na(d$dimension)) sprintf(" \u2014 %s: %s", d$dimension, DOM_DIMENSION_TEXT[[d$dimension]]) else ""
  out <- c(out, sprintf("### %s%s", d$name, dim_text), "",
           "| Level | Records | Passed | Error, all | Error, passed (upper bound) | Error, refused | Errors refused | AUROC | Claim |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
  rs <- groups[[d$name]]
  sizes <- vapply(rs, function(g) g$all$n, 0)
  keep_r <- seq_along(rs) %in% head(order(-sizes, method = "radix"), MAX_ROWS)
  for (k in which(keep_r)) {
    g <- rs[[k]]
    out <- c(out, sprintf("| %s | %d | %s | %s | %s (%s) | %s | %s | %s | %s |", g$name, as.integer(g$all$n),
                          dom_pct(g$pass_share), pct(g$all$est), pct(g$passed$est), dom_p3(g$passed$upper),
                          pct(g$refused$est), pct(g$caught), dom_p3(g$auc), verdict(g$passed, LIM)))
  }
  if (any(!keep_r)) {
    rest <- rs[!keep_r]
    out <- c(out, sprintf("| %d smaller levels | %d | | | | | | | |", length(rest), sum(vapply(rest, function(g) g$all$n, 0))))
  }
  out <- c(out, "")
}

cov <- if (rule$numeric) coverage_table(if (identical(a$in_domain, "high")) -1 else 1) else character(0)
if (length(cov)) {
  out <- c(out, "## Stricter or looser cuts", "",
           "The same check with other cuts, on these records. Use it to see the trade-off, not to pick the cut: a cut chosen on the validation data must be confirmed on new data.", "",
           cov, "")
}
out <- c(out, "## How to read this", "",
  "- A check is a safety measure only where it refuses the cases the model gets wrong. A high pass rate on familiar data, or many refusals of unfamiliar data, does not show that.",
  "- **Silent failure** is the finding that matters most: a part of the domain that the check lets through while the model fails there. Such a part must leave the intended use, whatever the overall numbers say.",
  "- Refused cases must be counted as the validation plan says: as errors, or left out with the refusal rate reported. A claim on passed cases alone is only honest together with that rate.",
  "- Subgroups the plan did not name are description, not claims.", "")

path <- dom_write_report(out, SCRIPT)
cat(out, sep = "\n")
jr_say(paste0("\u2705 Report written: ", path))
