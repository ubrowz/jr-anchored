"""
OQ test suite — Operating-domain module: jrc_dom_profile

Maps to validation plan JR-VP-DOM-001 as follows:

  TC-DOM-PRO-001  Demo data, 5 dimensions, claim >= 0.90 expecting 0.95 ->
                  exit 0, report written as <YYYYMMDD_HHMMSS>_jrc_dom_profile.md;
                  equals the independent reference (prototype, Python) except
                  the claim status, which deviates by decision (TC-023)
  TC-DOM-PRO-002  Planted coincidence in the demo: cart model C only at site 3
                  -> "cart_model 'C' and site '3' almost coincide (100% and
                  100% overlap, 400 records)"
  TC-DOM-PRO-003  Counts (prototype fixture): 370 records, 185 patients, 37
                  positive records, 37 positive patients; device A 100 / 50
  TC-DOM-PRO-004  Device A / site 1 coincide, reported once; no clean
                  contrast (B and C each at two sites)
  TC-DOM-PRO-005  Nested levels: operators O1, O2 only on machine E6 -> clean
                  contrast; none inside the catch-all level 'Other'; equals
                  reference
  TC-DOM-PRO-006  Bands age=population:50,70 -> <50, 50 to <70, >=70 in
                  order, summing to all records
  TC-DOM-PRO-007  Claim status: every device level "cannot prove"; floor 29
                  and planned 203 equal the reference sample-size functions
  TC-DOM-PRO-008  Missing device value -> "(missing)" level of 1; rare site
                  '9' flagged; unrecorded dimensions listed (operator yes,
                  device no); equals reference
  TC-DOM-PRO-009  Semicolon table, header with spaces, 'nan' as missing,
                  --positive-contains, --claim-at-most; equals reference
  TC-DOM-PRO-010  30 levels -> 24 largest plus "(other, 6 levels)", finding;
                  equals reference
  TC-DOM-PRO-011  Cramer's V device x site equals an independent stdlib
                  computation to 2 decimals
  TC-DOM-PRO-012  Several records per patient -> counting finding (up to 2,
                  median 2)
  TC-DOM-PRO-013  No positive case for the given value -> finding
  TC-DOM-PRO-014  No --dim -> non-zero exit
  TC-DOM-PRO-015  Claim without --expected -> non-zero exit
  TC-DOM-PRO-016  Claim without --label -> non-zero exit
  TC-DOM-PRO-017  --label without --positive / --positive-contains -> non-zero
  TC-DOM-PRO-018  Column not in table -> non-zero exit, columns listed
  TC-DOM-PRO-019  --dim with an unknown dimension -> non-zero exit
  TC-DOM-PRO-020  Expected rate not better than the limit -> non-zero exit
  TC-DOM-PRO-021  File not found -> non-zero exit
  TC-DOM-PRO-022  Direct Rscript call without RENV_PATHS_ROOT -> non-zero
  TC-DOM-PRO-023  Claim-status boundaries (claim >= 0.90 expecting 0.95):
                  28 cannot prove, 29 underpowered, 95 underpowered, 202
                  underpowered, 203 enough
  TC-DOM-PRO-024  Failure-rate claim <= 0.05 expecting 0.01 -> floor 59
                  (0 failures in 59 proves <= 0.05), planned size from the
                  reference plan
  TC-DOM-PRO-025  Irregular table (trailing commas) -> stops, no report
  TC-DOM-PRO-026  40 small sites pooled as "(other, 40 levels)" -> not
                  "enough"; each is counted as "cannot prove"
  TC-DOM-PRO-027  --positive with a quoted value that contains a comma
  TC-DOM-PRO-028  Blank patient identifiers, or one of two --positive values
                  absent -> stop
  TC-DOM-PRO-029  Empty --positive -> stop; blank labels do not count as
                  positive

Claim status (deviation from the prototype, decided 2026-12-23): the
prototype's "minimum only" used samplesize.plan n_minimum (89 for 0.90 /
0.95), which is not monotone: with exactly the expected 5 % misses, rounded,
0.90 is proved at n = 89-90 but not at 91-102, 110-115. The script uses the
zero-miss floor (29 = first n with 0.05^(1/n) >= 0.90, the exact lower
bound at n / n; ln 0.05 / ln 0.90 = 28.4 -> 29), the
"too few (< 29)" of jrc_dom_subgroups.

Numeric references: the reference implementation (counts, confounding
shares, plan sizes by bisection-based Clopper-Pearson); TC-011 recomputes
Cramer's V from the CSV with the standard library.
"""
import csv
import math
import re
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from conftest import (run, combined, data, report_path, report_text, same_report, write_table,
                      reference_module, run_direct_rscript)

