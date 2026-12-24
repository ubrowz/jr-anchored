#!/usr/bin/env Rscript
#
# use as: Rscript jrc_dom_dupcheck.R ids   --reference TABLE --test [NAME=]TABLE... --column COL
#                                          [--review N] [--pairs]
#         Rscript jrc_dom_dupcheck.R files --reference PATH  --test [NAME=]PATH...
#                                          [--review N] [--pairs]
#
# Duplicate check (operating-domain guideline, stage 3): does a test case also
# occur in the training (reference) data? A test set that shares cases with
# the training data measures memory, not performance. Run it before any test.
#
#   ids    the same patient (or exam) identifier in both metadata tables
#          (CSV, TSV or semicolon-separated); '3.0' counts as '3'; empty
#          identifiers are ignored; the test set counts unique identifiers
#   files  byte-identical files (SHA-256). PATH is a directory (searched
#          recursively; names starting with '.' are skipped), a single file,
#          or a .lst text file with one path per line (relative paths are
#          resolved against the .lst file's folder). Also counts duplicates
#          within each test set.
#
# The image, signal and vector similarity checks of the prototype are not in
# v1 (they need image packages that are not pinned). Similarity cannot show
# shared sources anyway: independence rests on provenance (ids, sites, dates).
#
# --test NAME=PATH   a test set, repeatable; without NAME= the file or folder
#                    name is used
# --review N         rows listed per set in the report, default 10
# --pairs            also write every matched pair to
#                    <YYYYMMDD_HHMMSS>_jrc_dom_dupcheck_pairs.csv
#
# Output: a Markdown report, printed and written to the output folder as
# <YYYYMMDD_HHMMSS>_jrc_dom_dupcheck.md (JR_OUT_DIR, default ~/Downloads).
#
# Method (files): MD5 (tools::md5sum) selects the files whose content may be
# equal; SHA-256 (shasum, or certutil on Windows) decides. Files with
# different MD5 differ in content, so only MD5 collisions are hashed again.
#
# Deviation from the prototype (jr_domain/dupcheck.py): relative paths in a
# .lst list are resolved against the .lst file's folder, not the working
# folder (jrrun does not run scripts in the caller's folder).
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
SCRIPT <- "jrc_dom_dupcheck"

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

usage <- paste(
  "Usage:",
  "  jrc_dom_dupcheck ids   --reference TABLE --test [NAME=]TABLE... --column COL [--review N] [--pairs]",
  "  jrc_dom_dupcheck files --reference PATH  --test [NAME=]PATH...  [--review N] [--pairs]",
  "Example:",
  "  jrc_dom_dupcheck ids --reference demo_train_ids.csv --test demo=demo_ecg_predictions.csv \\",
  "                   --column patient_id",
  sep = "\n")

args <- commandArgs(trailingOnly = TRUE)
kind <- NULL; reference <- NULL; tests <- character(0); column <- NULL
review <- 10; want_pairs <- FALSE

i <- 1
while (i <= length(args)) {
  a <- args[i]
  has_val <- i < length(args)
  if (a == "--reference" && has_val) { reference <- args[i + 1]; i <- i + 2 }
  else if (a == "--test" && has_val) { tests <- c(tests, args[i + 1]); i <- i + 2 }
  else if (a == "--column" && has_val) { column <- args[i + 1]; i <- i + 2 }
  else if (a == "--review" && has_val) { review <- dom_num_flag(args[i + 1], a); i <- i + 2 }
  else if (a == "--pairs") { want_pairs <- TRUE; i <- i + 1 }
  else if (!grepl("^--", a) && is.null(kind)) { kind <- a; i <- i + 1 }
  else dom_stop(paste0("Unknown or incomplete argument: ", a, "\n", usage))
}

if (is.null(kind)) dom_stop(paste("Give the check: ids or files.\n", usage))
if (kind %in% c("images", "signals", "vectors")) {
  dom_stop(sprintf("the '%s' check is not in this version: only ids and files (byte-identical). Similarity checks need packages that are not pinned.", kind))
}
if (!(kind %in% c("ids", "files"))) dom_stop(paste0("the check must be ids or files, not '", kind, "'.\n", usage))
if (is.null(reference)) dom_stop(paste("--reference is required.\n", usage))
if (!length(tests)) dom_stop(paste("give at least one --test.\n", usage))
if (kind == "ids" && is.null(column)) dom_stop("ids needs --column")
if (review < 0 || review != floor(review)) dom_stop("--review must be a whole number >= 0.")

# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

strip_slash <- function(p) if (nchar(p) > 1) sub("[/\\\\]+$", "", p) else p
path_name <- function(p) basename(strip_slash(p))

parse_sets <- function(specs) {
  lapply(specs, function(s) {
    if (grepl("=", s, fixed = TRUE)) {
      list(name = sub("=.*$", "", s), path = sub("^[^=]*=", "", s))
    } else list(name = path_name(s), path = s)
  })
}

# Sort paths component by component, as Python sorts Path objects.
path_sort <- function(p) p[order(gsub("/", "\001", p, fixed = TRUE), method = "radix")]

list_input_files <- function(path) {
  path <- strip_slash(path)
  if (file.exists(path) && !dir.exists(path) && grepl("\\.lst$", path)) {
    lines <- trimws(readLines(path, warn = FALSE, encoding = "UTF-8"))
    lines <- lines[nzchar(lines)]
    abs <- grepl("^(/|[A-Za-z]:[/\\\\]|~)", lines)
    files <- ifelse(abs, path.expand(lines), file.path(dirname(path), lines))
  } else if (file.exists(path) && !dir.exists(path)) {
    files <- path
  } else if (dir.exists(path)) {
    rel <- list.files(path, recursive = TRUE, all.files = TRUE, no.. = TRUE)
    rel <- rel[!startsWith(basename(rel), ".")]
    files <- path_sort(file.path(path, rel))
    files <- files[!dir.exists(files)]
  } else {
    dom_stop(paste("not found:", path))
  }
  if (!length(files)) dom_stop(paste("no usable files in", path))
  missing <- files[!file.exists(files)]
  if (length(missing)) dom_stop(paste("not found:", missing[1]))
  files
}

# SHA-256 of many files: batched shasum, else the shared per-file helper.
sha256_many <- function(paths) {
  out <- rep(NA_character_, length(paths))
  if (.Platform$OS.type != "windows" && nzchar(Sys.which("shasum"))) {
    for (s in seq(1, length(paths), by = 200)) {
      idx <- s:min(length(paths), s + 199)
      raw <- tryCatch(system2("shasum", c("-a", "256", shQuote(paths[idx])), stdout = TRUE, stderr = FALSE),
                      error = function(e) character(0))
      if (length(raw) == length(idx)) {
        h <- regmatches(raw, regexpr("[0-9a-f]{64}", raw))
        if (length(h) == length(idx)) out[idx] <- h
      }
    }
  }
  for (k in which(is.na(out))) out[k] <- jr_sha256_file(paths[k])
  if (anyNA(out)) dom_stop(paste("could not hash:", paths[which(is.na(out))[1]]))
  out
}

# Content keys for all files: SHA-256 where MD5 (+ size) collides with another
# file, else a unique MD5-based key (content certainly unique).
content_keys <- function(paths) {
  md5 <- unname(tools::md5sum(paths))
  if (anyNA(md5)) dom_stop(paste("could not read:", paths[which(is.na(md5))[1]]))
  key <- paste0("md5:", md5, ":", file.size(paths))
  dup <- key %in% key[duplicated(key)]
  if (any(dup)) key[dup] <- paste0("sha256:", sha256_many(paths[dup]))
  key
}

# jrrun logs single input files. For a folder or a .lst list, log one line: the
# number of files and the SHA-256 of the sorted lines "<md5>  <path>", with the
# path relative to the folder.
log_file_set <- function(path, files) {
  project_id <- Sys.getenv("PROJECT_ID")
  is_dir <- dir.exists(path)
  if (!nzchar(project_id) || !(is_dir || grepl("\\.lst$", path, ignore.case = TRUE))) return(invisible(NULL))
  root <- paste0(sub("/+$", "", path), "/")
  rel <- if (is_dir) substring(files, nchar(root) + 1L) else files
  tmp <- tempfile()
  on.exit(unlink(tmp))
  con <- file(tmp, open = "wb")
  writeLines(enc2utf8(sort(paste0(unname(tools::md5sum(files)), "  ", rel), method = "radix")), con, useBytes = TRUE)
  close(con)
  cat(sprintf("%s\tjrrun_input\t%s (%d files)\t%s\n", format(Sys.time(), "%Y-%m-%dT%H:%M:%S"),
              basename(path), length(files), jr_sha256_file(tmp)),
      file = file.path(path.expand("~"), ".jrscript", project_id, "run.log"), append = TRUE)
}

