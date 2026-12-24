"""
OQ test suite — Operating-domain module: jrc_dom_check

Maps to validation plan JR-VP-DOM-001 as follows:

  TC-DOM-CHK-001  Demo test data, error from --score/--label/--threshold, cut
                  set on the calibration rows -> exit 0, report written as
                  <YYYYMMDD_HHMMSS>_jrc_dom_check.md; equals the reference
  TC-DOM-CHK-002  Demo with --reference cart_model=A -> silent failure on cart
                  model B (passes 93 %, error 9.1 %), and the check refuses
                  the errors on cart model C; equals the reference
  TC-DOM-CHK-003  Prototype site fixture: one planted site of each kind is
                  named, and only those: silent failure B, refuses the errors
                  C, refuses for nothing D, passes the wrong cases E; nothing
                  on A; equals the reference
  TC-DOM-CHK-004  Cut set so 95 % of the 400 calibration rows pass -> basis
                  text and cut 0.943
  TC-DOM-CHK-005  --correct and --pred/--label give the same error table
  TC-DOM-CHK-006  Pass/fail check (--accept-values) equals the numeric check
                  at the same cut; no table of other cuts
  TC-DOM-CHK-007  --in-domain high on confidence = 3 - distance equals
                  --in-domain low on distance; other cuts shown in the
                  table's units; equals the reference
  TC-DOM-CHK-008  Claim verdicts for error <= 0.05, one planted site each:
                  met 2/200, not met 30/100, not shown 5/100, too few (< 59)
                  0/20, nothing passes
  TC-DOM-CHK-009  Weak relation: check value unrelated to errors -> AUROC
                  < 0.70 finding
  TC-DOM-CHK-010  Subgroup that passes nothing and refuses for nothing ->
                  reported with "passed –" (the reference fails here: known
                  defect, see reference/README.md)
  TC-DOM-CHK-011  Unknown correctness left out, missing check value counted
                  as refused, both noted; semicolon table; equals reference
  TC-DOM-CHK-012  60 patients x 5 records, 12 wrong on every record -> the
                  bound counts 60 patients: exact upper bound for 12/60, not
                  below an independent stdlib bootstrap
  TC-DOM-CHK-013  --boot 0 -> exact upper bound for 12/60
  TC-DOM-CHK-014  Table of other cuts: 8 rows, 100 % .. 50 % passed
  TC-DOM-CHK-015  No --dim -> "No subgroups were given"
  TC-DOM-CHK-016  No way to tell an error, or two -> non-zero exit
  TC-DOM-CHK-017  --score without --threshold -> non-zero exit
  TC-DOM-CHK-018  No --cut, --cut-on or --accept-values -> non-zero exit
  TC-DOM-CHK-019  Numeric check without --in-domain -> non-zero exit
  TC-DOM-CHK-020  --check column not in table -> non-zero exit
  TC-DOM-CHK-021  --cut-on rows with no numeric check value -> non-zero exit
  TC-DOM-CHK-022  --reference with no matching rows -> non-zero exit
  TC-DOM-CHK-023  File not found -> non-zero exit
  TC-DOM-CHK-024  Direct Rscript call without RENV_PATHS_ROOT -> non-zero
  TC-DOM-CHK-025  2 patients x 50 records, no errors, claim error <= 0.05 ->
                  "too few (< 59 patients)", upper bound 1 - 0.05^(1/2) = 0.776
  TC-DOM-CHK-026  Irregular table (stray quote) -> stops, no report
  TC-DOM-CHK-027  --patient column not in the table -> non-zero exit
  TC-DOM-CHK-028  A check that refuses 20 of 60 cases, no errors anywhere ->
                  "costs availability and protects nothing"
  TC-DOM-CHK-029  --accept-values none -> 'none' counts as a value; without
                  naming it, the report says it was read as missing
  TC-DOM-CHK-030  Unknown words in --correct or --label -> stop; with
                  --correct-value the others are listed as counted wrong
  TC-DOM-CHK-031  Blank patient identifiers -> stop with their number
  TC-DOM-CHK-032  Decimal commas or words in a numeric check column -> stop
                  that names them; also in the --cut-on rows
  TC-DOM-CHK-033  Cuts table: upper bound as in the main table for the same
                  cases (60 patients, 5 records each), cut printed exactly
  TC-DOM-CHK-034  No reference case passes -> its error is unknown: no silent
                  failure claimed, said in the report; --error-at-most still
                  judges
  TC-DOM-CHK-035  No --dim, or only levels below 10 cases -> "not tested"
                  instead of an all-clear
  TC-DOM-CHK-036  Empty --accept-values, --cut-on or --reference value ->
                  stop; a blank check value never passes

Numeric references: from the reference implementation (exact bounds by
bisection on the binomial CDF; R uses qbeta). TC-008 "too few (< 59)": 0
errors in n cases proves <= 0.05 when 1 - 0.05^(1/n) <= 0.05, first at
n = 59 (58.4 -> 59). TC-012/013 exact upper bound for 12 / 60
patients: qbeta(0.95, 13, 48).
"""
import random
import re
import subprocess
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from conftest import (run, combined, data, report_path, report_text, same_report,
                      run_direct_rscript, REFERENCE_DIR, reference_module, write_table)

