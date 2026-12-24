# dom_core.R — shared statistics and data handling for the operating-domain
# (dom) module. Sourced by jrc_dom_* scripts after jr_helpers.R.
#
# Ported from the JR Anchored operating-domain prototype (jr_domain/metrics.py,
# samplesize.py, profiler.py). The OQ suite runs that Python code as an
# independent second implementation (repos/dom/oq/reference/) and compares.
#
# Conventions:
#   - Scores are ORIENTED on reading: a higher value always means "more likely
#     positive". With --lower-is-positive the score is negated on input and
#     negated back for display (dom_to_table_units).
#   - A case is flagged positive when oriented score >= threshold.
#   - Bounds are one-sided exact Clopper-Pearson at the stated confidence, on
#     the number of independent patients when patients have several records.
#
# Author: Joep Rous
# Version: 1.2

DOM_MISSING <- c("", "nan", "na", "n/a", "none", "null", "?", "-")
DOM_POSITIVE_WORDS <- c("1", "true", "yes", "y", "pos", "positive")
DOM_NEGATIVE_WORDS <- c("0", "false", "no", "n", "neg", "negative")
DOM_DIMENSIONS <- c("device", "protocol", "operator", "population", "setting",
                    "reference", "user")
DOM_DIMENSION_TEXT <- c(
  device = "1. Device and settings", protocol = "2. Protocol",
  operator = "3. Operator (acquisition)", population = "4. Population and case mix",
  setting = "5. Setting", reference = "6. Reference standard",
  user = "7. User of the output")

dom_stop <- function(msg) stop(msg, call. = FALSE)

# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

# Python f"{x:.6g}" and f"{x:.3f}" equivalents.
dom_fmt_t <- function(x) sprintf("%.6g", x)
# The shortest text that reads back as exactly x: for a frozen threshold or cut,
# where a rounded value could decide a case differently.
dom_fmt_exact <- function(x) {
  for (d in 6:17) {
    s <- sprintf("%.*g", d, x)
    if (identical(as.numeric(s), as.numeric(x))) return(s)
  }
  s
}
dom_p3 <- function(x) if (is.null(x) || is.na(x)) "\u2013" else sprintf("%.3f", x)
dom_pct <- function(x, digits = 0) {
  # Python f"{x:.0%}" formats x*100 with C rounding, as sprintf does.
  sprintf(paste0("%.", digits, "f%%"), x * 100)
}
dom_fmt_num <- function(x) {
  # profiler fmt(): integers without decimals, otherwise %g
  if (x == floor(x)) sprintf("%d", as.integer(x)) else sprintf("%g", x)
}
dom_g <- function(x) sprintf("%g", x)

# ---------------------------------------------------------------------------
# Reading a table
# ---------------------------------------------------------------------------

dom_squeeze <- function(v) trimws(gsub("\\s+", " ", v))

# Collapse white space and blank the words for "missing", except those in
# `keep` (values the user named for this column) and "-" in a "+" / "-" column.
dom_clean <- function(v, keep = character(0)) {
  v[is.na(v)] <- ""
  v <- dom_squeeze(v)
  keep <- tolower(dom_squeeze(keep))
  if ("+" %in% v) keep <- c(keep, "-")
  v[tolower(v) %in% setdiff(DOM_MISSING, keep)] <- ""
  v
}

# Words that can be a real value in one table and "missing" in another: the
# reports say so when one of these was read as missing.
DOM_AMBIGUOUS <- c("none", "null", "?", "-")

# One line per column of `cols` in which such a word was read as missing.
dom_missing_notes <- function(df, cols) {
  m <- attr(df, "read_as_missing")
  unlist(lapply(unique(cols), function(c) {
    if (is.null(m[[c]])) return(NULL)
    sprintf("In '%s', %s read as missing.", c,
            paste(sprintf("'%s' (%d records)", names(m[[c]]), as.integer(m[[c]])), collapse = " and "))
  }))
}

