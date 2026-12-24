"""
OQ test suite — Operating-domain module: jrc_dom_threshold

Maps to validation plan JR-VP-DOM-001 as follows:

  TC-DOM-THR-001  Demo calibration data, both claims -> exit 0, certificate
                  written as <YYYYMMDD_HHMMSS>_jrc_dom_threshold.md in the
                  output folder, hand-over comment with the threshold
  TC-DOM-THR-002  Demo calibration data: R report equals the independent
                  reference (prototype, Python) line for line
  TC-DOM-THR-003  Rule = sample-size rule: 100 positives scored 1..100,
                  sensitivity >= 0.90 -> 4 misses allowed, threshold 5
  TC-DOM-THR-004  Specificity side: 200 negatives -> 12 flagged allowed, and
                  exactly 12 negatives at or above the threshold (188 / 200)
  TC-DOM-THR-005  11 positives -> no threshold; at least 29 needed
  TC-DOM-THR-006  40 positive records from 20 patients -> patients counted,
                  no threshold (20 < 29)
  TC-DOM-THR-007  Guarantee by simulation: 400 calibration sets of 80 uniform
                  positives, true sensitivity 1 - t >= 0.90 in >= 93 % (rule
                  run in the reference; TC-008 shows R gives the same
                  thresholds)
  TC-DOM-THR-008  R threshold equals the reference on 20 simulated sets
  TC-DOM-THR-009  Lower score = positive, semicolon-separated table, yes/no
                  labels -> "positive if score <= ...", equals reference
  TC-DOM-THR-010  Claims that cannot both be certified -> "No threshold
                  carries both guarantees", equals reference
  TC-DOM-THR-011  Missing and non-numeric scores left out and reported
  TC-DOM-THR-012  Stability range reported with --boot; absent with --boot 0
  TC-DOM-THR-013  No arguments -> non-zero exit, usage
  TC-DOM-THR-014  File not found -> non-zero exit
  TC-DOM-THR-015  --score column not in table -> non-zero exit
  TC-DOM-THR-016  No claim given -> non-zero exit
  TC-DOM-THR-017  Claim out of (0, 1) -> non-zero exit
  TC-DOM-THR-018  --where column not in table -> non-zero exit
  TC-DOM-THR-019  Direct Rscript call without RENV_PATHS_ROOT -> non-zero
  TC-DOM-THR-020  Specificity threshold as printed, applied to the demo
                  calibration negatives -> flags exactly the certified 64
  TC-DOM-THR-021  Scores with 15 digits, both sides: the printed threshold,
                  read back, misses / flags exactly the certified number
  TC-DOM-THR-022  Labels AF / SR without --positive -> stop that names them;
                  with --positive AF the other labels are listed as counted
                  negative
  TC-DOM-THR-023  Blank patient identifiers -> stop with their number;
                  accepted when a filter leaves them out
  TC-DOM-THR-024  --where with one value that does not occur -> stop that
                  names it and the values present
  TC-DOM-THR-025  Confidence 0.975 and 0.999 printed as 97.5% and 99.9%
  TC-DOM-THR-026  Confidence of every candidate threshold = binomial tail
                  (Python), rounded down
  TC-DOM-THR-027  Output folder with a space -> the report's SHA-256 is in the
                  run log
  TC-DOM-THR-028  --where with an empty value or column -> stop; it does not
                  select the rows where the column is blank

Numeric references (TC-003/004), exact one-sided 95 % Clopper-Pearson upper
bound on the error rate, n = 100: f = 4 -> qbeta(0.95, 5, 96) = 0.0892 <= 0.10,
f = 5 -> qbeta(0.95, 6, 95) = 0.1023 > 0.10, so 4 misses allowed; the
threshold is the 5th lowest positive score, 5. n = 200 negatives: 12 allowed
(reference samplesize.max_failures(200, 0.10) = 12).
"""
import csv
import hashlib
import math
import os
import random
import re
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from conftest import (run, combined, data, report_path, report_text, same_report, write_table,
                      reference_module, run_direct_rscript, run_log)

SCRIPT = "jrc_dom_threshold.R"


def demo_args():
    return [data("demo_ecg_predictions.csv"), "--score", "af_score", "--label", "af",
            "--patient", "patient_id", "--where", "role=calibration",
            "--sensitivity-at-least", "0.90", "--specificity-at-least", "0.90"]


