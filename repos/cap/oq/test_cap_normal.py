"""
OQ test suite — Cap module: jrc_cap_normal

Maps to validation plan JR-VP-CAP-001 as follows:

  TC-CAP-N-001  Valid input (capable data, both limits) -> exit 0, "Capability" in output
  TC-CAP-N-002  Cpk label present in output
  TC-CAP-N-003  Cp label present in output (both limits supplied)
  TC-CAP-N-004  Ppk label present in output
  TC-CAP-N-005  Capable verdict for capable dataset (Cpk >= 1.33)
  TC-CAP-N-006  Marginal/Not-capable verdict for marginal dataset
  TC-CAP-N-007  PNG saved to ~/Downloads/ with pattern *_jrc_cap_normal.png
  TC-CAP-N-008  No arguments -> non-zero exit, usage in output
  TC-CAP-N-009  File not found -> non-zero exit
  TC-CAP-N-010  n < 5 (cap_small.csv) -> non-zero exit
  TC-CAP-N-011  Non-numeric column (cap_nonnumeric.csv) -> non-zero exit
  TC-CAP-N-012  LSL >= USL -> non-zero exit
  TC-CAP-N-013  Direct Rscript call without RENV_PATHS_ROOT -> non-zero exit

Numeric correctness assertions (TC-CAP-N-014 to TC-CAP-N-018):

  These test cases use analytically constructed datasets whose expected output
  values are independently computable from first principles (AIAG/ISO formulas).
  They assert that the script produces the correct numeric result within a
  documented tolerance, providing quantitative correctness evidence for audit.

  Analytical datasets (oq/data/):

    cap_cpk_1p000.csv — 26 pts alternating [9.859, 10.141], LSL=9.25, USL=10.75
      Derivation:
        mean      = 10.000  (symmetric about target)
        MR-bar    = |10.141 - 9.859| = 0.282  (constant MR)
        sigma_w   = MR-bar / d2 = 0.282 / 1.128 = 0.250  (d2=1.128 for n=2 pairs)
        Cp        = (10.75 - 9.25) / (6 * 0.250) = 1.500 / 1.500 = 1.000 (exact)
        Cpk       = min(0.750, 0.750) / (3 * 0.250) = 1.000 (exact, both sides equal)
        sigma_s   = sqrt(26 * 0.141^2 / 25) = 0.14379
        Pp        = 1.500 / (6 * 0.14379) = 1.739
        Ppk       = 1.739  (centred)

    cap_cpk_0p667.csv — 26 pts alternating [10.109, 10.391], LSL=9.25, USL=10.75
      Derivation:
        mean      = 10.250  (shifted +0.250 toward USL)
        sigma_w   = 0.250  (same alternating structure)
        Cp        = 1.000  (exact, specification width unchanged)
        Cpk       = min(0.500, 1.000) / (3 * 0.250) = 0.500/0.750 = 0.667 (exact)

  Tolerances are set to half the least significant digit of the printed output (4 dp).

  TC-CAP-N-014  Cpk for centred dataset = 1.000 ± 0.005
  TC-CAP-N-015  Cp  for centred dataset = 1.000 ± 0.005
  TC-CAP-N-016  Cpk for offset dataset  = 0.667 ± 0.005 (USL side governs)
  TC-CAP-N-017  Cp  for offset dataset  = 1.000 ± 0.005 (Cp is location-independent)
  TC-CAP-N-018  Ppk for centred dataset = 1.739 ± 0.020 (sigma_s vs sigma_w differ)

--report sidecar assertions (TC-CAP-N-019 to TC-CAP-N-021):

  TC-CAP-N-019  --report → exit 0, HTML report written to ~/Downloads/
  TC-CAP-N-020  --report → JSON sidecar (*_data.json) written alongside HTML
  TC-CAP-N-021  JSON sidecar: report_type == "pv", verdict_pass is True for capable data

Normality warning (TC-CAP-N-025 to TC-CAP-N-028):

  TC-CAP-N-025  Skewed data -> W and p as in SciPy, warning in output
  TC-CAP-N-026  Normal data -> p in output, no warning, verdict unchanged
  TC-CAP-N-027  n > 5000 -> normality not tested, run completes
  TC-CAP-N-028  --report -> normality result in the report

Regression assertions (code review 2026-10):

  TC-CAP-N-022  Two missing/non-numeric rows → exit 0, rows reported as excluded (ids 3, 7), n = 23
"""
import sys

# Force UTF-8 stdout/stderr on Windows (cp1252 cannot encode emoji)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import glob
import os
import re
import pytest
import subprocess
import time
import zipfile