# 'A,B' -> c("A", "B"). A value that contains a comma goes in double quotes,
# with a quote inside it doubled: 'Paris,"Boston, MA"'.
dom_split_values <- function(s) {
  out <- character(0)
  repeat {
    m <- regmatches(s, regexec("^ *\"((?:[^\"]|\"\")*)\" *(?:,|$)", s, perl = TRUE))[[1]]
    v <- if (length(m)) gsub("\"\"", "\"", m[2], fixed = TRUE) else sub(",.*$", "", s)
    used <- if (length(m)) nchar(m[1]) else nchar(v) + 1L
    more <- if (length(m)) endsWith(m[1], ",") else grepl(",", s, fixed = TRUE)
    out <- c(out, dom_squeeze(v))
    s <- substring(s, used + 1L)
    if (!more || !nzchar(s)) return(out)
  }
}

# Values for display: quoted only where a comma would make them ambiguous.
dom_join_values <- function(v) {
  v <- sort(unique(v))
  paste(ifelse(grepl(",", v, fixed = TRUE), paste0("\"", v, "\""), v), collapse = ", ")
}

# '0.0' -> '0' so numeric codes read as codes.
dom_normalise_number <- function(v) {
  ifelse(grepl("^-?[0-9]+\\.0+$", v), sub("\\..*$", "", v), v)
}

dom_normalise <- function(v) tolower(dom_normalise_number(trimws(v)))

# Check that a delimited text file is complete and regular before it is parsed.
# utils::read.table only warns, or says nothing, on a character that is not
# UTF-8, a stray quote or a trailing delimiter, and then returns part of the
# rows or shifted columns. Stops with the line number; returns the number of
# data records.
dom_check_table <- function(path, lines, sep) jr_check_table(path, lines, sep)

# Read CSV, TSV, semicolon- or pipe-separated text; every column as text.
# The delimiter is the candidate that occurs most often in the header line.
# A file that cannot be read completely stops the script. named: list of
# column = values the user named, which are never read as missing.
dom_read_table <- function(path, named = list()) {
  if (!file.exists(path)) dom_stop(paste("File not found:", path))
  if (any(readBin(path, "raw", n = file.size(path)) == as.raw(0))) {
    dom_stop(sprintf("%s: not a plain text file (it may be UTF-16 or a spreadsheet). Save it as 'CSV UTF-8' and run again.", path))
  }
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  if (length(lines) == 0) dom_stop(paste("The file is empty:", path))
  if (validUTF8(lines[1])) lines[1] <- sub("^\ufeff", "", lines[1])
  first <- lines[1]
  cands <- c(",", ";", "\t", "|")
  counts <- vapply(cands, function(d) lengths(regmatches(first, gregexpr(d, first, fixed = TRUE, useBytes = TRUE))), 0L)
  sep <- if (max(counts) == 0) "," else cands[which.max(counts)]
  n_records <- dom_check_table(path, lines, sep)
  cannot <- function(e) dom_stop(paste("Cannot read", path, ":", conditionMessage(e)))
  df <- tryCatch(
    utils::read.table(path, header = TRUE, sep = sep, quote = "\"",
                      colClasses = "character", check.names = FALSE,
                      na.strings = character(0), comment.char = "",
                      strip.white = TRUE, fileEncoding = "UTF-8-BOM",
                      blank.lines.skip = TRUE),
    error = cannot, warning = cannot)
  if (nrow(df) != n_records) {
    dom_stop(sprintf("%s: read %d of %d records; the file is not a regular table.", path, nrow(df), n_records))
  }
  names(df) <- trimws(names(df))
  as_missing <- list()
  for (j in seq_along(df)) {
    raw <- tolower(dom_squeeze(df[[j]]))
    keep <- unlist(named[names(named) == names(df)[j]], use.names = FALSE)
    df[[j]] <- dom_clean(df[[j]], as.character(keep))
    lost <- raw[df[[j]] == "" & raw %in% DOM_AMBIGUOUS]
    if (length(lost) && nzchar(names(df)[j])) as_missing[[names(df)[j]]] <- table(lost)
  }
  attr(df, "read_as_missing") <- as_missing
  df
}

# The command line. An empty argument (often an unset shell variable) stops the
# run: as a value it would match the rows in which the column is blank.
dom_args <- function() {
  args <- commandArgs(trailingOnly = TRUE)
  k <- which(!nzchar(trimws(args)))
  if (length(k)) {
    dom_stop(paste0("empty argument", if (k[1] > 1) paste(" after", args[k[1] - 1]), ": give a value or leave the option out."))
  }
  args
}

