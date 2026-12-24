"""
Core OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import re
import sys

from conftest import DATA_DIR, combined, run

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared"))
from damaged_files import check_damaged_files  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_ba_007_damaged_files(tmp_path):
    """TC-BA-007: jrc_bland_altman.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_bland_altman.R",
                        ["FILE", "value", data("bland_altman_method2_seed42.csv"), "value"],
                        data("bland_altman_method1_seed42.csv"), "value")


def test_tc_cap_005_damaged_files(tmp_path):
    """TC-CAP-005: jrc_capability.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_capability.R",
                        ["FILE", "value", "7.0", "13.0"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_desc_005_damaged_files(tmp_path):
    """TC-DESC-005: jrc_descriptive.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_descriptive.R",
                        ["FILE", "value"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_norm_007_damaged_files(tmp_path):
    """TC-NORM-007: jrc_normality.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_normality.R",
                        ["FILE", "value"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_out_006_damaged_files(tmp_path):
    """TC-OUT-006: jrc_outliers.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_outliers.R",
                        ["FILE", "value"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_attr_011_damaged_files(tmp_path):
    """TC-ATTR-011: jrc_ss_attr.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_ss_attr.R",
                        ["0.95", "0.95", "FILE", "value", "7.0", "-"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_attrck_007_damaged_files(tmp_path):
    """TC-ATTRCK-007: jrc_ss_attr_check.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_ss_attr_check.R",
                        ["0.95", "0.95", "FILE", "value", "9.0", "-", "50"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_attrci_006_damaged_files(tmp_path):
    """TC-ATTRCI-006: jrc_ss_attr_ci.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_ss_attr_ci.R",
                        ["0.95", "FILE", "value", "9.0", "-"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_ver_015_damaged_files(tmp_path):
    """TC-VER-015: jrc_verify_attr.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_verify_attr.R",
                        ["0.95", "0.95", "FILE", "value", "7.0", "-"],
                        data("normal_n30_mean10_sd1_seed42.csv"), "value")


def test_tc_weib_007_damaged_files(tmp_path):
    """TC-WEIB-007: jrc_weibull.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_weibull.R",
                        ["FILE", "cycles", "status"],
                        data("weibull_n20_seed42.csv"), "cycles")


def test_tc_doe_ana_019_damaged_files(tmp_path):
    """TC-DOE-ANA-019: jrc_doe_analyse.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_doe_analyse.R",
                        ["FILE", str(tmp_path)],
                        data("doe_results_full2_3f.csv"), "SealStrength_N")


def test_tc_doe_des_020_damaged_files(tmp_path):
    """TC-DOE-DES-020: jrc_doe_design.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_doe_design.R",
                        ["pb", "FILE", "Strength", str(tmp_path)],
                        data("doe_factors_6f.csv"), "low", compare=False)


def _convert(script, tmp_path, name, content, *args):
    src = tmp_path / f"{name}.txt"
    src.write_bytes(content)
    r = run(script, str(src), *args)
    m = re.search(r"output file:\s+(.+)", r.stdout or "")
    values = None
    if r.returncode == 0:
        with open(m.group(1).strip(), encoding="utf-8") as fh:
            values = [float(l.split(",")[1]) for l in fh.read().split("\n")[1:] if l]
    return r, values


def test_tc_ccsv_009_shifted_columns(tmp_path):
    """TC-CCSV-009: a decimal comma that shifts the columns is refused; an Excel file and nan are handled"""
    s = "jrc_convert_csv.py"
    r, _ = _convert(s, tmp_path, "shift", b"id,x,y\n1,2.5,7\n2,3,5,8\n", "y", "0", "comma")
    assert r.returncode != 0 and "Line 3 has 4 fields" in combined(r), combined(r)
    r, v = _convert(s, tmp_path, "bom", b"\xef\xbb\xbfy,x\r\n1.5,2\r\n2.5,3\r\n", "y", "0", "comma")
    assert r.returncode == 0 and v == [1.5, 2.5], combined(r)
    r, v = _convert(s, tmp_path, "nan", b"y,x\n1.5,2\nnan,3\n2.5,3\n", "y", "0", "comma")
    assert r.returncode == 0 and v == [1.5, 2.5], combined(r)
    assert "rows skipped:    1" in r.stdout


def test_tc_ccsv_010_empty_cells_keep_their_column(tmp_path):
    """TC-CCSV-010: an empty first cell in a tab file does not move the other cells; an empty last cell in
    the first data row does not make later complete rows invalid; a missing cell in a space file is skipped"""
    s = "jrc_convert_csv.py"
    r, v = _convert(s, tmp_path, "tab", b"a\tb\tc\n1\t10\t100\n\t20\t200\n3\t30\t\n", "b", "0", "tab")
    assert r.returncode == 0 and v == [10, 20, 30], (v, combined(r))
    for name, content in (("comma", b"1,10.1,\n2,10.2,ok\n3,10.3,ok\n"), ("tab2", b"1\t10.1\t\n2\t10.2\tok\n3\t10.3\tok\n")):
        r, v = _convert(s, tmp_path, name, content, "2", "0", "comma" if name == "comma" else "tab")
        assert r.returncode == 0 and v == [10.1, 10.2, 10.3], (v, combined(r))
    r, v = _convert(s, tmp_path, "space", b"a b c\n1 10 100\n20 200\n3 30 300\n", "b", "0", "space")
    assert r.returncode == 0 and v == [10, 30] and "column unclear" in combined(r), (v, combined(r))


def test_tc_ctxt_008_first_value_kept(tmp_path):
    """TC-CTXT-008: the first value of a file with a byte-order mark is kept; nan is skipped"""
    r, v = _convert("jrc_convert_txt.py", tmp_path, "bom", b"\xef\xbb\xbf1.5\r\n2.5\r\nnan\r\n3.5\r\n")
    assert r.returncode == 0 and v == [1.5, 2.5, 3.5], combined(r)
    assert "lines skipped:   1" in r.stdout


def test_tc_doe_ana_020_saved_by_excel(tmp_path):
    """TC-DOE-ANA-020: commas that Excel adds to the comment line do not change the response name"""
    with open(data("doe_results_full2_3f.csv"), encoding="utf-8") as fh:
        first, rest = fh.read().split("\n", 1)
    src = tmp_path / "doe_results_full2_3f.csv"
    src.write_text(first + ",,,,,\n" + rest, encoding="utf-8")
    r = run("jrc_doe_analyse.R", str(src), str(tmp_path))
    assert r.returncode == 0, combined(r)
