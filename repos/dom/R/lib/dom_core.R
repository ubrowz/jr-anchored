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
#   - Bounds are one-sided exact Clopper-Pearson at the stated confidence.
#
# Author: Joep Rous
# Version: 1.0

DOM_MISSING <- c("", "nan", "na", "n/a", "none", "null", "?", "-")
DOM_POSITIVE_WORDS <- c("1", "true", "yes", "y", "pos", "positive")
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

dom_clean <- function(v) {
  v[is.na(v)] <- ""
  v <- trimws(gsub("\\s+", " ", v))
  v[tolower(v) %in% DOM_MISSING] <- ""
  v
}

# '0.0' -> '0' so numeric codes read as codes.
dom_normalise_number <- function(v) {
  ifelse(grepl("^-?[0-9]+\\.0+$", v), sub("\\..*$", "", v), v)
}

dom_normalise <- function(v) tolower(dom_normalise_number(trimws(v)))

# Read CSV, TSV, semicolon- or pipe-separated text; every column as text.
# The delimiter is the candidate that occurs most often in the header line.
dom_read_table <- function(path) {
  if (!file.exists(path)) dom_stop(paste("File not found:", path))
  first <- readLines(path, n = 1, warn = FALSE, encoding = "UTF-8")
  if (length(first) == 0) dom_stop(paste("The file is empty:", path))
  first <- sub("^\ufeff", "", first)
  cands <- c(",", ";", "\t", "|")
  counts <- vapply(cands, function(d) lengths(regmatches(first, gregexpr(d, first, fixed = TRUE))), 0L)
  sep <- if (max(counts) == 0) "," else cands[which.max(counts)]
  df <- tryCatch(
    utils::read.table(path, header = TRUE, sep = sep, quote = "\"",
                      colClasses = "character", check.names = FALSE,
                      na.strings = character(0), comment.char = "",
                      strip.white = TRUE, fileEncoding = "UTF-8-BOM",
                      blank.lines.skip = TRUE),
    error = function(e) dom_stop(paste("Cannot read", path, ":", conditionMessage(e))))
  names(df) <- trimws(names(df))
  for (c in names(df)) df[[c]] <- dom_clean(df[[c]])
  df
}

# --where COLUMN=VALUE[,VALUE] (repeatable) -> list of list(col, vals)
dom_parse_where <- function(specs) {
  lapply(specs, function(s) {
    if (!grepl("=", s, fixed = TRUE)) {
      dom_stop(sprintf("cannot read --where '%s'; use COLUMN=VALUE[,VALUE]", s))
    }
    col <- trimws(sub("=.*$", "", s))
    vals <- trimws(strsplit(sub("^[^=]*=", "", s), ",", fixed = TRUE)[[1]])
    list(col = col, vals = vals)
  })
}

# Read a predictions table into a data frame of cases with columns
#   score (oriented), positive (logical), patient, plus every original column
#   as attr "rows".
dom_read_predictions <- function(path, score, label, positive = NULL,
                                 patient = NULL, lower_is_positive = FALSE,
                                 where = character(0)) {
  df <- dom_read_table(path)
  cols <- names(df)
  for (c in c(score, label, patient)) {
    if (!(c %in% cols)) {
      dom_stop(sprintf("column '%s' not in %s; columns are: %s", c, path,
                       paste(cols, collapse = ", ")))
    }
  }
  filters <- dom_parse_where(where)
  keep <- rep(TRUE, nrow(df))
  for (f in filters) {
    if (!(f$col %in% cols)) dom_stop(sprintf("--where column '%s' not in %s", f$col, path))
    keep <- keep & (df[[f$col]] %in% f$vals)
  }
  row_index <- seq_len(nrow(df)) - 1L          # 0-based, as the prototype
  df <- df[keep, , drop = FALSE]
  row_index <- row_index[keep]
  pos_values <- if (length(positive)) dom_normalise(positive) else DOM_POSITIVE_WORDS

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
  num <- num[ok]; row_index <- row_index[ok]
  pid <- if (!is.null(patient)) df[[patient]] else rep("", nrow(df))
  pid[pid == ""] <- paste0("#row", row_index[pid == ""])
  cases <- data.frame(
    score = if (lower_is_positive) -num else num,
    positive = dom_normalise(df[[label]]) %in% pos_values,
    patient = pid, stringsAsFactors = FALSE)
  filt_txt <- vapply(filters, function(f)
    sprintf("%s in {%s}", f$col, paste(sort(unique(f$vals)), collapse = ", ")), "")
  list(cases = cases, rows = df, lower_is_positive = lower_is_positive,
       skipped = skipped, filters = filt_txt)
}

dom_to_table_units <- function(data, t) if (data$lower_is_positive) -t else t
dom_threshold_text <- function(data, t) {
  if (data$lower_is_positive) paste("positive if score <=", dom_fmt_t(-t))
  else paste("positive if score >=", dom_fmt_t(t))
}

# Next representable double above x (C nextafter(x, +Inf)), for x finite.
dom_next_up <- function(x) {
  if (x == 0) return(.Machine$double.xmin * 2^-52)
  e <- floor(log2(abs(x)))
  if (x > 0) return(x + 2^(e - 52))
  # x < 0: moving toward zero; at an exact power of two the spacing halves
  if (abs(x) == 2^e) x + 2^(e - 53) else x + 2^(e - 52)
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

# A rate with exact bounds; the decision bound is the lower of exact and
# bootstrap (more conservative).
dom_proportion <- function(success, patient, confidence = 0.95, boot = 2000, seed = 0) {
  n <- length(success)
  if (n == 0) {
    return(list(k = 0, n = 0, lower = NA_real_, upper = NA_real_,
                exact_lower = NA_real_, boot_lower = NA_real_, est = NA_real_))
  }
  k <- sum(success)
  lo <- dom_lower_bound(k, n, confidence); hi <- dom_upper_bound(k, n, confidence)
  b <- dom_cluster_lower(success, patient, confidence, boot, seed)
  list(k = k, n = n, lower = if (is.na(b)) lo else min(lo, b), upper = hi,
       exact_lower = lo, boot_lower = b, est = k / n)
}

# which = "sens" (positives flagged) or "spec" (negatives not flagged)
dom_rate <- function(cases, t, which, confidence = 0.95, boot = 2000, seed = 0) {
  want_pos <- which == "sens"
  sel <- cases[cases$positive == want_pos, , drop = FALSE]
  dom_proportion((sel$score >= t) == want_pos, sel$patient, confidence, boot, seed)
}

# Error share; the decision bound is the UPPER one, made conservative over
# patients.
dom_error_rate <- function(is_error, patient, confidence = 0.95, boot = 2000, seed = 0) {
  r <- dom_proportion(!is_error, patient, confidence, boot, seed)
  if (r$n == 0) {
    return(list(k = 0, n = 0, upper = NA_real_, lower = NA_real_,
                boot_upper = NA_real_, est = NA_real_))
  }
  list(k = r$n - r$k, n = r$n, upper = 1 - r$lower, lower = 1 - r$upper,
       boot_upper = if (is.na(r$boot_lower)) NA_real_ else 1 - r$boot_lower,
       est = (r$n - r$k) / r$n)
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