# --where COLUMN=VALUE[,VALUE] (repeatable) -> list of list(col, vals)
dom_parse_where <- function(specs) {
  lapply(specs, function(s) {
    if (!grepl("=", s, fixed = TRUE)) {
      dom_stop(sprintf("cannot read --where '%s'; use COLUMN=VALUE[,VALUE]", s))
    }
    col <- trimws(sub("=.*$", "", s))
    vals <- dom_split_values(sub("^[^=]*=", "", s))
    if (!nzchar(col) || !all(nzchar(vals))) {
      dom_stop(sprintf("'%s' has an empty column or value; use COLUMN=VALUE[,VALUE]", s))
    }
    list(col = col, vals = vals)
  })
}

# The values named in --where style arguments, as column = values.
dom_named_values <- function(specs) {
  f <- dom_parse_where(specs)
  stats::setNames(lapply(f, function(x) x$vals), vapply(f, function(x) x$col, ""))
}

# Which rows of df hold one of the values of every filter. A value that does not
# occur in the column stops the run: it is a typing error or a missing part.
dom_filter_rows <- function(df, specs, flag) {
  keep <- rep(TRUE, nrow(df))
  for (f in dom_parse_where(specs)) {
    if (!(f$col %in% names(df))) dom_stop(sprintf("%s column '%s' is not in the table", flag, f$col))
    absent <- setdiff(f$vals, df[[f$col]])
    if (length(absent)) {
      dom_stop(sprintf("%s: value %s does not occur in column '%s'; it has %s", flag,
                       dom_list_values(absent), f$col, dom_list_values(df[[f$col]])))
    }
    keep <- keep & (df[[f$col]] %in% f$vals)
  }
  keep
}

# "'A', 'B' and 3 more"
dom_list_values <- function(v, max = 8) {
  v <- sort(unique(v[v != ""]), method = "radix")
  txt <- paste(sprintf("'%s'", head(v, max)), collapse = ", ")
  if (length(v) > max) sprintf("%s and %d more", txt, length(v) - max) else if (length(v)) txt else "no values"
}

# Yes/no column to TRUE/FALSE ("" gives FALSE; callers leave those rows out).
# Without named values only known yes and no words are accepted: any other word
# would silently count as "no". Named values must occur in the column.
dom_is_yes <- function(v, named, col, flag) {
  x <- dom_normalise(v)
  if (length(named)) {
    absent <- named[!(dom_normalise(named) %in% x)]
    if (length(absent)) {
      dom_stop(sprintf("%s %s does not occur in column '%s'; it has %s", flag, dom_list_values(absent), col, dom_list_values(v)))
    }
    return(x %in% dom_normalise(named))
  }
  odd <- v[x != "" & !(x %in% c(DOM_POSITIVE_WORDS, DOM_NEGATIVE_WORDS))]
  if (length(odd)) {
    dom_stop(sprintf("column '%s' has values that are not a known yes or no word: %s. Name the value(s) that mean yes with %s.",
                     col, dom_list_values(odd), flag))
  }
  x %in% DOM_POSITIVE_WORDS
}

# With named values everything else counts as "no": say what that was, unless
# it is only a plain no word.
dom_other_note <- function(v, is_yes, col, as_what) {
  rest <- table(v[!is_yes & v != ""])
  if (!length(rest) || all(dom_normalise(names(rest)) %in% DOM_NEGATIVE_WORDS)) return(NULL)
  rest <- rest[order(-as.integer(rest), names(rest), method = "radix")]
  txt <- paste(sprintf("'%s' (%d records)", names(rest), as.integer(rest))[seq_len(min(8, length(rest)))], collapse = ", ")
  sprintf("Counted as %s in '%s': %s%s.", as_what, col, txt,
          if (length(rest) > 8) sprintf(" and %d more values", length(rest) - 8) else "")
}

# Patient identifiers of the rows in use. A blank one stops the run: counting
# each such record as a separate patient makes the bounds too narrow.
dom_patient_ids <- function(v, col, use = rep(TRUE, length(v))) {
  blank <- sum(v[use] == "")
  if (blank) {
    dom_stop(sprintf("column '%s' has no patient identifier in %d of %d records. Fill them in, or leave these records out with a filter; they cannot be counted as separate patients.",
                     col, blank, sum(use)))
  }
  v
}