from conftest import PROJECT_ROOT, MODULE_ROOT, run, combined, data, extract_float, RSCRIPT_BIN

_TMPL_DIR = os.path.join(PROJECT_ROOT, "docs", "templates")
_PV_REPORT_AVAILABLE = os.path.exists(os.path.join(_TMPL_DIR, "pv_report_template.html"))


# Where the script under test writes its artifacts. The OQ runner sets
# JR_OUT_DIR to this run's own folder; the default matches the scripts'
# own default, so a suite run by hand still looks in ~/Downloads.
DOWNLOADS = os.environ.get("JR_OUT_DIR") or os.path.expanduser("~/Downloads")


def _recent_png(pattern, t_start):
    return [
        f for f in glob.glob(os.path.join(DOWNLOADS, pattern))
        if os.path.getmtime(f) >= t_start - 1.0
    ]


class TestCapNormal:

    def test_tc_cap_n_001_happy_path_exits_zero(self):
        """
        TC-CAP-N-001:
        Valid input (cap_normal_capable.csv, both limits) -> exit 0.
        Output must contain "Capability".
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "Capability" in out, \
            f"Expected 'Capability' in output:\n{out}"

    def test_tc_cap_n_002_cpk_label_present(self):
        """
        TC-CAP-N-002:
        Output must contain the "Cpk:" label.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "Cpk:" in out, \
            f"Expected 'Cpk:' in output:\n{out}"

    def test_tc_cap_n_003_cp_label_present_both_limits(self):
        """
        TC-CAP-N-003:
        With both LSL and USL, output must contain "Cp:" label.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "Cp:" in out, \
            f"Expected 'Cp:' in output with both limits:\n{out}"

    def test_tc_cap_n_004_ppk_label_present(self):
        """
        TC-CAP-N-004:
        Output must contain "Ppk:" label.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "Ppk:" in out, \
            f"Expected 'Ppk:' in output:\n{out}"

    def test_tc_cap_n_005_capable_verdict_for_capable_data(self):
        """
        TC-CAP-N-005:
        Capable dataset (mean ~10.0, tight spread) with wide spec limits
        must yield CAPABLE or EXCELLENT verdict.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "CAPABLE" in out or "EXCELLENT" in out, \
            f"Expected CAPABLE or EXCELLENT verdict for capable data:\n{out}"

    def test_tc_cap_n_006_marginal_verdict_for_shifted_data(self):
        """
        TC-CAP-N-006:
        Marginal dataset (mean ~11.0, shifted toward USL) with spec 9.0-11.0
        must yield MARGINAL or NOT CAPABLE verdict.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_marginal.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        out = combined(r)
        assert "MARGINAL" in out or "NOT CAPABLE" in out, \
            f"Expected MARGINAL or NOT CAPABLE verdict for shifted data:\n{out}"

    def test_tc_cap_n_007_png_created(self):
        """
        TC-CAP-N-007:
        A PNG matching *_jrc_cap_normal.png must appear in ~/Downloads/.
        """
        t_start = time.time()
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        recent = _recent_png("*_jrc_cap_normal.png", t_start)
        assert recent, (
            f"No *_jrc_cap_normal.png found in ~/Downloads/ after run\n"
            f"  DOWNLOADS={DOWNLOADS!r} (exists={os.path.isdir(DOWNLOADS)})\n"
            f"  All matches (any age): {glob.glob(os.path.join(DOWNLOADS, '*_jrc_cap_normal.png'))!r}\n"
            f"  Script output: {combined(r)}"
        )

    def test_tc_cap_n_008_no_arguments(self):
        """
        TC-CAP-N-008:
        Calling with no arguments must exit non-zero and print usage.
        """
        r = run("jrc_cap_normal.R")
        assert r.returncode != 0, "Expected non-zero exit with no arguments"
        out = combined(r)
        assert "Usage" in out or "usage" in out.lower(), \
            f"Expected usage message:\n{out}"

    def test_tc_cap_n_009_file_not_found(self):
        """
        TC-CAP-N-009:
        Non-existent file must exit non-zero.
        """
        r = run("jrc_cap_normal.R", "nonexistent_file_xyz.csv", "value", "9.0", "11.0")
        assert r.returncode != 0, \
            f"Expected non-zero exit for missing file:\n{combined(r)}"

    def test_tc_cap_n_010_n_less_than_5(self):
        """
        TC-CAP-N-010:
        Input with only 3 rows (n < 5) must exit non-zero.
        """
        r = run("jrc_cap_normal.R", data("cap_small.csv"), "value", "9.0", "11.0")
        assert r.returncode != 0, \
            f"Expected non-zero exit when n < 5:\n{combined(r)}"

    def test_tc_cap_n_011_nonnumeric_column(self):
        """
        TC-CAP-N-011:
        Non-numeric value column must exit non-zero.
        """
        r = run("jrc_cap_normal.R", data("cap_nonnumeric.csv"), "value", "0.0", "1.0")
        assert r.returncode != 0, \
            f"Expected non-zero exit for non-numeric column:\n{combined(r)}"

    def test_tc_cap_n_012_lsl_greater_than_usl(self):
        """
        TC-CAP-N-012:
        LSL >= USL must exit non-zero.
        """
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "11.0", "9.0")
        assert r.returncode != 0, \
            f"Expected non-zero exit when LSL > USL:\n{combined(r)}"

    def test_tc_cap_n_013_bypass_protection(self):
        """
        TC-CAP-N-013:
        Calling jrc_cap_normal.R directly via Rscript without RENV_PATHS_ROOT
        must exit non-zero and mention RENV_PATHS_ROOT in the error output.
        """
        script = os.path.join(MODULE_ROOT, "R", "jrc_cap_normal.R")
        env = {k: v for k, v in os.environ.items() if k != "RENV_PATHS_ROOT"}
        result = subprocess.run(
            [RSCRIPT_BIN, "--vanilla", script,
             data("cap_normal_capable.csv"), "value", "9.0", "11.0"],
            capture_output=True,
            encoding="utf-8",
            env=env,
            cwd=PROJECT_ROOT,
        )
        assert result.returncode != 0, \
            "Expected non-zero exit when called without RENV_PATHS_ROOT"
        out = (result.stdout or "") + (result.stderr or "")
        assert "RENV_PATHS_ROOT" in out, \
            f"Expected 'RENV_PATHS_ROOT' in error output:\n{out}"