SCRIPT = "jrc_dom_profile.R"


def demo_args():
    return [data("demo_ecg_predictions.csv"), "--patient", "patient_id", "--label", "af",
            "--positive", "1", "--dim", "cart_model=device", "--dim", "site=setting",
            "--dim", "age=population:50,70", "--dim", "sex=population", "--dim", "role",
            "--claim-at-least", "0.90", "--expected", "0.95"]


def coin_args(name="dom_profile_coincide.csv", *extra):
    return [data(name), "--patient", "pid", "--label", "label", "--positive", "AF",
            "--dim", "device=device", "--dim", "site=setting", "--dim", "age=population:50,70", *extra]


def level_rows(md, dim):
    per = md.split(f"### {dim}", 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
    rows = [[c.strip() for c in l.strip("|").split("|")] for l in per.splitlines() if l.startswith("| ")]
    return {r[0]: r for r in rows[2:]}


def findings(md):
    return md.split("## Findings", 1)[1].split("\n## ", 1)[0]


class TestDomProfile:

    def test_tc_dom_pro_001_demo_equals_reference(self):
        args = demo_args()
        r = run(SCRIPT, *args)
        assert r.returncode == 0, combined(r)
        assert re.search(r"\d{8}_\d{6}_jrc_dom_profile\.md$", report_path(r))
        same_report(r, "profiler", *args, claim_status_deviates=True)

    def test_tc_dom_pro_002_demo_planted_coincidence(self):
        f = findings(report_text(run(SCRIPT, *demo_args())))
        assert "cart_model 'C' and site '3' almost coincide (100% and 100% overlap, 400 records)." in f, f

    def test_tc_dom_pro_003_counts(self):
        md = report_text(run(SCRIPT, *coin_args()))
        assert "| Records | 370 |" in md
        assert "| Patients | 185 (records per patient: median 2, max 2) |" in md
        assert "| Positive records | 37 (10.0%) |" in md
        assert "| Positive patients | 37 |" in md
        assert level_rows(md, "device")["A"][1:3] == ["100", "50"]

    def test_tc_dom_pro_004_coincide_once_no_contrast(self):
        f = findings(report_text(run(SCRIPT, *coin_args())))
        co = [l for l in f.splitlines() if "almost coincide" in l]
        assert len(co) == 1 and "device 'A'" in co[0] and "site '1'" in co[0], co
        assert "### Clean contrasts" not in f

    def test_tc_dom_pro_005_nested_contrast(self):
        args = [data("dom_profile_nested.csv"), "--dim", "op=operator", "--dim", "machine=device"]
        r = run(SCRIPT, *args)
        f = findings(report_text(r))
        assert "op 'O1', 'O2' both occur with machine 'E6'." in f, f
        assert "machine 'S10', 'Other'" not in f and "with op 'Other'" not in f
        same_report(r, "profiler", *args)

    def test_tc_dom_pro_006_bands(self):
        md = report_text(run(SCRIPT, *coin_args()))
        lv = level_rows(md, "age")
        assert list(lv) == ["<50", "50 to <70", ">=70"], list(lv)
        assert sum(int(r[1]) for r in lv.values()) == 370

    def test_tc_dom_pro_007_claim_status(self):
        assert reference_module("samplesize").plan(0.90, 0.95, "at_least").n_planned == 203
        assert reference_module("metrics").zero_miss_minimum(0.90) == 29
        md = report_text(run(SCRIPT, *coin_args("dom_profile_coincide.csv", "--claim-at-least", "0.90",
                                                "--expected", "0.95")))
        assert "A subgroup needs at least 29 positive patients to prove it at all, and 203 for 80% probability of success." in md
        assert all(r[-1] == "cannot prove" for r in level_rows(md, "device").values())
        assert "'device': the claim cannot be proved in" in findings(md)

    def test_tc_dom_pro_008_missing_rare_unrecorded(self):
        args = coin_args("dom_profile_quirks.csv")
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert level_rows(md, "device")["(missing)"][1] == "1"
        f = findings(md)
        assert "'site' has rare values: '9' (1 record)." in f, f
        un = [l for l in f.splitlines() if "Not recorded, so not validatable" in l][0]
        assert "3. Operator" in un and "1. Device" not in un
        same_report(r, "profiler", *args)

    def test_tc_dom_pro_009_semicolon_contains_claim_at_most(self):
        args = [data("dom_profile_contains.csv"), "--patient", "Patient_num", "--label", "scp_codes",
                "--positive-contains", "'AFIB'", "--dim", "Operator=operator", "--dim", "Machine=device",
                "--claim-at-most", "0.10", "--expected", "0.03"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "| Positive class | 'scp_codes' contains \"'AFIB'\" |" in md
        assert "| Op. 1 |" in md and "| E6 |" in md and "| (missing) |" in md
        same_report(r, "profiler", *args, claim_status_deviates=True)

    def test_tc_dom_pro_010_many_levels(self):
        args = [data("dom_profile_many.csv"), "--dim", "reader=operator", "--dim", "site=setting"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "'reader' has 30 levels; only the 24 largest are shown." in md
        lv = level_rows(md, "reader")
        assert len(lv) == 25 and "(other, 6 levels)" in lv
        assert lv["(other, 6 levels)"][1] == "21"          # sizes 6 + 5 + ... + 1
        same_report(r, "profiler", *args)

    def test_tc_dom_pro_011_cramers_v(self):
        md = report_text(run(SCRIPT, *coin_args()))
        m = re.search(r"\| device \| site \| (\d\.\d\d) \|", md)
        assert m, md
        tab = {}
        with open(data("dom_profile_coincide.csv")) as fh:
            for row in csv.DictReader(fh):
                tab.setdefault(row["device"], {}).setdefault(row["site"], 0)
                tab[row["device"]][row["site"]] += 1
        xs = list(tab); ys = sorted({y for c in tab.values() for y in c})
        n = sum(sum(c.values()) for c in tab.values())
        rs = {x: sum(tab[x].values()) for x in xs}
        cs = {y: sum(tab[x].get(y, 0) for x in xs) for y in ys}
        chi2 = sum((tab[x].get(y, 0) - rs[x] * cs[y] / n) ** 2 / (rs[x] * cs[y] / n) for x in xs for y in ys)
        v = math.sqrt(chi2 / (n * (min(len(xs), len(ys)) - 1)))
        assert m.group(1) == f"{v:.2f}", (m.group(1), v)

    def test_tc_dom_pro_012_records_per_patient_finding(self):
        f = findings(report_text(run(SCRIPT, *coin_args())))
        assert "Patients have up to 2 records each (median 2). Count patients, not records" in f

    def test_tc_dom_pro_013_no_positive_found(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"), "--label", "label", "--positive", "XYZ",
                "--dim", "device=device")
        assert "No positive cases found in column 'label'." in report_text(r)

    def test_tc_dom_pro_014_dim_required(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"))
        assert r.returncode != 0
        assert "give at least one --dim" in combined(r)

    def test_tc_dom_pro_015_claim_needs_expected(self):
        r = run(SCRIPT, *coin_args("dom_profile_coincide.csv", "--claim-at-least", "0.9"))
        assert r.returncode != 0
        assert "a claim needs --expected" in combined(r)

    def test_tc_dom_pro_016_claim_needs_label(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"), "--dim", "device", "--claim-at-least", "0.9",
                "--expected", "0.95")
        assert r.returncode != 0
        assert "a claim needs --label" in combined(r)

    def test_tc_dom_pro_017_label_needs_positive(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"), "--dim", "device", "--label", "label")
        assert r.returncode != 0
        assert "with --label, give --positive or --positive-contains" in combined(r)

    def test_tc_dom_pro_018_column_not_found(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"), "--dim", "scanner=device")
        assert r.returncode != 0
        assert "column(s) not found: scanner" in combined(r)
        assert "available: age, device, label, pid, site" in combined(r)

    def test_tc_dom_pro_019_unknown_dimension(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv"), "--dim", "device=hardware")
        assert r.returncode != 0
        assert "dimension must be one of" in combined(r)

    def test_tc_dom_pro_020_expected_not_better_than_limit(self):
        r = run(SCRIPT, *coin_args("dom_profile_coincide.csv", "--claim-at-least", "0.90",
                                   "--expected", "0.85"))
        assert r.returncode != 0
        assert "the expected rate must be better than the limit" in combined(r)

    def test_tc_dom_pro_021_file_not_found(self):
        r = run(SCRIPT, data("dom_profile_coincide.csv").replace("coincide", "nope"), "--dim", "device")
        assert r.returncode != 0
        assert "not found" in combined(r)

    def test_tc_dom_pro_022_direct_rscript_blocked_without_renv(self):
        r = run_direct_rscript("repos/dom/R/jrc_dom_profile.R", *coin_args())
        assert r.returncode != 0
        assert "RENV_PATHS_ROOT" in combined(r)

    def test_tc_dom_pro_023_claim_status_boundaries(self):
        r = run(SCRIPT, data("dom_profile_status.csv"), "--patient", "pid", "--label", "y",
                "--positive", "1", "--dim", "grp=population",
                "--claim-at-least", "0.90", "--expected", "0.95")
        md = report_text(r)
        status = {k: v[-1] for k, v in level_rows(md, "grp").items()}
        assert status == {"g28": "cannot prove", "g29": "underpowered", "g95": "underpowered",
                          "g202": "underpowered", "g203": "enough"}, status
        f = findings(md)
        assert "'grp': the claim cannot be proved in g28 (28), not even with no misses" in f, f
        # text levels sort as text (band order), so g202 precedes g29
        assert "'grp': fewer positive patients than planned in g202 (202), g29 (29), g95 (95)" in f, f

    def test_tc_dom_pro_024_failure_rate_claim_floor(self):
        planned = reference_module("samplesize").plan(0.05, 0.01, "at_most").n_planned
        md = report_text(run(SCRIPT, data("dom_profile_status.csv"), "--patient", "pid", "--label", "y",
                             "--positive", "1", "--dim", "grp=population",
                             "--claim-at-most", "0.05", "--expected", "0.01"))
        assert f"A subgroup needs at least 59 positive patients to prove it at all, and {planned} for 80% probability of success." in md, md
        status = {k: v[-1] for k, v in level_rows(md, "grp").items()}
        expect = {f"g{n}": ("enough" if n >= planned else "underpowered" if n >= 59 else "cannot prove")
                  for n in (28, 29, 95, 202, 203)}
        assert status == expect, (status, expect)

    def test_tc_dom_pro_025_irregular_table_stops(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["patient", "site"], [[f"p{i}", "A", ""] for i in range(20)])
        r = run(SCRIPT, p, "--patient", "patient", "--dim", "site")
        assert r.returncode != 0
        assert "line 2 has 3 fields, but the header has 2" in combined(r)
        assert "Report written" not in combined(r)

    def test_tc_dom_pro_026_pooled_levels_judged_one_by_one(self, tmp_path):
        rows = [[f"s{s}p{k}", 1, f"s{s}"] for s in range(64) for k in range(12 if s < 24 else 4)]
        p = write_table(tmp_path, "t.csv", ["patient", "y", "site"], rows)
        md = report_text(run(SCRIPT, p, "--patient", "patient", "--label", "y", "--positive", "1",
                             "--dim", "site", "--claim-at-least", "0.90", "--expected", "0.97"))
        assert "| (other, 40 levels) | 160 | 160 | 160 | 160 | 40 cannot prove |" in md, md
        assert "and 58 more, not even with no misses" in md, md          # 64 sites, 6 named

    def test_tc_dom_pro_027_positive_value_with_a_comma(self, tmp_path):
        rows = [[f"p{i}", ['"AF, new"', "AF", "SR"][i % 3], "A"] for i in range(30)]
        p = write_table(tmp_path, "t.csv", ["patient", "dx", "site"], rows)
        md = report_text(run(SCRIPT, p, "--patient", "patient", "--label", "dx",
                             "--positive", '"AF, new",AF', "--dim", "site"))
        assert "| Positive records | 20 (66.7%) |" in md, md

    def test_tc_dom_pro_028_blank_patient_and_absent_positive(self, tmp_path):
        rows = [["" if i < 4 else f"p{i}", "AF" if i % 2 else "SR", "A"] for i in range(40)]
        p = write_table(tmp_path, "t.csv", ["pid", "label", "site"], rows)
        r = run(SCRIPT, p, "--patient", "pid", "--dim", "site")
        assert r.returncode != 0 and "no patient identifier in 4 of 40 records" in combined(r)
        r = run(SCRIPT, p, "--label", "label", "--positive", "AF,AFL", "--dim", "site")
        assert r.returncode != 0 and "positive value 'AFL' does not occur in column 'label'" in combined(r)

    def test_tc_dom_pro_029_empty_positive(self, tmp_path):
        p = write_table(tmp_path, "t.csv", ["site", "score", "label"],
                        [["A", 0.9, "" if i < 20 else i % 2] for i in range(80)])
        r = run(SCRIPT, p, "--label", "label", "--dim", "site", "--positive", "")
        assert r.returncode != 0 and "empty argument after --positive" in combined(r), combined(r)
        r = run(SCRIPT, p, "--label", "label", "--dim", "site", "--positive", "1,,x")
        assert r.returncode != 0 and "has an empty value" in combined(r), combined(r)