# Read a predictions table into a data frame of cases with columns
#   score (oriented), positive (logical), patient, plus every original column
#   as attr "rows".
dom_read_predictions <- function(path, score, label, positive = NULL,
                                 patient = NULL, lower_is_positive = FALSE,
                                 where = character(0)) {
  named <- dom_named_values(where)
  if (length(positive)) named <- c(named, stats::setNames(list(positive), label))
  df <- dom_read_table(path, named)
  table_read <- df
  cols <- names(df)
  for (c in c(score, label, patient)) {
    if (!(c %in% cols)) {
      dom_stop(sprintf("column '%s' not in %s; columns are: %s", c, path,
                       paste(cols, collapse = ", ")))
    }
  }
  filters <- dom_parse_where(where)
  keep <- dom_filter_rows(df, where, "--where")
  is_pos <- dom_is_yes(df[[label]], positive, label, "--positive")
  row_index <- seq_len(nrow(df)) - 1L          # 0-based, as the prototype
  df <- df[keep, , drop = FALSE]
  row_index <- row_index[keep]
  is_pos <- is_pos[keep]

  s <- df[[score]]; y <- df[[label]]
  skipped <- c()
  missing <- s == "" | y == ""
  num <- suppressWarnings(as.numeric(s))
  bad <- !missing & (is.na(num) | is.nan(num))
  if (sum(missing)) skipped["score or label missing"] <- sum(missing)
  if (sum(bad)) skipped["score not a number"] <- sum(bad)
  ok <- !missing & !bad
  df <- df[ok, , drop = FALSE]
  if (nrow(df) == 0) dom_stop("no records left after reading and filtering")
  num <- num[ok]; row_index <- row_index[ok]; is_pos <- is_pos[ok]
  pid <- if (!is.null(patient)) dom_patient_ids(df[[patient]], patient) else paste0("#row", row_index)
  other <- if (length(positive)) dom_other_note(df[[label]], is_pos, label, "negative")
  cases <- data.frame(
    score = if (lower_is_positive) -num else num,
    positive = is_pos,
    patient = pid, stringsAsFactors = FALSE)
  filt_txt <- vapply(filters, function(f)
    sprintf("%s in {%s}", f$col, dom_join_values(f$vals)), "")
  list(notes = function(cols) c(other, dom_missing_notes(table_read, cols)),
       cases = cases, rows = df, lower_is_positive = lower_is_positive,
       skipped = skipped, filters = filt_txt)
}

dom_to_table_units <- function(data, t) if (data$lower_is_positive) -t else t
dom_threshold_text <- function(data, t) {
  if (data$lower_is_positive) paste("positive if score <=", dom_fmt_exact(-t))
  else paste("positive if score >=", dom_fmt_exact(t))
}

# Next representable double above x (C nextafter(x, +Inf)), for x finite.
dom_next_up <- function(x) {
  if (x == 0) return(.Machine$double.xmin * 2^-52)
  e <- floor(log2(abs(x)))
  if (x > 0) return(x + 2^(e - 52))
  # x < 0: moving toward zero; at an exact power of two the spacing halves
  if (abs(x) == 2^e) x + 2^(e - 53) else x + 2^(e - 52)
}

# A threshold that can be written down: the shortest number (6 to 17 digits) on
# the safe side of the certified position x that decides every score in
# `scores` in the same way. x is an observed score (oriented units).
#   "sens"  t <= x: the case at x is still flagged
#   "spec"  t >  x: the case at x is not flagged
# Moving to the safe side cannot weaken the guarantee: a lower threshold never
# lowers sensitivity, a higher one never lowers specificity.
dom_writable_threshold <- function(x, which, scores) {
  sens <- which == "sens"
  exact <- if (sens) x else dom_next_up(x)
  if (!is.finite(x)) return(exact)
  n_flagged <- sum(scores >= exact)
  safe <- function(t) (if (sens) t <= x else t > x) && sum(scores >= t) == n_flagged
  for (d in 6:17) {
    t <- as.numeric(sprintf("%.*g", d, x))
    if (safe(t)) return(t)
    unit <- 10^((if (x == 0) 0 else floor(log10(abs(x)))) - d + 1)
    t <- as.numeric(sprintf("%.*g", d, if (sens) t - unit else t + unit))
    if (safe(t)) return(t)
  }
  exact
}

# ---------------------------------------------------------------------------
# Exact bounds and the sample-size rule (prototype samplesize.py)
# ---------------------------------------------------------------------------