class TestCapNormalNumeric:
    """Numeric correctness assertions — see module docstring for derivations."""

    def test_tc_cap_n_014_cpk_centred_exact(self):
        """
        TC-CAP-N-014:
        Cpk for centred analytical dataset (cap_cpk_1p000.csv) = 1.000 ± 0.005.
        """
        r = run("jrc_cap_normal.R", data("cap_cpk_1p000.csv"), "value", "9.25", "10.75")
        assert r.returncode == 0, combined(r)
        cpk = extract_float(r, "Cpk:")
        print(f"  Cpk: extracted = {cpk}")
        assert cpk is not None, f"Cpk not found in output:\n{combined(r)}"
        print(f"  Cpk: expected 1.000 ± 0.005, got {cpk:.4f}")
        assert abs(cpk - 1.000) < 0.005, \
            f"Expected Cpk = 1.000 ± 0.005, got {cpk:.4f}"

    def test_tc_cap_n_015_cp_centred_exact(self):
        """
        TC-CAP-N-015:
        Cp for centred analytical dataset (cap_cpk_1p000.csv) = 1.000 ± 0.005.
        """
        r = run("jrc_cap_normal.R", data("cap_cpk_1p000.csv"), "value", "9.25", "10.75")
        assert r.returncode == 0, combined(r)
        cp = extract_float(r, "Cp:")
        print(f"  Cp: extracted = {cp}")
        assert cp is not None, f"Cp not found in output:\n{combined(r)}"
        print(f"  Cp: expected 1.000 ± 0.005, got {cp:.4f}")
        assert abs(cp - 1.000) < 0.005, \
            f"Expected Cp = 1.000 ± 0.005, got {cp:.4f}"

    def test_tc_cap_n_016_cpk_offset_exact(self):
        """
        TC-CAP-N-016:
        Cpk for offset analytical dataset (cap_cpk_0p667.csv) = 0.667 ± 0.005.
        The USL side governs: (10.75 - 10.25) / (3 * 0.250) = 0.667.
        """
        r = run("jrc_cap_normal.R", data("cap_cpk_0p667.csv"), "value", "9.25", "10.75")
        assert r.returncode == 0, combined(r)
        cpk = extract_float(r, "Cpk:")
        print(f"  Cpk: extracted = {cpk}")
        assert cpk is not None, f"Cpk not found in output:\n{combined(r)}"
        print(f"  Cpk: expected 0.667 ± 0.005, got {cpk:.4f}")
        assert abs(cpk - 0.667) < 0.005, \
            f"Expected Cpk = 0.667 ± 0.005, got {cpk:.4f}"

    def test_tc_cap_n_017_cp_location_independent(self):
        """
        TC-CAP-N-017:
        Cp for offset dataset (cap_cpk_0p667.csv) = 1.000 ± 0.005.
        Cp measures process potential (spec width vs spread); it is independent
        of where the process is centred.
        """
        r = run("jrc_cap_normal.R", data("cap_cpk_0p667.csv"), "value", "9.25", "10.75")
        assert r.returncode == 0, combined(r)
        cp = extract_float(r, "Cp:")
        print(f"  Cp: extracted = {cp}")
        assert cp is not None, f"Cp not found in output:\n{combined(r)}"
        print(f"  Cp: expected 1.000 ± 0.005, got {cp:.4f}")
        assert abs(cp - 1.000) < 0.005, \
            f"Expected Cp = 1.000 ± 0.005, got {cp:.4f}"

    def test_tc_cap_n_018_ppk_centred_exact(self):
        """
        TC-CAP-N-018:
        Ppk for centred dataset (cap_cpk_1p000.csv) = 1.739 ± 0.020.
        sigma_s (sample SD) = 0.14379; Ppk = 0.750 / (3 * 0.14379) = 1.739.
        Wider tolerance reflects that sigma_s differs from sigma_w.
        """
        r = run("jrc_cap_normal.R", data("cap_cpk_1p000.csv"), "value", "9.25", "10.75")
        assert r.returncode == 0, combined(r)
        ppk = extract_float(r, "Ppk:")
        print(f"  Ppk: extracted = {ppk}")
        assert ppk is not None, f"Ppk not found in output:\n{combined(r)}"
        print(f"  Ppk: expected 1.739 ± 0.020, got {ppk:.4f}")
        assert abs(ppk - 1.739) < 0.020, \
            f"Expected Ppk = 1.739 ± 0.020, got {ppk:.4f}"


