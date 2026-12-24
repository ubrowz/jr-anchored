#!/usr/bin/env Rscript
#
# use as: Rscript jrc_dom_profile.R <table.csv> --dim COLUMN[=DIMENSION][:EDGES]...
#                 [--patient COL] [--label COL (--positive V[,V] | --positive-contains TEXT)]
#                 [(--claim-at-least L | --claim-at-most L) --expected E]
#                 [--confidence C] [--power P]
#
# Metadata profiler (operating-domain guideline, stages 1 and 3): what does a
# data set cover, and what can it prove? Reads a table with one row per case
# (an image, an ECG, a recording; only the metadata, never the images or
# signals) and reports per domain dimension:
#
#   - records, patients, positive records and positive patients per level;
#   - missing values, and rare values (at most 5 records in a dimension with
#     at most 10 levels: usually a coding error);
#   - dimensions that COINCIDE (a level with >= 90 % of its records in one
#     level of another dimension, and >= 90 % the other way round: their
#     effects cannot be separated);
#   - levels NESTED in one level of another dimension (>= 90 % one way only),
#     and the CLEAN CONTRASTS they give (several levels sharing one level of
#     the other dimension differ in this dimension only);
#   - with a claim: each level marked by its positive patients
#       enough        >= the planned size (power, default 80 %)
#       underpowered  >= the zero-miss floor: the claim can be proved, with
#                     less than the planned probability
#       cannot prove  < the floor: not even with no misses
#     (exact one-sided Clopper-Pearson rule, as jrc_clinical_dx_ss --exact;
#     the floor is the "too few (< n)" of jrc_dom_subgroups);
#   - which of the seven dimensions have no column (not validatable);
#   - Cramer's V between every pair of dimensions.
#
# --dim COLUMN[=DIMENSION][:EDGES]
#   DIMENSION is one of: device, protocol, operator, population, setting,
#   reference, user. EDGES turn a numeric column into bands, e.g.
#   age=population:50,70 gives <50, 50 to <70, >=70. Repeatable; at least one.
#
# Input: one row per case, wide table (CSV, TSV or semicolon-separated); a
# documented exception to the two-column id,value convention.
#
# Output: a Markdown report, printed and written to the output folder as
# <YYYYMMDD_HHMMSS>_jrc_dom_profile.md (JR_OUT_DIR, default ~/Downloads).
#
# Statistics:
#   confounding      for a level x of A with >= 30 records: share of x in its
#                    most common level y of B, and share of y that is x
#                    (levels of B holding >= 60 % of all records are skipped)
#   Cramer's V       sqrt(chi2 / (n (min(r, c) - 1))) on the A x B table
#                    without missing values
#   claim            floor = fewest cases proving the claim with no misses
#                    (failures); planned = dom_plan n_planned (power 0.8)
#
# Deviation from the prototype (jr_domain/profiler.py): the prototype marks
# "minimum only" from samplesize.plan n_minimum, the first n at which the
# rounded expected misses still prove the claim. That n is not monotone
# (claim 0.90 expecting 0.95: proves at 89-90, fails at 91-102, proves at
# 103-109, fails at 110-115, holds from 116), so a level labelled "minimum
# only" could fail even at the expected performance. This script uses the
# monotone zero-miss floor instead (decided 2026-12-23; TC-DOM-PRO-023/024).
#
# References:
#   Cramer H (1946), Mathematical Methods of Statistics, Princeton, p. 282.
#   Clopper CJ, Pearson ES (1934), Biometrika 26:404-413.
#   JR Anchored, Operating-domain guideline for AI in medical devices, stage 1.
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
SCRIPT <- "jrc_dom_profile"

MAX_LEVELS <- 25
CONFOUND_SHARE <- 0.90
CONFOUND_MIN_CASES <- 30
CATCH_ALL <- c("other", "others", "unknown", "misc", "various", "(missing)")
CATEGORIES <- list(
  list("coincide", "Dimensions that coincide", "Their effects cannot be separated with this data."),
  list("nested", "Levels tied to one level of another dimension", "A result for such a level is also a result for the level it is tied to."),
  list("contrast", "Clean contrasts", "Levels that differ in one dimension while another is held fixed: the best comparisons this data allows."),
  list("few", "Positive patients per subgroup for the claim", ""),
  list("data", "Data quality and counting", ""),
  list("unrecorded", "Not recorded", ""))

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