no_id <- character(0)                         # tables with rows that have no identifier
read_ids <- function(path, col) {
  df <- dom_read_table(path)
  if (!(col %in% names(df))) {
    dom_stop(sprintf("%s: no column '%s'; available: %s", path, col, paste(names(df), collapse = ", ")))
  }
  v <- df[[col]]
  if (!any(v != "")) {
    dom_stop(sprintf("%s: column '%s' has no identifiers, so nothing can be compared", path, col))
  }
  if (any(v == "")) {
    no_id <<- c(no_id, sprintf("**Not compared:** %d of %d rows of %s have no identifier in '%s'.",
                               sum(v == ""), length(v), basename(path), col))
  }
  dom_normalise_number(v[v != ""])
}

# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------

sets <- parse_sets(tests)
results <- list()
if (kind == "ids") {
  ref <- unique(read_ids(reference, column))
  n_ref <- length(ref)
  for (st in sets) {
    uniq <- sort(unique(read_ids(st$path, column)), method = "radix")
    shared <- uniq[uniq %in% ref]
    results[[length(results) + 1]] <- list(name = st$name, n = length(uniq), matched = length(shared),
                                           pairs = lapply(shared, function(x) c(x, x)),
                                           within = 0, within_pairs = list())
  }
  unit_word <- "identifiers"
} else {
  ref_files <- list_input_files(reference)
  test_files <- lapply(sets, function(st) list_input_files(st$path))
  keys <- content_keys(c(ref_files, unlist(test_files)))
  log_file_set(reference, ref_files)
  for (k in seq_along(sets)) log_file_set(sets[[k]]$path, test_files[[k]])
  ref_keys <- keys[seq_along(ref_files)]
  first_ref <- !duplicated(ref_keys)                 # setdefault: first reference file per content
  ref_map <- stats::setNames(ref_files[first_ref], ref_keys[first_ref])
  n_ref <- length(ref_files)
  off <- length(ref_files)
  for (k in seq_along(sets)) {
    fs <- test_files[[k]]
    ks <- keys[off + seq_along(fs)]
    off <- off + length(fs)
    hit <- ks %in% names(ref_map)
    pairs <- lapply(which(hit), function(j) c(fs[j], ref_map[[ks[j]]]))
    within_pairs <- list(); seen <- character(0)
    for (j in seq_along(fs)) {
      if (ks[j] %in% names(seen)) within_pairs[[length(within_pairs) + 1]] <- c(seen[[ks[j]]], fs[j])
      else seen[ks[j]] <- fs[j]
    }
    within <- length(unique(unlist(within_pairs)))
    results[[length(results) + 1]] <- list(name = sets[[k]]$name, n = length(fs), matched = sum(hit),
                                           pairs = pairs, within = within, within_pairs = within_pairs)
  }
  unit_word <- "files"
}

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

comma <- function(x) formatC(as.numeric(x), format = "d", big.mark = ",")
short <- function(p, keep = 2) {
  parts <- strsplit(p, "/", fixed = TRUE)[[1]]
  parts <- parts[nzchar(parts)]
  if (length(parts) > keep) paste(tail(parts, keep), collapse = "/") else p
}
one <- substr(unit_word, 1, nchar(unit_word) - 1)
method <- if (kind == "ids") "shared identifiers in the metadata tables" else "byte-identical files (SHA-256)"

L <- c("# Near-duplicate check", "",
       sprintf("Generated by jrc_dom_dupcheck v%s (JR Anchored near-duplicate check). Method: %s. Reference (training) set: %s, %s %s.",
               SCRIPT_VERSION, method, path_name(reference), comma(n_ref), unit_word),
       "", "## Result", "",
       sprintf("| Test set | %s | Also in the reference | Share | Duplicates within the set |",
               paste0(toupper(substr(unit_word, 1, 1)), substr(unit_word, 2, nchar(unit_word)))),
       "| --- | --- | --- | --- | --- |")