class TestDomThreshold:

    def test_tc_dom_thr_001_demo_happy_path(self):
        r = run(SCRIPT, *demo_args())
        assert r.returncode == 0, combined(r)
        p = report_path(r)
        assert p and re.fullmatch(r"\d{8}_\d{6}_jrc_dom_threshold\.md", os.path.basename(p)), p
        md = report_text(r)
        assert md.startswith("# Threshold certificate: demo_ecg_predictions.csv")
        assert "**Certified threshold: positive if score >= 0.6354.**" in md
        assert "<!-- jr-dom-threshold: 0.6354 -->" in md

    def test_tc_dom_thr_002_demo_equals_reference(self):
        args = demo_args()
        r = run(SCRIPT, *args)
        assert r.returncode == 0, combined(r)
        same_report(r, "threshold", *args, written_step=True)

    def test_tc_dom_thr_003_rule_matches_sample_size(self):
        ss = reference_module("samplesize")
        assert ss.max_failures(100, 0.10) == 4
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--sensitivity-at-least", "0.90", "--boot", "0")
        md = report_text(r)
        assert "**Certified threshold: positive if score >= 5.** At most 4 of 100 calibration positives missed." in md, md
        assert "At this threshold the calibration sensitivity is 96 / 100 = 0.960." in md, md

    def test_tc_dom_thr_004_specificity_side(self):
        ss = reference_module("samplesize")
        assert ss.max_failures(200, 0.10) == 12
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--specificity-at-least", "0.90", "--boot", "0")
        md = report_text(r)
        assert "At most 12 of 200 calibration negatives flagged." in md, md
        # exactly the allowed 12 negatives are flagged at the certified threshold
        assert "At this threshold the calibration specificity is 188 / 200 = 0.940." in md, md

    def test_tc_dom_thr_005_too_few_positives(self):
        r = run(SCRIPT, data("dom_few_pos.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--sensitivity-at-least", "0.90", "--boot", "0")
        assert r.returncode == 0, combined(r)
        md = report_text(r)
        assert "**No threshold can guarantee this.**" in md
        assert "At least 29 independent positives are needed" in md

    def test_tc_dom_thr_006_patients_counted_once(self):
        args = [data("dom_paired_pos.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--sensitivity-at-least", "0.90", "--boot", "0"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "The 40 calibration positives come from 20 patients." in md, md
        assert "**No threshold can guarantee this.**" in md, md
        same_report(r, "threshold", *args)

    def test_tc_dom_thr_007_guarantee_holds_in_simulation(self):
        th = reference_module("threshold")
        m = reference_module("metrics")
        rnd = random.Random(1)
        ok = runs = 0
        for _ in range(400):
            cs = [m.Case(rnd.random(), True, f"p{i}", {}) for i in range(80)]
            s = th.sens_side(cs, 0.90, 0.95)
            if s.threshold is not None:
                runs += 1
                ok += (1 - s.threshold) >= 0.90
        assert runs == 400
        assert ok / runs >= 0.93, ok / runs

    def test_tc_dom_thr_008_r_equals_reference_on_simulated_sets(self):
        th = reference_module("threshold")
        m = reference_module("metrics")
        rows = {}
        with open(data("dom_sim_sets.csv")) as fh:
            next(fh)
            for line in fh:
                pid, st, y, sc = line.strip().split(",")
                rows.setdefault(st, []).append(float(sc))
        for st, scores in rows.items():
            ref = th.sens_side([m.Case(x, True, f"p{i}", {}) for i, x in enumerate(scores)], 0.90, 0.95)
            r = run(SCRIPT, data("dom_sim_sets.csv"), "--score", "score", "--label", "y",
                    "--patient", "patient", "--where", f"set={st}",
                    "--sensitivity-at-least", "0.90", "--boot", "0")
            mt = re.search(r"<!-- jr-dom-threshold: (\S+) -->", report_text(r))
            assert mt, combined(r)
            assert float(mt.group(1)) == ref.threshold, (st, mt.group(1), ref.threshold)

    def test_tc_dom_thr_009_lower_is_positive_semicolon_table(self):
        args = [data("dom_messy.csv"), "--score", "distance", "--label", "label",
                "--positive", "yes", "--lower-is-positive", "--patient", "patient",
                "--where", "role=calibration", "--sensitivity-at-least", "0.80", "--boot", "0"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "| Score direction | lower score = positive |" in md
        assert "**Certified threshold: positive if score <= 0.14.**" in md, md
        same_report(r, "threshold", *args)

    def test_tc_dom_thr_010_claims_cannot_both_be_certified(self):
        args = [data("dom_messy.csv"), "--score", "distance", "--label", "label",
                "--positive", "yes", "--lower-is-positive", "--patient", "patient",
                "--sensitivity-at-least", "0.90", "--specificity-at-least", "0.90", "--boot", "0"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "No threshold carries both guarantees on this calibration set" in md, md
        assert "<!-- jr-dom-threshold" not in md
        same_report(r, "threshold", *args, written_step=True)

    def test_tc_dom_thr_011_missing_and_non_numeric_left_out(self):
        r = run(SCRIPT, data("dom_messy.csv"), "--score", "distance", "--label", "label",
                "--positive", "yes", "--lower-is-positive", "--sensitivity-at-least", "0.80",
                "--boot", "0")
        md = report_text(r)
        assert "| Records used | 397 |" in md, md
        assert "Left out: 2 records (score or label missing)." in md, md
        assert "Left out: 1 records (score not a number)." in md, md

    def test_tc_dom_thr_012_stability_range(self):
        r = run(SCRIPT, *demo_args(), "--boot", "200")
        md = report_text(r)
        m = re.findall(r"Stability: .*resampled \(200 times\), the certified threshold lies between "
                       r"(\S+) and (\S+) in 90 % of resamples\.", md)
        assert len(m) == 2, md
        for a, b in m:
            assert 0 < float(a) <= float(b) < 1
        r0 = run(SCRIPT, *demo_args(), "--boot", "0")
        assert "Stability:" not in report_text(r0)

    def test_tc_dom_thr_013_no_arguments(self):
        r = run(SCRIPT)
        assert r.returncode != 0
        assert "Usage" in combined(r) or "required" in combined(r)

    def test_tc_dom_thr_014_file_not_found(self):
        r = run(SCRIPT, data("dom_ranks.csv").replace("dom_ranks", "no_such_file"),
                "--score", "score", "--label", "y", "--sensitivity-at-least", "0.9")
        assert r.returncode != 0
        assert "not found" in combined(r)

    def test_tc_dom_thr_015_column_not_in_table(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "nope", "--label", "y",
                "--sensitivity-at-least", "0.9")
        assert r.returncode != 0
        assert "column 'nope' not in" in combined(r)

    def test_tc_dom_thr_016_no_claim(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y")
        assert r.returncode != 0
        assert "--sensitivity-at-least and/or --specificity-at-least" in combined(r)

    def test_tc_dom_thr_017_claim_out_of_range(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--sensitivity-at-least", "1.2")
        assert r.returncode != 0
        assert "strictly between 0 and 1" in combined(r)

    def test_tc_dom_thr_018_where_column_not_in_table(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--where", "role=calibration", "--sensitivity-at-least", "0.9")
        assert r.returncode != 0
        assert "--where column 'role' is not in the table" in combined(r)

    def test_tc_dom_thr_019_direct_rscript_blocked_without_renv(self):
        r = run_direct_rscript("repos/dom/R/jrc_dom_threshold.R", *demo_args())
        assert r.returncode != 0
        assert "RENV_PATHS_ROOT" in combined(r)

    def test_tc_dom_thr_020_printed_specificity_threshold_holds(self):
        r = run(SCRIPT, data("demo_ecg_predictions.csv"), "--score", "af_score", "--label", "af",
                "--patient", "patient_id", "--where", "role=calibration",
                "--specificity-at-least", "0.90", "--boot", "0")
        md = report_text(r)
        shown = float(re.search(r"\*\*Certified threshold: positive if score >= (\S+?)\.\*\*", md).group(1))
        handed = float(re.search(r"<!-- jr-dom-threshold: (\S+) -->", md).group(1))
        assert shown == handed
        with open(data("demo_ecg_predictions.csv")) as fh:
            neg = [float(x["af_score"]) for x in csv.DictReader(fh)
                   if x["role"] == "calibration" and x["af"] == "0"]
        assert "At most 64 of 789 calibration negatives flagged." in md, md
        assert sum(x >= shown for x in neg) == 64

    def test_tc_dom_thr_021_printed_threshold_with_full_precision(self, tmp_path):
        rnd = random.Random(3)
        pos = [0.9999 + rnd.random() * 1e-9 for _ in range(100)]
        neg = [0.9999 - rnd.random() * 1e-9 for _ in range(200)]
        rows = [[f"p{i}", y, repr(x)] for i, (y, x) in
                enumerate([(1, x) for x in pos] + [(0, x) for x in neg])]
        p = write_table(tmp_path, "precise.csv", ["patient", "y", "score"], rows)
        for flag, count in (("--sensitivity-at-least", lambda t: sum(x < t for x in pos) == 4),
                            ("--specificity-at-least", lambda t: sum(x >= t for x in neg) == 12)):
            md = report_text(run(SCRIPT, p, "--score", "score", "--label", "y",
                                 "--patient", "patient", flag, "0.90", "--boot", "0"))
            t = float(re.search(r"<!-- jr-dom-threshold: (\S+) -->", md).group(1))
            assert count(t), (flag, t)

    def test_tc_dom_thr_022_unknown_label_stops(self, tmp_path):
        rows = [[i, 0.6 + i / 200, "AF"] for i in range(40)] + [[i, i / 200, "SR"] for i in range(40, 80)]
        rows += [[i, 0.2, "unknown"] for i in range(80, 85)]
        p = write_table(tmp_path, "t.csv", ["id", "score", "label"], rows)
        args = [p, "--score", "score", "--label", "label", "--specificity-at-least", "0.90", "--boot", "0"]
        r = run(SCRIPT, *args)
        assert r.returncode != 0
        assert "not a known yes or no word: 'AF', 'SR', 'unknown'" in combined(r)
        md = report_text(run(SCRIPT, *args, "--positive", "AF"))
        assert "| Positive / negative records | 40 / 45 |" in md, md
        assert "Counted as negative in 'label': 'SR' (40 records), 'unknown' (5 records)." in md, md
        r = run(SCRIPT, *args, "--positive", "AFib")
        assert r.returncode != 0 and "--positive 'AFib' does not occur in column 'label'" in combined(r)

    def test_tc_dom_thr_023_blank_patient_stops(self, tmp_path):
        rows = [["" if i < 30 else f"p{i}", 0.5 + i / 200, 1, "a" if i < 30 else "b"] for i in range(70)]
        p = write_table(tmp_path, "t.csv", ["pid", "score", "label", "part"], rows)
        args = [p, "--score", "score", "--label", "label", "--patient", "pid", "--sensitivity-at-least", "0.90",
                "--boot", "0"]
        r = run(SCRIPT, *args)
        assert r.returncode != 0
        assert "column 'pid' has no patient identifier in 30 of 70 records" in combined(r)
        assert "| Patients | 40 |" in report_text(run(SCRIPT, *args, "--where", "part=b"))

    def test_tc_dom_thr_024_where_value_not_in_table(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["site", "score", "label"],
                        [["Zurich" if i % 2 else "Bern", 0.9, 1] for i in range(60)])
        r = run(SCRIPT, p, "--score", "score", "--label", "label", "--sensitivity-at-least", "0.80",
                "--where", "site=Zurich,Geneva")
        assert r.returncode != 0
        assert "--where: value 'Geneva' does not occur in column 'site'; it has 'Bern', 'Zurich'" in combined(r)

    def test_tc_dom_thr_025_confidence_not_rounded_up(self):
        for c, txt in (("0.975", "97.5%"), ("0.999", "99.9%")):
            md = report_text(run(SCRIPT, *demo_args(), "--confidence", c, "--boot", "0"))
            assert f"| Confidence | one-sided {txt} |" in md and f"With {txt} confidence" in md, md

    def test_tc_dom_thr_026_candidate_confidence(self):
        md = report_text(run(SCRIPT, *demo_args(), "--boot", "0"))
        n_pos, n_neg = (int(v) for v in re.search(r"negative records \| (\d+) / (\d+)", md).groups())
        n_checked = 0
        for what, n in (("Sensitivity", n_pos), ("Specificity", n_neg)):
            part = md.split(f"## {what} at least 0.9")[1].split("\n## ")[0]
            for j, shown in re.findall(r"^\| [^|]*\| (\d+) \| [^|]+ \| [01]\.\d{3} \| (\S+) \|$", part, re.M):
                conf = 1 - sum(math.comb(n, i) * 0.1 ** i * 0.9 ** (n - i) for i in range(int(j) + 1))
                want = ">99.9%" if conf > 0.999 else f"{math.floor(conf * 1000) / 10:.1f}%"
                assert shown == want, (what, j, conf, shown)
                n_checked += 1
        assert n_checked >= 10, md

    def test_tc_dom_thr_027_output_hash_with_space(self, tmp_path, monkeypatch):
        folder = tmp_path / "out dir's"
        folder.mkdir()
        monkeypatch.setenv("JR_OUT_DIR", str(folder))
        r = run(SCRIPT, *demo_args(), "--boot", "0")
        assert "could not hash" not in combined(r), combined(r)
        report = next(folder.glob("*_jrc_dom_threshold.md"))
        with open(run_log(), encoding="utf-8", errors="replace") as fh:
            assert any(hashlib.sha256(report.read_bytes()).hexdigest() in line and report.name in line
                       for line in fh)

    def test_tc_dom_thr_028_empty_filter_value(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["role", "score", "label"],
                        [["" if i < 60 else "cal", 0.9 if i % 2 else 0.1, i % 2] for i in range(160)])
        for w in ("role=", 'role=""', "role=cal,,x", "=cal"):
            r = run(SCRIPT, p, "--score", "score", "--label", "label", "--where", w, "--sensitivity-at-least", "0.80")
            assert r.returncode != 0 and "has an empty column or value" in combined(r), (w, combined(r))
