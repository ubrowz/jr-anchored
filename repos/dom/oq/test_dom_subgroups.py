"""
OQ test suite — Operating-domain module: jrc_dom_subgroups

Maps to validation plan JR-VP-DOM-001 as follows:

  TC-DOM-SUB-001  Demo test data, frozen threshold 0.6354, 3 dimensions ->
                  exit 0, report written as <YYYYMMDD_HHMMSS>_jrc_dom_subgroups.md
  TC-DOM-SUB-002  Demo: R report equals the independent reference (prototype,
                  Python) line for line
  TC-DOM-SUB-003  Planted shifted device: cart model B (scores x0.35) ->
                  sensitivity not met, "threshold fits worse in B"; overall
                  "threshold does not fit these data"
  TC-DOM-SUB-004  Prototype fixture A / B (scores x0.6) / C (5 positives) ->
                  A met, B not met, C too few (< 29); equals reference
  TC-DOM-SUB-005  Verdict rules, one planted level each: met 290/300, not met
                  70/100, not shown (~558 needed) 93/100, not shown
                  (estimate <= limit) 88/100, too few 27/28 (left out of the
                  summary); equals reference
  TC-DOM-SUB-006  Patient-cluster bootstrap: 60 AF patients x 5 records, 12
                  patients missed on every record -> bootstrap bound below the
                  exact bound, marked, and within 0.02 of an independent
                  stdlib bootstrap (20 000 resamples)
  TC-DOM-SUB-007  --boot 0 on the same data -> exact bound 0.758, no mark,
                  equals reference
  TC-DOM-SUB-008  Numeric bands age=population:50,70 -> levels <50, 50 to <70,
                  >=70 in numeric order, dimension heading text
  TC-DOM-SUB-009  Missing dimension values -> "(missing)" level, listed last
  TC-DOM-SUB-010  Lower score = positive, semicolon table -> equals reference
  TC-DOM-SUB-011  No --dim -> whole set only, "No subgroups were given"
  TC-DOM-SUB-012  No --threshold -> non-zero exit
  TC-DOM-SUB-013  --dim column not in table -> non-zero exit
  TC-DOM-SUB-014  --dim with an unknown dimension -> non-zero exit
  TC-DOM-SUB-015  File not found -> non-zero exit
  TC-DOM-SUB-016  Direct Rscript call without RENV_PATHS_ROOT -> non-zero

Numeric references: exact bounds and verdicts from the reference (Clopper-
Pearson by bisection on the binomial CDF; the R script uses qbeta).
TC-005 "~558 needed": normal approximation for 0.93 against 0.90,
((1.644854*0.3 + 0.8416212*sqrt(0.93*0.07)) / 0.03)^2 = 557.3 -> 558.
TC-006 exact lower bound for 240 / 300 records: qbeta(0.05, 240, 61) = 0.758.
"""
import random
import re
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from conftest import (run, combined, data, report_path, report_text, same_report,
                      run_direct_rscript)

SCRIPT = "jrc_dom_subgroups.R"


def demo_args():
    return [data("demo_ecg_predictions.csv"), "--score", "af_score", "--label", "af",
            "--patient", "patient_id", "--where", "role=test", "--threshold", "0.6354",
            "--sensitivity-at-least", "0.90", "--specificity-at-least", "0.90",
            "--dim", "cart_model=device", "--dim", "site=setting",
            "--dim", "age=population:50,70"]


def summary_row(md, first):
    for line in md.splitlines():
        if line.startswith(f"| {first} |"):
            return [c.strip() for c in line.strip("|").split("|")]
    return None