@pytest.mark.skipif(not _PV_REPORT_AVAILABLE,
                    reason="Validation Pack not installed (pv_report_template.html missing)")
class TestCapNormalReport:

    def test_tc_cap_n_019_report_html_created(self):
        """
        TC-CAP-N-019:
        --report flag → exit 0 and report file written to ~/Downloads/.
        Accepts .docx (jr_pack full install) or .html (template-only install).
        """
        t_start = time.time()
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0", "--report")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        docx_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report.docx"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        html_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report.html"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        assert docx_files or html_files, (
            f"No report file (*_cap_normal_pv_report.docx or .html) found in ~/Downloads/\n"
            f"  DOWNLOADS={DOWNLOADS!r} (exists={os.path.isdir(DOWNLOADS)})\n"
            f"  All docx: {glob.glob(os.path.join(DOWNLOADS, '*_cap_normal_pv_report.docx'))!r}\n"
            f"  All html: {glob.glob(os.path.join(DOWNLOADS, '*_cap_normal_pv_report.html'))!r}\n"
            f"  Script output: {combined(r)}"
        )

    def test_tc_cap_n_020_report_json_sidecar_created(self):
        """
        TC-CAP-N-020:
        --report flag → JSON sidecar or .docx written to ~/Downloads/.
        Accepts .docx (jr_pack full install) or JSON (template-only install).
        """
        t_start = time.time()
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0", "--report")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        docx_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report.docx"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        json_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report_data.json"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        assert docx_files or json_files, (
            f"No report data (*_cap_normal_pv_report.docx or *_data.json) found in ~/Downloads/\n"
            f"  DOWNLOADS={DOWNLOADS!r} (exists={os.path.isdir(DOWNLOADS)})\n"
            f"  All docx: {glob.glob(os.path.join(DOWNLOADS, '*_cap_normal_pv_report.docx'))!r}\n"
            f"  All json: {glob.glob(os.path.join(DOWNLOADS, '*_cap_normal_pv_report_data.json'))!r}\n"
            f"  Script output: {combined(r)}"
        )

    def test_tc_cap_n_021_report_json_content(self):
        """
        TC-CAP-N-021:
        JSON sidecar contains report_type == "pv" and verdict_pass == True
        for a capable dataset with wide limits.
        When jr_pack generates the .docx the JSON is cleaned up; in that case
        the .docx itself is accepted as evidence of correct report data.
        """
        import json
        t_start = time.time()
        r = run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.0", "11.0", "--report")
        assert r.returncode == 0, f"Expected exit 0:\n{combined(r)}"
        docx_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report.docx"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        json_files = [
            f for f in glob.glob(os.path.join(DOWNLOADS, "*_cap_normal_pv_report_data.json"))
            if os.path.getmtime(f) >= t_start - 1.0
        ]
        assert docx_files or json_files, (
            f"No report output found in ~/Downloads/ after --report run\n"
            f"  DOWNLOADS={DOWNLOADS!r} (exists={os.path.isdir(DOWNLOADS)})\n"
            f"  Script output: {combined(r)}"
        )
        if json_files:
            with open(json_files[-1]) as fh:
                d = json.load(fh)
            assert d.get("report_type") == "pv", \
                f"Expected report_type 'pv', got {d.get('report_type')!r}"
            assert isinstance(d.get("verdict_pass"), bool), \
                f"Expected verdict_pass to be boolean, got {type(d.get('verdict_pass'))}"
            assert d["verdict_pass"] is True, \
                "Expected verdict_pass True for capable dataset with wide limits"