SCRIPT = "jrc_dom_check.R"


def demo_args(*extra):
    return [data("demo_ecg_predictions.csv"), "--score", "af_score", "--label", "af",
            "--threshold", "0.6354", "--check", "domain_distance", "--in-domain", "low",
            "--cut-on", "role=calibration", "--pass-share", "0.95", "--where", "role=test",
            "--patient", "patient_id", "--dim", "cart_model=device", "--dim", "site=setting", *extra]


def sites_args(*extra):
    return [data("dom_check_sites.csv"), "--patient", "patient", "--where", "role=test",
            "--dim", "site=setting", *extra]


def section(md, title):
    return md.split(f"## {title}", 1)[1].split("\n## ", 1)[0]


def level_row(md, dim, level):
    per = md.split(f"### {dim}", 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
    for line in per.splitlines():
        if line.startswith(f"| {level} |"):
            return [c.strip() for c in line.strip("|").split("|")]
    return None


class TestDomCheck:

    def test_tc_dom_chk_001_demo_happy_path(self):
        args = demo_args("--error-at-most", "0.10")
        r = run(SCRIPT, *args)
        assert r.returncode == 0, combined(r)
        assert re.search(r"\d{8}_\d{6}_jrc_dom_check\.md$", report_path(r))
        md = report_text(r)
        assert md.startswith("# Domain-check evaluation: demo_ecg_predictions.csv")
        same_report(r, "domaincheck", *args)

    def test_tc_dom_chk_002_demo_silent_failure(self):
        args = demo_args("--reference", "cart_model=A")
        r = run(SCRIPT, *args)
        f = section(report_text(r), "Findings")
        assert "**Silent failure \u2014 cart_model = B:** the check passes 93% of these cases, " \
               "but the model is wrong on 9.1% of the 927 cases it passes" in f, f
        assert "cart_model: the check refuses the errors in C" in f, f
        same_report(r, "domaincheck", *args)

    def test_tc_dom_chk_003_one_planted_site_of_each_kind(self):
        args = sites_args("--correct", "correct", "--check", "distance", "--in-domain", "low",
                          "--cut-on", "role=calibration", "--pass-share", "0.95",
                          "--reference", "site=A", "--error-at-most", "0.10")
        r = run(SCRIPT, *args)
        f = section(report_text(r), "Findings")
        assert "Silent failure \u2014 site = B" in f
        assert "the check refuses the errors in C" in f
        assert "site = D: the check refuses" in f
        assert "The check passes the wrong cases \u2014 site = E" in f
        assert "site = A" not in f
        assert f.count("Silent failure") == 1 and f.count("passes the wrong cases") == 1
        same_report(r, "domaincheck", *args)

    def test_tc_dom_chk_004_cut_on_calibration_rows(self):
        md = report_text(run(SCRIPT, *sites_args("--correct", "correct", "--check", "distance",
                                                 "--in-domain", "low", "--cut-on", "role=calibration")))
        assert "| Check | passes if distance <= 0.943 (cut: 95% of the 400 rows with role=calibration pass) |" in md, md

    def test_tc_dom_chk_005_correct_and_pred_label_agree(self):
        common = ["--check", "distance", "--in-domain", "low", "--cut", "1.0"]
        a = report_text(run(SCRIPT, *sites_args("--correct", "correct", *common)))
        b = report_text(run(SCRIPT, *sites_args("--pred", "pred", "--label", "label", *common)))
        t = "Does the check refuse the errors?"
        assert section(a, t) == section(b, t)

    def test_tc_dom_chk_006_pass_fail_check_equals_numeric(self):
        num = report_text(run(SCRIPT, *sites_args("--correct", "correct", "--check", "distance",
                                                  "--in-domain", "low", "--cut", "1.0")))
        qc = report_text(run(SCRIPT, *sites_args("--correct", "correct", "--check", "qc",
                                                 "--accept-values", "pass")))
        t = "Does the check refuse the errors?"
        strip_auc = lambda s: re.sub(r" AUROC of the check value.*?first\)\.", "", s)
        assert strip_auc(section(num, t)) == strip_auc(section(qc, t))
        assert "| Check | passes if qc is one of pass (cut: given) |" in qc
        assert "## Stricter or looser cuts" not in qc

    def test_tc_dom_chk_007_in_domain_high(self):
        low = report_text(run(SCRIPT, *sites_args("--correct", "correct", "--check", "distance",
                                                  "--in-domain", "low", "--cut", "1.0")))
        args = sites_args("--correct", "correct", "--check", "confidence", "--in-domain", "high",
                          "--cut", "2.0")
        r = run(SCRIPT, *args)
        high = report_text(r)
        t = "Does the check refuse the errors?"
        assert section(low, t) == section(high, t)
        cuts = [l.split("|")[2].strip() for l in section(high, "Stricter or looser cuts").splitlines()
                if re.match(r"\| \d+% \|", l)]
        assert cuts and all(0 <= float(c) <= 3 for c in cuts), cuts
        same_report(r, "domaincheck", *args)

    def test_tc_dom_chk_008_claim_verdicts(self):
        md = report_text(run(SCRIPT, data("dom_check_verdicts.csv"), "--correct", "correct",
                             "--check", "qc", "--accept-values", "pass", "--dim", "site=setting",
                             "--error-at-most", "0.05"))
        assert level_row(md, "site", "met")[-1] == "met"
        assert level_row(md, "site", "notmet")[-1] == "**not met**"
        assert level_row(md, "site", "notshown")[-1] == "not shown"
        assert level_row(md, "site", "toofew")[-1] == "too few (< 59)"
        assert level_row(md, "site", "nonepass")[-1] == "nothing passes"

    def test_tc_dom_chk_009_weak_relation(self):
        md = report_text(run(SCRIPT, data("dom_check_clustered.csv"), "--correct", "correct",
                             "--patient", "patient", "--check", "distance", "--in-domain", "low",
                             "--cut", "0.8", "--boot", "0"))
        assert "**The check value relates only weakly to the errors**" in md

    def test_tc_dom_chk_010_nothing_passes_and_refuses_for_nothing(self):
        args = [data("dom_check_verdicts.csv"), "--correct", "correct", "--check", "qc",
                "--accept-values", "pass", "--dim", "site=setting"]
        r = run(SCRIPT, *args)
        assert r.returncode == 0, combined(r)
        assert "site = nonepass: the check refuses 100% without lowering the error " \
               "(refused 10.0%, passed \u2013)." in report_text(r)
        ref = subprocess.run([sys.executable, "-m", "jr_domain.domaincheck"] + args,
                             capture_output=True, encoding="utf-8", cwd=REFERENCE_DIR)
        assert ref.returncode != 0 and "TypeError" in ref.stderr     # known reference defect

    def test_tc_dom_chk_011_unknown_and_missing_values(self):
        args = [data("dom_check_messy.csv"), "--correct", "correct", "--check", "distance",
                "--in-domain", "low", "--cut", "1.5", "--error-at-most", "0.2"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "| Records | 116 |" in md
        assert "Note: 4 records \u2014 correctness unknown." in md
        assert "Note: 5 records \u2014 check value missing (counted as refused)." in md
        same_report(r, "domaincheck", *args)

    def test_tc_dom_chk_012_bounds_count_patients(self):
        md = report_text(run(SCRIPT, data("dom_check_clustered.csv"), "--correct", "correct",
                             "--patient", "patient", "--check", "distance", "--in-domain", "low",
                             "--cut", "2"))
        row = [l for l in section(md, "Does the check refuse the errors?").splitlines()
               if l.startswith("| passed |")][0]
        up = float(row.strip("|").split("|")[-1])
        assert "| passed | 300 | 60 | 20.0% |" in row
        assert up > 0.242
        per = {}
        with open(data("dom_check_clustered.csv")) as fh:
            next(fh)
            for line in fh:
                _, pid, corr, _ = line.strip().split(",")
                kn = per.setdefault(pid, [0, 0])
                kn[0] += corr == "1"
                kn[1] += 1
        kn = list(per.values())
        rnd = random.Random(0)
        rates = sorted(sum(a for a, _ in d) / sum(b for _, b in d)
                       for d in (rnd.choices(kn, k=len(kn)) for _ in range(20000)))
        pos = 0.05 * (len(rates) - 1)
        lo = rates[int(pos)] + (pos - int(pos)) * (rates[int(pos) + 1] - rates[int(pos)])
        # 60 patients at the observed rate: 12 of 60 (reference: bisection)
        exact = reference_module("samplesize").upper_bound(12, 60, 0.95)
        assert up >= exact - 0.0005 and up >= 1 - lo - 0.02, (up, exact, 1 - lo)
        assert abs(up - max(exact, 1 - lo)) <= 0.02, (up, exact, 1 - lo)

    def test_tc_dom_chk_013_boot_zero_still_counts_patients(self):
        args = [data("dom_check_clustered.csv"), "--correct", "correct", "--patient", "patient",
                "--check", "distance", "--in-domain", "low", "--cut", "2", "--boot", "0"]
        r = run(SCRIPT, *args)
        exact = reference_module("samplesize").upper_bound(12, 60, 0.95)
        assert f"| passed | 300 | 60 | 20.0% | {exact:.3f} |" in report_text(r)

    def test_tc_dom_chk_014_table_of_other_cuts(self):
        md = report_text(run(SCRIPT, *sites_args("--correct", "correct", "--check", "distance",
                                                 "--in-domain", "low", "--cut", "1.0")))
        rows = [l for l in section(md, "Stricter or looser cuts").splitlines() if re.match(r"\| \d+% \|", l)]
        shares = [l.split("|")[1].strip() for l in rows]
        assert shares == ["100%", "99%", "95%", "90%", "80%", "70%", "60%", "50%"], shares

    def test_tc_dom_chk_015_no_dimensions(self):
        r = run(SCRIPT, data("dom_check_messy.csv"), "--correct", "correct", "--check", "distance",
                "--in-domain", "low", "--cut", "1.5")
        assert "**No subgroups were given**" in report_text(r)

    def test_tc_dom_chk_016_exactly_one_error_source(self):
        base = [data("dom_check_sites.csv"), "--check", "distance", "--in-domain", "low", "--cut", "1"]
        for extra in ([], ["--correct", "correct", "--pred", "pred", "--label", "label"]):
            r = run(SCRIPT, *base, *extra)
            assert r.returncode != 0
            assert "give exactly one of --correct, --pred" in combined(r)

    def test_tc_dom_chk_017_score_needs_threshold(self):
        r = run(SCRIPT, data("demo_ecg_predictions.csv"), "--score", "af_score", "--label", "af",
                "--check", "domain_distance", "--in-domain", "low", "--cut", "1")
        assert r.returncode != 0
        assert "--score needs --label and --threshold" in combined(r)

    def test_tc_dom_chk_018_needs_a_cut(self):
        r = run(SCRIPT, data("dom_check_sites.csv"), "--correct", "correct", "--check", "distance",
                "--in-domain", "low")
        assert r.returncode != 0
        assert "give --cut, --cut-on or --accept-values" in combined(r)

    def test_tc_dom_chk_019_numeric_check_needs_direction(self):
        r = run(SCRIPT, data("dom_check_sites.csv"), "--correct", "correct", "--check", "distance",
                "--cut", "1")
        assert r.returncode != 0
        assert "needs --in-domain low" in combined(r)

    def test_tc_dom_chk_020_check_column_not_in_table(self):
        r = run(SCRIPT, data("dom_check_sites.csv"), "--correct", "correct", "--check", "nope",
                "--in-domain", "low", "--cut", "1")
        assert r.returncode != 0
        assert "--check column 'nope' is not in the table" in combined(r)

    def test_tc_dom_chk_021_cut_on_without_numeric_rows(self):
        r = run(SCRIPT, data("dom_check_sites.csv"), "--correct", "correct", "--check", "distance",
                "--in-domain", "low", "--cut-on", "role=nosuchrole")
        assert r.returncode != 0
        assert "--cut-on: value 'nosuchrole' does not occur in column 'role'" in combined(r)

    def test_tc_dom_chk_022_reference_without_rows(self):
        r = run(SCRIPT, *sites_args("--correct", "correct", "--check", "distance", "--in-domain", "low",
                                    "--cut", "1", "--reference", "site=Z"))
        assert r.returncode != 0
        assert "--reference: value 'Z' does not occur in column 'site'" in combined(r)

    def test_tc_dom_chk_023_file_not_found(self):
        r = run(SCRIPT, data("dom_check_sites.csv").replace("dom_check_sites", "no_such_file"),
                "--correct", "correct", "--check", "distance", "--in-domain", "low", "--cut", "1")
        assert r.returncode != 0
        assert "not found" in combined(r)

    def test_tc_dom_chk_024_direct_rscript_blocked_without_renv(self):
        r = run_direct_rscript("repos/dom/R/jrc_dom_check.R", *demo_args())
        assert r.returncode != 0
        assert "RENV_PATHS_ROOT" in combined(r)

    def test_tc_dom_chk_025_two_patients_prove_nothing(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["patient", "ok", "qc", "site"],
                        [[f"p{i % 2}", 1, "pass", "A"] for i in range(100)])
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--check", "qc", "--accept-values", "pass",
                             "--patient", "patient", "--dim", "site", "--error-at-most", "0.05"))
        assert "| passed | 100 | 0 | 0.0% | 0.776 |" in md, md
        assert level_row(md, "site", "A")[-1] == "too few (< 59 patients)"

    def test_tc_dom_chk_026_irregular_table_stops(self, tmp_path):
        rows = [[f"p{i}", 1, "pass", '5" probe' if i == 5 else "A"] for i in range(60)]
        p = write_table(tmp_path, "t.csv", ["patient", "ok", "qc", "site"], rows)
        r = run(SCRIPT, p, "--correct", "ok", "--check", "qc", "--accept-values", "pass")
        assert r.returncode != 0
        assert "line 7 has a stray" in combined(r) and "Report written" not in combined(r)

    def test_tc_dom_chk_027_patient_column_not_in_table(self):
        r = run(SCRIPT, data("dom_check_clustered.csv"), "--correct", "correct", "--patient", "patiant",
                "--check", "distance", "--in-domain", "low", "--cut", "2")
        assert r.returncode != 0
        assert "column 'patiant' is not in the table" in combined(r)

    def test_tc_dom_chk_028_refuses_for_nothing_without_errors(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["id", "ok", "qc", "site"],
                        [[f"p{i}", 1, "blur" if i < 20 else "fine", "A"] for i in range(60)])
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--check", "qc", "--accept-values", "fine",
                             "--dim", "site"))
        assert "site = A: the check refuses 33% without lowering the error (refused 0.0%, passed 0.0%)" in md, md
        assert "no subgroup where the check refuses for nothing" not in md

    def test_tc_dom_chk_029_named_value_is_not_missing(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["id", "ok", "artefact"],
                        [[f"p{i}", 1, "blur" if i < 20 else "none"] for i in range(60)])
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--check", "artefact", "--accept-values", "none"))
        assert "| Passed | 40 (66.7%) |" in md, md
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--check", "artefact", "--accept-values", "blur"))
        assert "Note: In 'artefact', 'none' (40 records) read as missing." in md, md

    def test_tc_dom_chk_030_unknown_words_stop(self, tmp_path):
        rows = [[i, "good" if i < 50 else "bad" if i < 58 else "unsure", "AF" if i % 2 else "SR", i % 2, "pass"] for i in range(60)]
        p = write_table(tmp_path, "t.csv", ["id", "ok", "label", "score", "qc"], rows)
        qc = ["--check", "qc", "--accept-values", "pass"]
        for args in (["--correct", "ok"], ["--score", "score", "--label", "label", "--threshold", "0.5"]):
            r = run(SCRIPT, p, *args, *qc)
            assert r.returncode != 0 and "not a known yes or no word" in combined(r), combined(r)
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--correct-value", "good", *qc))
        assert "| all | 60 | 10 |" in md and "Counted as wrong in 'ok': 'bad' (8 records), 'unsure' (2 records)." in md, md
        md = report_text(run(SCRIPT, p, "--score", "score", "--label", "label", "--threshold", "0.5",
                             "--positive", "AF", *qc))
        assert "| all | 60 | 0 |" in md, md

    def test_tc_dom_chk_031_blank_patient_stops(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["pid", "ok", "qc"], [["" if i < 9 else f"p{i}", 1, "pass"] for i in range(60)])
        r = run(SCRIPT, p, "--correct", "ok", "--patient", "pid", "--check", "qc", "--accept-values", "pass")
        assert r.returncode != 0
        assert "column 'pid' has no patient identifier in 9 of 60 records" in combined(r)

    def test_tc_dom_chk_032_text_in_numeric_check_stops(self, tmp_path):
        comma = write_table(tmp_path, "c.csv", ["id", "conf", "ok"], [[i, f'"0,9{i % 10}"', 1] for i in range(50)])
        word = write_table(tmp_path, "w.csv", ["id", "conf", "ok", "role"],
                           [[i, "error" if i < 5 else 0.9, 1, "cal" if i < 25 else "test"] for i in range(50)])
        for args, n, value in (([comma, "--cut", "0.5"], 50, "'0,90'"), ([word, "--cut", "0.5"], 5, "'error'"),
                               ([word, "--cut-on", "role=cal", "--where", "role=test"], 5, "'error'")):
            r = run(SCRIPT, args[0], "--correct", "ok", "--check", "conf", "--in-domain", "high", *args[1:])
            assert r.returncode != 0
            assert f"has text where a number is expected in {n} record(s): {value}" in combined(r), combined(r)
        md = report_text(run(SCRIPT, word, "--correct", "ok", "--check", "conf", "--in-domain", "high",
                             "--cut", "0.5", "--where", "role=test"))
        assert "| Passed | 25 (100.0%) |" in md, md

    def test_tc_dom_chk_033_cuts_table_counts_patients(self, tmp_path):
        rows = [[f"p{p}", 1234.5678 + k, int(p >= 12)] for p in range(60) for k in range(5)]
        p = write_table(tmp_path, "t.csv", ["pid", "dist", "ok"], rows)
        md = report_text(run(SCRIPT, p, "--correct", "ok", "--patient", "pid", "--check", "dist",
                             "--in-domain", "low", "--cut", "2000"))
        assert "| passed | 300 | 60 | 20.0% | 0.304 |" in md, md      # 12 of 60 patients, exact (SciPy 0.3041)
        assert "| 100% | 1238.5678 | 20.0% | 0.304 | 0% |" in md, md

    def test_tc_dom_chk_034_reference_without_passed_cases(self, tmp_path):
        rows = [[i, "A", 0.9, 1] for i in range(50)] + [[i, "B", 0.1, int(i >= 101)] for i in range(100, 300)]
        rows += [[i, "C", 0.1, int(i % 2)] for i in range(300, 400)]
        p = write_table(tmp_path, "t.csv", ["id", "site", "dist", "ok"], rows)
        args = [p, "--correct", "ok", "--check", "dist", "--in-domain", "low", "--cut", "0.5",
                "--reference", "site=A", "--dim", "site"]
        md = report_text(run(SCRIPT, *args))
        assert "**No case of site=A passes the check**" in md and "Silent failure was not tested" in md, md
        assert "Silent failure \u2014" not in md, md
        md = report_text(run(SCRIPT, *args, "--error-at-most", "0.1"))
        assert "Silent failure \u2014 site = C" in md and "against a limit of 0.1" in md, md
        assert "Silent failure \u2014 site = B" not in md, md

    def test_tc_dom_chk_035_no_all_clear_without_test(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["id", "site", "ok", "qc"],
                        [[i, f"s{i // 5}" if i < 20 else "big", 1, "pass"] for i in range(60)])
        args = [p, "--correct", "ok", "--check", "qc", "--accept-values", "pass"]
        md = report_text(run(SCRIPT, *args))
        assert "No silent failure" not in md and "Subgroups were not tested for silent failure" in md, md
        md = report_text(run(SCRIPT, *args, "--dim", "site"))
        assert "No silent failure" in md and "Not tested: 4 level(s) with fewer than 10 cases." in md, md
        md = report_text(run(SCRIPT, *args, "--dim", "site", "--where", "site=s0,s1"))
        assert "No silent failure" not in md and "every level has fewer than 10 cases" in md, md

    def test_tc_dom_chk_036_empty_argument(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["id", "site", "ok", "qc", "d"],
                        [[i, "" if i < 20 else "A", 1, "" if i < 20 else "pass", 0.1] for i in range(80)])
        for args, msg in ((["--check", "qc", "--accept-values", ""], "empty argument after --accept-values"),
                          (["--check", "d", "--in-domain", "low", "--cut-on", "site="], "has an empty column or value"),
                          (["--check", "qc", "--accept-values", "pass", "--reference", "site="], "has an empty column or value")):
            r = run(SCRIPT, p, "--correct", "ok", *args)
            assert r.returncode != 0 and msg in combined(r), combined(r)