class TestDomSubgroups:

    def test_tc_dom_sub_001_demo_happy_path(self):
        r = run(SCRIPT, *demo_args())
        assert r.returncode == 0, combined(r)
        p = report_path(r)
        assert p and re.search(r"\d{8}_\d{6}_jrc_dom_subgroups\.md$", p), p
        md = report_text(r)
        assert md.startswith("# Subgroup report: demo_ecg_predictions.csv")
        assert "| Frozen threshold | positive if score >= 0.6354 |" in md

    def test_tc_dom_sub_002_demo_equals_reference(self):
        args = demo_args()
        r = run(SCRIPT, *args)
        same_report(r, "subgroups", *args)

    def test_tc_dom_sub_003_planted_shifted_device(self):
        md = report_text(run(SCRIPT, *demo_args()))
        row = summary_row(md, "cart_model = B")
        assert row and row[2] == "0 / 85 = 0.000" and row[4] == "**not met**", row
        assert summary_row(md, "cart_model = A")[4] == "met"
        assert "threshold fits worse in B (sensitivity 0.000, AUROC 0.999)" in md
        assert "**All records: the threshold does not fit these data.**" in md

    def test_tc_dom_sub_004_prototype_fixture(self):
        args = [data("dom_shift_devices.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--threshold", "0.52",
                "--sensitivity-at-least", "0.90", "--specificity-at-least", "0.90",
                "--dim", "device=device", "--boot", "0"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert summary_row(md, "device = A")[4] == "met"
        assert summary_row(md, "device = B")[4] == "**not met**"
        assert summary_row(md, "device = C")[4] == "too few (< 29)"
        assert "device: sensitivity not met in 1 of 3 levels" in md
        assert "threshold fits worse in B" in md
        same_report(r, "subgroups", *args)

    def test_tc_dom_sub_005_verdict_rules(self):
        args = [data("dom_verdicts.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--threshold", "0.5",
                "--sensitivity-at-least", "0.90", "--dim", "device=device"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert summary_row(md, "device = met")[4] == "met"
        assert summary_row(md, "device = notmet")[4] == "**not met**"
        assert summary_row(md, "device = needed")[4] == "not shown (~558 needed)"
        assert summary_row(md, "device = atlimit")[4] == "not shown (estimate \u2264 limit)"
        assert summary_row(md, "device = toofew") is None          # not judged
        assert "1 of 5 levels has fewer than 29 positives" in md
        assert "| toofew | 78 | 28 |" in md                          # listed per dimension
        same_report(r, "subgroups", *args)

    def test_tc_dom_sub_006_cluster_bootstrap(self):
        r = run(SCRIPT, data("dom_clustered.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--threshold", "0.5", "--sensitivity-at-least", "0.70")
        md = report_text(r)
        row = summary_row(md, "**all records**")
        assert row[2] == "240 / 300 = 0.800", row
        assert row[3].endswith("\u1d47"), row
        r_boot = float(row[3].rstrip("\u1d47"))
        assert r_boot < 0.758
        assert "Bounds marked \u1d47 come from the patient-cluster bootstrap" in md
        # independent stdlib bootstrap over patients (20 000 resamples)
        per = {}
        with open(data("dom_clustered.csv")) as fh:
            next(fh)
            for line in fh:
                _, pid, _, y, sc = line.strip().split(",")
                if y == "1":
                    kn = per.setdefault(pid, [0, 0])
                    kn[0] += float(sc) >= 0.5
                    kn[1] += 1
        kn = list(per.values())
        rnd = random.Random(0)
        rates = []
        for _ in range(20000):
            d = rnd.choices(kn, k=len(kn))
            rates.append(sum(a for a, _ in d) / sum(b for _, b in d))
        rates.sort()
        pos = 0.05 * (len(rates) - 1)                  # linear (type 7) quantile
        lo = rates[int(pos)] + (pos - int(pos)) * (rates[int(pos) + 1] - rates[int(pos)])
        assert abs(r_boot - lo) <= 0.02, (r_boot, lo)

    def test_tc_dom_sub_007_exact_only_with_boot_zero(self):
        args = [data("dom_clustered.csv"), "--score", "score", "--label", "y",
                "--patient", "patient", "--threshold", "0.5", "--sensitivity-at-least", "0.70",
                "--boot", "0"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert summary_row(md, "**all records**")[3] == "0.758"
        assert "\u1d47" not in md
        same_report(r, "subgroups", *args)

    def test_tc_dom_sub_008_numeric_bands(self):
        md = report_text(run(SCRIPT, *demo_args()))
        assert "### age \u2014 population: 4. Population and case mix" in md
        per = md.split("### age", 1)[1]
        i1, i2, i3 = per.index("| <50 |"), per.index("| 50 to <70 |"), per.index("| >=70 |")
        assert i1 < i2 < i3

    def test_tc_dom_sub_009_missing_level_last(self):
        md = report_text(run(SCRIPT, data("dom_messy.csv"), "--score", "distance",
                             "--label", "label", "--positive", "yes", "--lower-is-positive",
                             "--threshold", "0.1", "--sensitivity-at-least", "0.8",
                             "--dim", "age=population:40,60", "--boot", "0"))
        per = md.split("### age", 1)[1].split("##", 1)[0]
        levels = [l.split("|")[1].strip() for l in per.splitlines() if l.startswith("| ") and "---" not in l][1:]
        assert levels == ["<40", "40 to <60", ">=60", "(missing)"], levels

    def test_tc_dom_sub_010_lower_is_positive_equals_reference(self):
        args = [data("dom_messy.csv"), "--score", "distance", "--label", "label",
                "--positive", "yes", "--lower-is-positive", "--patient", "patient",
                "--where", "role=test", "--threshold", "0.14",
                "--sensitivity-at-least", "0.80", "--specificity-at-least", "0.80",
                "--dim", "age=population:40,60"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "| Frozen threshold | positive if score <= 0.14 |" in md
        same_report(r, "subgroups", *args)

    def test_tc_dom_sub_011_no_dimensions(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--threshold", "5", "--sensitivity-at-least", "0.9")
        assert r.returncode == 0, combined(r)
        assert "**No subgroups were given**" in report_text(r)

    def test_tc_dom_sub_012_threshold_required(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y")
        assert r.returncode != 0
        assert "--threshold" in combined(r)

    def test_tc_dom_sub_013_dim_column_not_in_table(self):
        r = run(SCRIPT, data("dom_ranks.csv"), "--score", "score", "--label", "y",
                "--threshold", "5", "--dim", "device=device")
        assert r.returncode != 0
        assert "--dim column 'device' is not in the table" in combined(r)

    def test_tc_dom_sub_014_unknown_dimension(self):
        r = run(SCRIPT, data("dom_shift_devices.csv"), "--score", "score", "--label", "y",
                "--threshold", "0.5", "--dim", "device=hardware")
        assert r.returncode != 0
        assert "dimension must be one of" in combined(r)

    def test_tc_dom_sub_015_file_not_found(self):
        r = run(SCRIPT, data("dom_ranks.csv").replace("dom_ranks", "no_such_file"),
                "--score", "score", "--label", "y", "--threshold", "5")
        assert r.returncode != 0
        assert "not found" in combined(r)

    def test_tc_dom_sub_016_direct_rscript_blocked_without_renv(self):
        r = run_direct_rscript("repos/dom/R/jrc_dom_subgroups.R", *demo_args())
        assert r.returncode != 0
        assert "RENV_PATHS_ROOT" in combined(r)