for (r in results) {
  share <- if (r$n) r$matched / r$n else 0
  within <- if (kind != "ids") comma(r$within) else "\u2014"
  L <- c(L, sprintf("| %s | %s | %s | %s | %s |", r$name, comma(r$n), comma(r$matched), dom_pct(share, 1), within))
}
L <- c(L, "")
for (t in no_id) L <- c(L, t, "")
bad <- Filter(function(r) r$matched > 0, results)
if (length(bad)) {
  L <- c(L, paste0("**Not independent.** ",
                   paste(vapply(bad, function(r) sprintf("%s: %s of %s", r$name, comma(r$matched), comma(r$n)), ""), collapse = "; "),
                   sprintf(" %s also occur in the reference. Remove them, and every other %s of the same patient, before using the set as a test; then run the check again.",
                           unit_word, one)))
} else if (kind == "ids") {
  L <- c(L, "No identifier occurs in both tables. This holds only if both tables use the same identifiers for the same patients: two sources that pseudonymise separately can give one patient two identifiers.")
} else {
  L <- c(L, sprintf("No test %s matched the reference with this method. This does not prove independence: the same patient can appear in a different picture or recording. Also compare patient identifiers, sources, sites and dates.",
                    unit_word))
}
dup_within <- Filter(function(r) r$within > 0, results)
if (length(dup_within)) {
  L <- c(L, "", paste0("**Duplicates within a test set** count the same case more than once and make the confidence bounds too narrow: ",
                       paste(vapply(dup_within, function(r) sprintf("%s: %s %s", r$name, comma(r$within), unit_word), ""), collapse = "; "),
                       ". Keep one per group, or count per patient."))
}
for (r in results) {
  if (!length(r$pairs) && !length(r$within_pairs)) next
  L <- c(L, "", paste("##", r$name))
  if (length(r$pairs)) {
    L <- c(L, "", sprintf("Closest matches with the reference (first %d of %s):", min(review, length(r$pairs)), comma(length(r$pairs))),
           "", "| Test | Reference | Similarity |", "| --- | --- | --- |")
    for (p in head(r$pairs, review)) L <- c(L, sprintf("| %s | %s | 1.000 |", short(p[1]), short(p[2])))
  }
  if (length(r$within_pairs)) {
    L <- c(L, "", sprintf("Duplicates within the set (first %d of %s pairs):", min(review, length(r$within_pairs)),
                          comma(length(r$within_pairs))),
           "", "| Case | Case | Similarity |", "| --- | --- | --- |")
    for (p in head(r$within_pairs, review)) L <- c(L, sprintf("| %s | %s | 1.000 |", short(p[1]), short(p[2])))
  }
}
if (kind == "files") {
  L <- c(L, "", "Byte-identical copies only: a resized, recompressed or converted copy has different bytes. Similarity checks for those are not part of this version; independence rests on patient, source, site and date information.", "")
} else {
  L <- c(L, "")
}

path <- dom_write_report(L, SCRIPT)
if (want_pairs) {
  pp <- sub("\\.md$", "_pairs.csv", path)
  rows <- c("test_set,kind,case,match,similarity")
  q <- function(x) if (grepl("[\",\n]", x)) paste0("\"", gsub("\"", "\"\"", x), "\"") else x
  for (r in results) {
    for (p in r$pairs) rows <- c(rows, paste(q(r$name), "reference", q(p[1]), q(p[2]), "1.0000", sep = ","))
    for (p in r$within_pairs) rows <- c(rows, paste(q(r$name), "within", q(p[1]), q(p[2]), "1.0000", sep = ","))
  }
  con <- file(pp, open = "w", encoding = "UTF-8"); writeLines(rows, con); close(con)
  jr_log_output_hashes(pp)
}
cat(L, sep = "\n")
jr_say(sprintf("\u2705 Report written: %s (%s)", path,
               paste(vapply(results, function(r) sprintf("%s %d/%d", r$name, as.integer(r$matched), as.integer(r$n)), ""), collapse = "; ")))
if (want_pairs) jr_say(paste0("   Pairs written: ", pp))