class TestCapNormalExcludedRows:

    def test_tc_cap_n_022_excluded_rows_reported(self):
        """
        TC-CAP-N-022:
        Code review 2026-10, X-06: rows whose value is missing or non-numeric
        were dropped without a trace. cap_partial_missing.csv is
        cap_normal_capable.csv (n = 25) with id 3 empty and id 7 = "n/a"; the
        script must name both excluded rows and analyse the remaining 23.
        """
        r = run("jrc_cap_normal.R", data("cap_partial_missing.csv"), "value", "9.0", "11.0")
        out = combined(r)
        assert r.returncode == 0, f"Expected exit 0:\n{out}"
        assert "2 row(s) excluded (missing or non-numeric value): 3, 7" in out, out
        assert "n = 23" in out, out


class TestCapNormalNormality:

    def test_tc_cap_n_025_warns_for_skewed_data(self):
        """
        TC-CAP-N-025:
        The indices assume normal data. cap_nonnormal.csv is clearly skewed; the
        output must warn and point to jrc_cap_nonnormal. W and p were calculated
        independently with scipy.stats.shapiro (SciPy 1.15.3).
        """
        w, p = 0.81154, 0.000107
        out = combined(run("jrc_cap_normal.R", data("cap_nonnormal.csv"), "value", "-", "20"))
        m = re.search(r"Normality \(Shapiro-Wilk\): W = ([\d.]+), p = ([\d.]+)", out)
        assert m and abs(float(m.group(1)) - w) < 2e-3 and abs(float(m.group(2)) - p) < 1e-3, out
        assert "do not look normally distributed" in out and "jrc_cap_nonnormal" in out, out

    def test_tc_cap_n_026_no_warning_for_normal_data(self):
        """TC-CAP-N-026: p is shown for normal data, without a warning; the verdict is unchanged"""
        out = combined(run("jrc_cap_normal.R", data("cap_normal_capable.csv"), "value", "9.75", "10.25"))
        assert "p = 0.6860" in out and "do not look normally distributed" not in out, out
        assert re.search(r"Cpk:\s+1\.5260", out) and "CAPABLE    (Cpk" in out, out

    def test_tc_cap_n_027_normality_not_testable(self, tmp_path):
        """TC-CAP-N-027: above 5000 values the test is skipped and the run completes"""
        path = tmp_path / "large.csv"
        path.write_text("id,value\n" + "".join(f"{i},{10 + (i * 7919 % 1000) / 1e4}\n" for i in range(1, 5002)), encoding="utf-8")
        r = run("jrc_cap_normal.R", str(path), "value", "9", "11")
        assert r.returncode == 0 and "not tested (limited to n <= 5000)" in combined(r), combined(r)

    def test_tc_cap_n_028_normality_in_report(self):
        """TC-CAP-N-028: the report carries the normality result"""
        out = combined(run("jrc_cap_normal.R", data("cap_nonnormal.csv"), "value", "-", "20", "--report"))
        # With the Validation Pack the HTML is converted to Word and removed
        word = re.search(r"PV Report saved to: (.+\.docx)", out)
        if word:
            with zipfile.ZipFile(word.group(1).strip()) as z:
                text = z.read("word/document.xml").decode("utf-8")
        else:
            page = re.search(r"PV Report \(HTML\) saved to: (.+\.html)", out)
            assert page, out
            with open(page.group(1).strip(), encoding="utf-8") as fh:
                text = fh.read()
        text = re.sub(r"<[^>]+>", "", text)
        assert "Normality (Shapiro-Wilk)" in text and "W = 0.8115" in text and "data not normal" in text, out