dom_lower_bound <- function(k, n, confidence = 0.95) {
  if (k == 0) 0 else stats::qbeta(1 - confidence, k, n - k + 1)
}
dom_upper_bound <- function(k, n, confidence = 0.95) {
  if (k == n) 1 else stats::qbeta(confidence, k + 1, n - k)
}

# Largest number of failures in n cases that still proves failure rate <= limit.
# -1 if none does.
dom_max_failures <- function(n, limit, confidence = 0.95) {
  if (n <= 0) return(-1L)
  if (dom_upper_bound(0, n, confidence) > limit) return(-1L)
  lo <- 0L; hi <- as.integer(n)                # upper bound is increasing in f
  while (lo < hi) {
    mid <- (lo + hi + 1L) %/% 2L
    if (dom_upper_bound(mid, n, confidence) <= limit) lo <- mid else hi <- mid - 1L
  }
  lo
}

# Fewest cases that can prove rate >= limit at all (no misses).
dom_zero_miss_minimum <- function(limit, confidence = 0.95) {
  n <- 1
  while (dom_upper_bound(0, n, confidence) > 1 - limit) n <- n + 1
  n
}

# Fewest cases that can prove failure rate <= limit at all (no failures);
# prototype samplesize.plan(limit, 0.0, "at_most").n_minimum.
dom_zero_fail_minimum <- function(limit, confidence = 0.95) {
  n <- 1
  while (dom_upper_bound(0, n, confidence) > limit) n <- n + 1
  n
}

# Probability that n cases prove failure rate <= limit when the true failure
# rate is `expected` (prototype chance_of_success).
dom_chance_of_success <- function(n, limit, expected, confidence = 0.95) {
  f <- dom_max_failures(n, limit, confidence)
  if (f < 0) 0 else stats::pbinom(f, n, expected)
}

# Sample size to prove a limit (prototype samplesize.plan; the same rule as
# jrc_clinical_dx_ss --exact). kind "at_least": a success rate >= limit;
# "at_most": a failure rate <= limit. `expected` on the same scale as limit.
#   n_minimum  smallest n that proves the limit if the observed failures equal
#              round(expected failures * n) (round half to even, as Python)
#   n_planned  first n from which the chance of success stays >= power for
#              the next max(10, n %/% 10) sizes
dom_plan <- function(limit, expected, kind = "at_most", confidence = 0.95,
                     power = 0.8, n_max = 100000) {
  lim_f <- if (kind == "at_least") 1 - limit else limit
  exp_f <- if (kind == "at_least") 1 - expected else expected
  if (!(lim_f > 0 && lim_f < 1)) dom_stop("the limit must be strictly between 0 and 1")
  if (!(exp_f >= 0 && exp_f < lim_f)) {
    dom_stop("the expected rate must be better than the limit, otherwise no sample size proves it")
  }
  n_min <- NA; f_min <- NA
  for (n in 1:n_max) {
    f <- round(exp_f * n)
    if (dom_upper_bound(f, n, confidence) <= lim_f) { n_min <- n; f_min <- f; break }
  }
  if (is.na(n_min)) dom_stop(sprintf("no n up to %d proves this limit", n_max))
  cache <- numeric(0)
  cs <- function(m) {
    if (m > length(cache) || is.na(cache[m])) cache[m] <<- dom_chance_of_success(m, lim_f, exp_f, confidence)
    cache[m]
  }
  n_plan <- NA
  n <- n_min
  while (n <= n_max) {
    if (cs(n) >= power) {
      w <- max(10, n %/% 10)
      ok <- TRUE
      for (m in (n + 1):(n + w)) if (cs(m) < power) { ok <- FALSE; break }
      if (ok) { n_plan <- n; break }
    }
    n <- n + 1
  }
  if (is.na(n_plan)) dom_stop(sprintf("no n up to %d reaches power %g", n_max, power))
  list(kind = kind, limit = limit, expected = expected, confidence = confidence, power = power,
       n_minimum = n_min, failures_at_minimum = f_min, n_planned = n_plan,
       failures_allowed = dom_max_failures(n_plan, lim_f, confidence))
}

# Normal-approximation cases needed (a hint only).
dom_approx_needed <- function(limit, expected, confidence = 0.95, power = 0.8) {
  za <- stats::qnorm(confidence); zb <- stats::qnorm(power)
  n <- ((za * sqrt(limit * (1 - limit)) + zb * sqrt(expected * (1 - expected))) /
          (expected - limit))^2
  max(dom_zero_miss_minimum(limit, confidence), ceiling(n))
}