usage <- paste(
  "Usage:",
  "  jrc_dom_profile <table.csv> --dim COLUMN[=DIMENSION][:EDGES]...",
  "                  [--patient COL] [--label COL (--positive V[,V] | --positive-contains TEXT)]",
  "                  [(--claim-at-least L | --claim-at-most L) --expected E]",
  "                  [--confidence C] [--power P]",
  "Example:",
  "  jrc_dom_profile demo_ecg_predictions.csv --patient patient_id --label af --positive 1 \\",
  "                  --dim cart_model=device --dim site=setting --dim age=population:50,70 \\",
  "                  --dim sex=population --claim-at-least 0.90 --expected 0.95",
  sep = "\n")

args <- dom_args()
table_path <- NULL; dim_specs <- character(0); patient <- NULL; label <- NULL
positive <- NULL; positive_contains <- NULL; claim_least <- NA; claim_most <- NA
expected <- NA; confidence <- 0.95; power <- 0.8

i <- 1
while (i <= length(args)) {
  a <- args[i]
  has_val <- i < length(args)
  if (a == "--dim" && has_val) { dim_specs <- c(dim_specs, args[i + 1]); i <- i + 2 }
  else if (a == "--patient" && has_val) { patient <- args[i + 1]; i <- i + 2 }
  else if (a == "--label" && has_val) { label <- args[i + 1]; i <- i + 2 }
  else if (a == "--positive" && has_val) { positive <- args[i + 1]; i <- i + 2 }
  else if (a == "--positive-contains" && has_val) { positive_contains <- args[i + 1]; i <- i + 2 }
  else if (a == "--claim-at-least" && has_val) { claim_least <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--claim-at-most" && has_val) { claim_most <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--expected" && has_val) { expected <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--confidence" && has_val) { confidence <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--power" && has_val) { power <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (!grepl("^--", a) && is.null(table_path)) { table_path <- a; i <- i + 1 }
  else dom_stop(paste0("Unknown or incomplete argument: ", a, "\n", usage))
}

if (is.null(table_path)) dom_stop(paste("A table is required.\n", usage))
if (!length(dim_specs)) dom_stop(paste("give at least one --dim\n", usage))
if (!is.null(positive) && !is.null(positive_contains)) dom_stop("give --positive or --positive-contains, not both")
if (!is.na(claim_least) && !is.na(claim_most)) dom_stop("give --claim-at-least or --claim-at-most, not both")
has_claim <- !is.na(claim_least) || !is.na(claim_most)
if (has_claim && is.na(expected)) dom_stop("a claim needs --expected")
if (has_claim && is.null(label)) dom_stop("a claim needs --label")
if (confidence < 0.5 || confidence >= 1) dom_stop("--confidence must be in [0.5, 1), e.g. 0.95.")
if (power <= 0 || power >= 1) dom_stop("--power must be strictly between 0 and 1, e.g. 0.80.")
need <- NULL
if (!is.na(claim_least)) {
  need <- dom_plan(claim_least, expected, "at_least", confidence, power)
  need$floor <- dom_zero_miss_minimum(claim_least, confidence)
}
if (!is.na(claim_most)) {
  need <- dom_plan(claim_most, expected, "at_most", confidence, power)
  need$floor <- dom_zero_fail_minimum(claim_most, confidence)
}

pos_set <- if (!is.null(positive)) dom_split_values(positive) else NULL
if (!all(nzchar(pos_set))) dom_stop(sprintf("--positive '%s' has an empty value", positive))
rows <- dom_read_table(table_path, if (!is.null(label)) stats::setNames(list(pos_set), label) else list())
if (!is.null(label) && is.null(pos_set) && is.null(positive_contains)) {
  dom_stop("with --label, give --positive or --positive-contains")
}
dims <- dom_parse_dims(dim_specs)
cols <- names(rows)
absent <- c(vapply(dims, function(d) d$column, "")[!vapply(dims, function(d) d$column %in% cols, TRUE)],
            if (!is.null(patient) && !(patient %in% cols)) patient,
            if (!is.null(label) && !(label %in% cols)) label)
if (length(absent)) {
  dom_stop(paste0("column(s) not found: ", paste(absent, collapse = ", "), "\navailable: ",
                  paste(sort(cols, method = "radix"), collapse = ", ")))
}

# ---------------------------------------------------------------------------
# Formatting helpers (Python repr of a string, thousands separator)
# ---------------------------------------------------------------------------

py_repr <- function(s) {
  s <- gsub("\\", "\\\\", s, fixed = TRUE)
  if (grepl("'", s, fixed = TRUE) && !grepl("\"", s, fixed = TRUE)) return(paste0("\"", s, "\""))
  paste0("'", gsub("'", "\\'", s, fixed = TRUE), "'")
}
comma <- function(x) formatC(as.numeric(x), format = "d", big.mark = ",")

# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

n <- nrow(rows)
findings <- list()
add <- function(cat, text) findings[[length(findings) + 1]] <<- list(cat = cat, text = text)

pid <- NULL
if (!is.null(patient)) {
  pid <- dom_normalise_number(dom_patient_ids(rows[[patient]], patient))
}
pos <- NULL
if (!is.null(label)) {
  v <- rows[[label]]
  pos <- if (!is.null(positive_contains)) grepl(positive_contains, v, fixed = TRUE) else v %in% pos_set
  absent <- setdiff(pos_set, v)
  if (any(pos) && length(absent)) {        # none at all is reported as a finding
    dom_stop(sprintf("the positive value %s does not occur in column '%s'; it has %s",
                     dom_list_values(absent), label, dom_list_values(v)))
  }
}

n_pat <- NULL; per_pat <- NULL; pos_pat_total <- NULL
if (!is.null(pid)) {
  cnt <- as.vector(table(pid))
  n_pat <- length(cnt)
  per_pat <- c(min(cnt), stats::median(cnt), max(cnt))
  if (per_pat[3] > 1) {
    add("data", sprintf("Patients have up to %d records each (median %s). Count patients, not records, and keep each patient in one split only.",
                        as.integer(per_pat[3]), dom_fmt_num(per_pat[2])))
  }
}
n_pos <- if (!is.null(label)) sum(pos) else NULL
if (!is.null(label)) pos_pat_total <- if (!is.null(pid)) length(unique(pid[pos])) else n_pos
if (!is.null(label) && n_pos == 0) {
  add("data", sprintf("No positive cases found in column '%s'. Check --positive or --positive-contains.", label))
}

for (t in dom_missing_notes(rows, c(patient, label, vapply(dims, function(d) d$column, "")))) add("data", t)

values <- list()
for (d in dims) {
  v <- dom_dim_value(d, rows[[d$column]])
  v[v == ""] <- "(missing)"
  values[[d$name]] <- v
}

levels_tab <- list(); missing_share <- list()
for (d in dims) {
  vals <- values[[d$name]]
  missing_share[[d$name]] <- sum(vals == "(missing)") / max(n, 1)
  if (missing_share[[d$name]] >= 0.05) {
    add("data", sprintf("'%s' is missing for %s of records.", d$name, dom_pct(missing_share[[d$name]])))
  }
  first <- unique(vals)                                   # insertion order
  by <- split(seq_len(n), factor(vals, levels = first))
  by_all <- by
  rest <- character(0); other <- NULL
  order_lv <- dom_band_order(first)
  if (length(order_lv) > MAX_LEVELS) {
    sizes <- lengths(by)
    keep <- first[order(-sizes, method = "radix")][1:(MAX_LEVELS - 1)]
    rest <- first[!(first %in% keep)]
    other <- sprintf("(other, %d levels)", length(rest))
    merged <- unlist(by[rest], use.names = FALSE)
    by <- by[keep]
    by[[other]] <- merged
    order_lv <- c(dom_band_order(keep), other)
    add("data", sprintf("'%s' has %d levels; only the %d largest are shown.", d$name,
                        length(keep) + length(rest), MAX_LEVELS - 1))
  }
  # Claim status of one level, from its positive patients.
  level_row <- function(lv, idx) {
    r <- list(level = lv, records = length(idx))
    if (!is.null(pid)) r$patients <- length(unique(pid[idx]))
    if (!is.null(label)) {
      r$pos_records <- sum(pos[idx])
      r$pos_patients <- if (!is.null(pid)) length(unique(pid[idx][pos[idx]])) else r$pos_records
      if (!is.null(need) && lv != "(missing)" && !identical(lv, other)) {
        pp <- r$pos_patients
        r$status <- if (pp >= need$n_planned) "enough" else if (pp >= need$floor) "underpowered" else "cannot prove"
      }
    }
    r
  }
  tab <- lapply(order_lv, function(lv) level_row(lv, by[[lv]]))
  # Pooled levels are judged one by one: together they can look large enough
  # while none of them can carry the claim.
  each <- c(tab, lapply(rest, function(lv) level_row(lv, by_all[[lv]])))
  if (length(rest) && !is.null(need) && !is.null(label)) {
    st <- unlist(lapply(tail(each, length(rest)), function(r) r$status))
    k <- c("cannot prove", "underpowered", "enough")
    cnt <- vapply(k, function(x) sum(st == x), 0L)
    tab[[length(tab)]]$status <- paste(sprintf("%d %s", cnt[cnt > 0], k[cnt > 0]), collapse = ", ")
  }
  levels_tab[[d$name]] <- tab
  real <- Filter(function(r) !startsWith(r$level, "("), tab)
  rare <- if (length(real) <= 10) Filter(function(r) r$records <= 5, real) else list()
  if (length(rare) && length(rare) < length(real)) {
    add("data", paste0(sprintf("'%s' has rare values: ", d$name),
                       paste(vapply(rare, function(r) sprintf("'%s' (%d record%s)", r$level, r$records,
                                                              if (r$records != 1) "s" else ""), ""), collapse = ", "),
                       ". Check for coding errors before the analysis."))
  }
  if (!is.null(need) && !is.null(label)) {
    listed <- function(rs) {
      shown <- paste(vapply(head(rs, 6), function(r) sprintf("%s (%d)", r$level, as.integer(r$pos_patients)), ""), collapse = ", ")
      paste0(shown, if (length(rs) > 6) sprintf(" and %d more", length(rs) - 6) else "")
    }
    few <- Filter(function(r) identical(r$status, "cannot prove"), each)
    if (length(few)) {
      add("few", sprintf("'%s': the claim cannot be proved in %s, not even with no misses; a separate claim needs at least %d positive patients, planned %d.",
                         d$name, listed(few), need$floor, need$n_planned))
    }
    under <- Filter(function(r) identical(r$status, "underpowered"), each)
    if (length(under)) {
      add("few", sprintf("'%s': fewer positive patients than planned in %s; the claim can be proved there, but with less than %s probability (planned %d).",
                         d$name, listed(under), dom_pct(need$power), need$n_planned))
    }
  }
}

# Cramer's V on a cross table given as a list of named count vectors (x -> y counts).
cramers_v <- function(tab) {
  xs <- names(tab)
  ys <- sort(unique(unlist(lapply(tab, names))), method = "radix")
  N <- sum(vapply(tab, sum, 0))
  if (N == 0 || length(xs) < 2 || length(ys) < 2) return(0)
  rs <- vapply(tab, sum, 0)
  cs <- vapply(ys, function(y) sum(vapply(tab, function(cn) if (y %in% names(cn)) cn[[y]] else 0, 0)), 0)
  chi2 <- 0
  for (x in xs) for (j in seq_along(ys)) {
    o <- if (ys[j] %in% names(tab[[x]])) tab[[x]][[ys[j]]] else 0
    e <- rs[[x]] * cs[[j]] / N
    if (rs[[x]] && cs[[j]]) chi2 <- chi2 + (o - e)^2 / e
  }
  sqrt(chi2 / (N * (min(length(xs), length(ys)) - 1)))
}

confounds <- list(); cv <- list()
for (ai in seq_along(dims)) for (bi in seq_along(dims)) {
  if (ai == bi) next
  A <- dims[[ai]]$name; B <- dims[[bi]]$name
  va <- values[[A]]; vb <- values[[B]]
  ok <- va != "(missing)" & vb != "(missing)"
  va <- va[ok]; vb <- vb[ok]
  xs <- unique(va)
  tab <- list()
  for (x in xs) {
    yv <- vb[va == x]
    ys <- unique(yv)                                     # Counter insertion order
    tab[[x]] <- stats::setNames(tabulate(match(yv, ys), nbins = length(ys)), ys)
  }
  nb_levels <- length(unique(vb))
  if (nb_levels < 2) next
  for (x in xs) {
    cn <- tab[[x]]; tot <- sum(cn)
    if (tot < CONFOUND_MIN_CASES || length(tab) < 2) next
    j <- which.max(cn)                                   # first of the largest
    y <- names(cn)[j]; k <- cn[[j]]
    if (k / tot >= CONFOUND_SHARE) {
      tot_y <- sum(vapply(tab, function(cc) if (y %in% names(cc)) cc[[y]] else 0, 0))
      confounds[[length(confounds) + 1]] <- list(a = A, a_level = x, b = B, b_level = y, share = k / tot,
                                                 reverse = if (tot_y) k / tot_y else 0, records = tot)
    }
  }
  if (ai < bi) cv[[length(cv) + 1]] <- list(a = A, b = B, v = cramers_v(tab))
}
if (length(cv)) cv <- cv[order(-vapply(cv, function(t) t$v, 0), method = "radix")]

share_all <- lapply(values, function(v) table(v))
coincide <- character(0); nested <- list(); nested_keys <- character(0)
done <- character(0)
if (length(confounds)) {
  o <- order(-vapply(confounds, function(c) min(c$share, c$reverse), 0),
             -vapply(confounds, function(c) c$records, 0), method = "radix")
  for (c in confounds[o]) {
    overall <- as.numeric(share_all[[c$b]][[c$b_level]]) / max(n, 1)
    if (overall >= 0.60) next
    if (c$reverse >= CONFOUND_SHARE) {
      key <- paste(sort(c(paste(c$a, c$a_level, sep = "\r"), paste(c$b, c$b_level, sep = "\r")), method = "radix"), collapse = "\n")
      if (!(key %in% done)) {
        done <- c(done, key)
        coincide <- c(coincide, sprintf("%s '%s' and %s '%s' almost coincide (%s and %s overlap, %s records).",
                                        c$a, c$a_level, c$b, c$b_level, dom_pct(c$share), dom_pct(c$reverse), comma(c$records)))
      }
    } else {
      key <- paste(c$a, c$b, sep = "\r")
      if (!(key %in% nested_keys)) { nested_keys <- c(nested_keys, key); nested[[key]] <- list() }
      nested[[key]][[length(nested[[key]]) + 1]] <- c
    }
  }
}
nested_text <- character(0); contrasts <- character(0)
if (length(nested)) {
  tot_rec <- vapply(nested, function(cs) sum(vapply(cs, function(c) c$records, 0)), 0)
  for (key in names(nested)[order(-tot_rec, method = "radix")]) {
    cs <- nested[[key]]
    cs <- cs[order(-vapply(cs, function(c) c$records, 0), method = "radix")]
    A <- cs[[1]]$a; B <- cs[[1]]$b
    shown <- paste(vapply(head(cs, 5), function(c) sprintf("%s \u2192 %s (%s)", c$a_level, c$b_level, dom_pct(c$share)), ""),
                   collapse = ", ")
    more <- if (length(cs) > 5) sprintf(" and %d more", length(cs) - 5) else ""
    nested_text <- c(nested_text, sprintf("%d %s of %s %s almost only with one %s: %s%s.", length(cs),
                                          if (length(cs) == 1) "level" else "levels", A,
                                          if (length(cs) == 1) "occurs" else "occur", B, shown, more))
    shared_y <- unique(vapply(cs, function(c) c$b_level, ""))
    for (y in shared_y) {
      xs <- vapply(Filter(function(c) c$b_level == y, cs), function(c) c$a_level, "")
      if (length(xs) >= 2 && !(tolower(y) %in% CATCH_ALL)) {
        contrasts <- c(contrasts, sprintf("%s %s %s occur with %s '%s'. Comparing them shows the effect of %s with %s fixed.",
                                          A, paste(sprintf("'%s'", xs), collapse = ", "),
                                          if (length(xs) == 2) "both" else "all", B, y, A, B))
      }
    }
  }
}
for (t in coincide) add("coincide", t)
for (t in nested_text) add("nested", t)
for (t in contrasts) add("contrast", t)

tagged <- unique(na.omit(vapply(dims, function(d) d$dimension, "")))
if (length(tagged)) {
  not_rec <- unname(DOM_DIMENSION_TEXT[DOM_DIMENSIONS[!(DOM_DIMENSIONS %in% tagged)]])
  if (length(not_rec)) add("unrecorded", paste0("Not recorded, so not validatable with this data: ", paste(not_rec, collapse = "; "), "."))
}

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

label_text <- NULL
if (!is.null(label)) {
  label_text <- if (!is.null(positive_contains)) sprintf("'%s' contains %s", label, py_repr(positive_contains))
    else sprintf("'%s' in [%s]", label, paste(vapply(sort(unique(pos_set), method = "radix"), py_repr, ""), collapse = ", "))
}

L <- c(paste("# Data profile:", basename(table_path)), "",
       sprintf("Generated by jrc_dom_profile v%s (JR Anchored metadata profiler). It shows what the data covers and what it can prove; it does not judge whether that matches the intended use.", SCRIPT_VERSION),
       "", "## Overview", "", "| Item | Value |", "| --- | --- |",
       sprintf("| Records | %s |", comma(n)))
if (!is.null(n_pat)) {
  L <- c(L, sprintf("| Patients | %s (records per patient: median %s, max %d) |", comma(n_pat),
                    dom_fmt_num(per_pat[2]), as.integer(per_pat[3])))
}
if (!is.null(n_pos)) {
  L <- c(L, sprintf("| Positive class | %s |", label_text),
         sprintf("| Positive records | %s (%s) |", comma(n_pos), dom_pct(n_pos / max(n, 1), 1)))
  if (!is.null(n_pat)) L <- c(L, sprintf("| Positive patients | %s |", comma(pos_pat_total)))
}
if (!is.null(need)) {
  what <- if (need$kind == "at_least") "at least" else "at most"
  L <- c(L, "", sprintf("Claim checked: rate %s %s, one-sided %s confidence; expected true rate %s.",
                        what, dom_g(need$limit), jr_conf_pct(need$confidence), dom_g(need$expected)),
         sprintf("A subgroup needs at least %d positive patients to prove it at all, and %d for %s probability of success.",
                 need$floor, need$n_planned, dom_pct(need$power)),
         "",
         "Per level: **enough** = at least the planned size; **underpowered** = can be proved, with less than the planned probability; **cannot prove** = below the floor, not even with no misses.")
}
L <- c(L, "", "## Findings")
if (!length(findings)) L <- c(L, "", "No problems found in the metadata.")
k <- 0
for (cat in CATEGORIES) {
  items <- vapply(Filter(function(f) f$cat == cat[[1]], findings), function(f) f$text, "")
  if (!length(items)) next
  L <- c(L, "", paste("###", cat[[2]]), "")
  if (nzchar(cat[[3]])) L <- c(L, cat[[3]], "")
  for (t in items) { k <- k + 1; L <- c(L, sprintf("%d. %s", k, t)) }
}
L <- c(L, "")
if (length(tagged)) {
  L <- c(L, "## The seven dimensions", "", "| Dimension | Recorded as |", "| --- | --- |")
  for (kk in DOM_DIMENSIONS) {
    cs <- vapply(Filter(function(d) identical(d$dimension, kk), dims), function(d) d$name, "")
    L <- c(L, sprintf("| %s | %s |", DOM_DIMENSION_TEXT[[kk]], if (length(cs)) paste(cs, collapse = ", ") else "**not recorded**"))
  }
  L <- c(L, "")
}
L <- c(L, "## Per dimension")
for (d in dims) {
  t <- levels_tab[[d$name]]
  tag <- if (!is.na(d$dimension)) sprintf(" (%s)", DOM_DIMENSION_TEXT[[d$dimension]]) else ""
  L <- c(L, "", sprintf("### %s%s", d$name, tag), "")
  head <- c("Level", "Records")
  if (!is.null(n_pat)) head <- c(head, "Patients")
  if (!is.null(n_pos)) {
    head <- c(head, "Positive records", "Positive patients")
    if (!is.null(need)) head <- c(head, "Enough for the claim")
  }
  L <- c(L, paste0("| ", paste(head, collapse = " | "), " |"),
         paste0("| ", paste(rep("---", length(head)), collapse = " | "), " |"))
  for (r in t) {
    cells <- c(r$level, comma(r$records))
    if (!is.null(r$patients)) cells <- c(cells, comma(r$patients))
    if (!is.null(r$pos_records)) {
      cells <- c(cells, comma(r$pos_records), comma(r$pos_patients))
      if (!is.null(need)) cells <- c(cells, if (is.null(r$status)) "" else r$status)
    }
    L <- c(L, paste0("| ", paste(cells, collapse = " | "), " |"))
  }
}
if (length(dims) > 1) {
  L <- c(L, "", "## Association between dimensions", "",
         "Cram\u00e9r's V: 0 = independent, 1 = one dimension fully determines the other. Above about 0.5, effects of the two are hard to separate.",
         "", "| Dimension | Dimension | Cram\u00e9r's V |", "| --- | --- | --- |")
  for (t in cv) L <- c(L, sprintf("| %s | %s | %.2f |", t$a, t$b, t$v))
}
L <- c(L, "")

path <- dom_write_report(L, SCRIPT)
cat(L, sep = "\n")
jr_say(sprintf("\u2705 Report written: %s (%d findings)", path, length(findings)))