# ---------------------------------------------------------------------------
# Patient-cluster bootstrap
# ---------------------------------------------------------------------------

# One-sided percentile lower bound from resampling patients. NA when every
# patient has one record (the exact bound is then the right one).
dom_cluster_lower <- function(success, patient, confidence, boot, seed = 0) {
  k <- tapply(as.numeric(success), patient, sum)
  n <- tapply(rep(1, length(patient)), patient, sum)
  P <- length(k)
  if (boot <= 0 || P == length(success) || P < 2) return(NA_real_)
  set.seed(seed)
  w <- stats::rmultinom(boot, size = P, prob = rep(1 / P, P))   # P x boot
  r <- colSums(w * as.numeric(k)) / pmax(colSums(w * as.numeric(n)), 1)
  unname(stats::quantile(r, 1 - confidence, type = 7))
}

# Number of independent cases behind records of these patients (Kish):
# (sum m)^2 / sum(m^2) for m records per patient. The number of patients when
# all have equally many records, fewer when they do not, and the number of
# records when every patient has one.
dom_n_independent <- function(patient) {
  m <- as.numeric(table(patient))
  if (all(m == 1)) length(patient) else sum(m)^2 / sum(m^2)
}

# A rate with one-sided bounds. Records of one patient are not independent, so
# both decision bounds are exact Clopper-Pearson bounds at the observed rate
# with n = independent cases, not records: the rule that holds even if all
# records of a patient agree. The lower one is also never above the
# patient-cluster bootstrap bound, which by itself is too optimistic with few
# patients and has no width at all without errors.
#   lower, upper  decision bounds;  n_ind  independent cases behind them
#   exact_lower   the bound that would treat every record as independent
dom_proportion <- function(success, patient, confidence = 0.95, boot = 2000, seed = 0) {
  n <- length(success)
  if (n == 0) {
    return(list(k = 0, n = 0, lower = NA_real_, upper = NA_real_,
                exact_lower = NA_real_, boot_lower = NA_real_, est = NA_real_, n_ind = 0))
  }
  k <- sum(success)
  m <- dom_n_independent(patient)
  km <- if (k == n) m else k * (m / n)
  lo <- dom_lower_bound(km, m, confidence); hi <- dom_upper_bound(km, m, confidence)
  b <- dom_cluster_lower(success, patient, confidence, boot, seed)
  list(k = k, n = n, lower = if (is.na(b)) lo else min(lo, b), upper = hi,
       exact_lower = dom_lower_bound(k, n, confidence), boot_lower = b, est = k / n, n_ind = m)
}

# which = "sens" (positives flagged) or "spec" (negatives not flagged)
dom_rate <- function(cases, t, which, confidence = 0.95, boot = 2000, seed = 0) {
  want_pos <- which == "sens"
  sel <- cases[cases$positive == want_pos, , drop = FALSE]
  dom_proportion((sel$score >= t) == want_pos, sel$patient, confidence, boot, seed)
}

# Error share; the decision bound is the UPPER one. Both bounds count patients.
dom_error_rate <- function(is_error, patient, confidence = 0.95, boot = 2000, seed = 0) {
  r <- dom_proportion(!is_error, patient, confidence, boot, seed)
  if (r$n == 0) {
    return(list(k = 0, n = 0, upper = NA_real_, lower = NA_real_,
                boot_upper = NA_real_, est = NA_real_, n_ind = 0))
  }
  list(k = r$n - r$k, n = r$n, upper = 1 - r$lower, lower = 1 - r$upper,
       boot_upper = if (is.na(r$boot_lower)) NA_real_ else 1 - r$boot_lower,
       est = (r$n - r$k) / r$n, n_ind = r$n_ind)
}

# Mann-Whitney AUROC with mid-ranks; NA without both classes.
dom_auroc <- function(score, positive) {
  n1 <- sum(positive); n0 <- length(positive) - n1
  if (n1 == 0 || n0 == 0) return(NA_real_)
  r <- rank(score, ties.method = "average")
  (sum(r[positive]) - n1 * (n1 + 1) / 2) / (n1 * n0)
}

dom_records_per_patient <- function(cases) nrow(cases) / length(unique(cases$patient))

# ---------------------------------------------------------------------------
# Domain dimensions (--dim COLUMN[=DIMENSION][:EDGES], prototype profiler.py)
# ---------------------------------------------------------------------------

dom_parse_dim <- function(spec) {
  m <- regmatches(spec, regexec("^([^=:]+)(?:=([^:]+))?(?::(.+))?$", spec))[[1]]
  if (length(m) == 0) {
    dom_stop(sprintf("cannot read --dim '%s'; use COLUMN[=DIMENSION][:EDGES]", spec))
  }
  col <- trimws(m[2]); dim <- m[3]; edges <- m[4]
  if (nzchar(dim)) {
    dim <- tolower(trimws(dim))
    if (!(dim %in% DOM_DIMENSIONS)) {
      dom_stop(sprintf("--dim '%s': dimension must be one of %s", spec,
                       paste(DOM_DIMENSIONS, collapse = ", ")))
    }
  } else dim <- NA_character_
  e <- if (nzchar(edges)) {
    v <- suppressWarnings(as.numeric(strsplit(edges, ",", fixed = TRUE)[[1]]))
    if (any(is.na(v))) dom_stop(sprintf("--dim '%s': band edges must be numbers", spec))
    sort(v)
  } else numeric(0)
  list(column = col, name = col, dimension = dim, edges = e)
}

# Results are kept per column, so a column can be given only once.
dom_parse_dims <- function(specs) {
  dims <- lapply(specs, dom_parse_dim)
  cols <- vapply(dims, function(d) d$column, "")
  if (anyDuplicated(cols)) {
    dom_stop(sprintf("--dim: column '%s' is given more than once; put all its band edges in one --dim",
                     cols[anyDuplicated(cols)]))
  }
  dims
}

# The level of each row for a dimension; "" for missing.
dom_dim_value <- function(d, v) {
  if (length(d$edges) == 0) return(dom_normalise_number(v))
  out <- dom_normalise_number(v)
  x <- suppressWarnings(as.numeric(v))
  idx <- which(v != "" & !is.na(x))
  e <- d$edges
  for (i in idx) {
    j <- which(x[i] < e)
    out[i] <- if (length(j) == 0) paste0(">=", dom_fmt_num(e[length(e)]))
      else if (j[1] == 1) paste0("<", dom_fmt_num(e[1]))
      else paste0(dom_fmt_num(e[j[1] - 1]), " to <", dom_fmt_num(e[j[1]]))
  }
  out[v != "" & is.na(x)] <- v[v != "" & is.na(x)]
  out
}

# Numeric bands and numbers in numeric order, then text, "(missing)" last.
dom_band_order <- function(levels) {
  if (length(levels) == 0) return(levels)
  grp <- numeric(length(levels)); num <- numeric(length(levels))
  txt <- character(length(levels))
  for (i in seq_along(levels)) {
    s <- levels[i]
    m <- regmatches(s, regexec("^(<|>=)?(-?[0-9]+(?:\\.[0-9]+)?)", s))[[1]]
    if (s == "(missing)") { grp[i] <- 3; num[i] <- 0; txt[i] <- s }
    else if (length(m)) {
      rank <- if (m[2] == "<") -0.5 else if (m[2] == ">=") 0.5 else 0
      grp[i] <- 1; num[i] <- as.numeric(m[3]) + rank; txt[i] <- s
    } else { grp[i] <- 2; num[i] <- 0; txt[i] <- tolower(s) }
  }
  # Python sorts strings by code point: use C-locale ordering for the tie-break
  o <- order(grp, num, txt, method = "radix")
  levels[o]
}

# ---------------------------------------------------------------------------
# Command-line helpers and report output
# ---------------------------------------------------------------------------

dom_num_flag <- function(raw, flag) {
  v <- suppressWarnings(as.numeric(raw))
  if (is.na(v)) dom_stop(paste0(flag, " must be a number. Got: ", raw))
  v
}

# Write the Markdown report to the output folder and log its hash.
dom_write_report <- function(lines, script) {
  stamp <- format(Sys.time(), "%Y%m%d_%H%M%S")
  path <- file.path(jr_out_dir(), paste0(stamp, "_", script, ".md"))
  con <- file(path, open = "w", encoding = "UTF-8")
  writeLines(lines, con)
  close(con)
  jr_log_output_hashes(path)
  path
}
