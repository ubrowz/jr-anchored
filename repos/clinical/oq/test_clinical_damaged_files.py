"""
Clinical OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import re
import sys

from conftest import PROJECT_ROOT, combined, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files, results, with_cell, write_copy  # noqa: E402


def test_tc_clin_ancova_014_damaged_files(tmp_path):
    """TC-CLIN-ANCOVA-014: jrc_clinical_ancova.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_ancova.R",
                        ["FILE", "--covariates", "prewt"],
                        data("ancova_anorexia.csv"), "prewt")


def test_tc_clin_cmean_016_damaged_files(tmp_path):
    """TC-CLIN-CMEAN-016: jrc_clinical_compare_means.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_compare_means.R",
                        ["FILE"],
                        data("means_sleep_student1908.csv"), "value")


def test_tc_clin_cprop_015_damaged_files(tmp_path):
    """TC-CLIN-CPROP-015: jrc_clinical_compare_props.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_compare_props.R",
                        ["FILE"],
                        data("props_2x2_constructed.csv"))


def test_tc_clin_cox_018_damaged_files(tmp_path):
    """TC-CLIN-COX-018: jrc_clinical_coxph.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_coxph.R",
                        ["FILE", "--covariates", "age,sex"],
                        data("coxph_lung_therneau.csv"), "age")


def test_tc_clin_dxacc_021_damaged_files(tmp_path):
    """TC-CLIN-DXACC-021: jrc_clinical_dx_accuracy.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_dx_accuracy.R",
                        ["FILE"],
                        data("dx_accuracy_n200_seed42.csv"))


def test_tc_clin_dxcmp_019_damaged_files(tmp_path):
    """TC-CLIN-DXCMP-019: jrc_clinical_dx_compare.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_dx_compare.R",
                        ["FILE"],
                        data("dx_compare_paired_seed7.csv"), "test_a")


def test_tc_clin_dxroc_018_damaged_files(tmp_path):
    """TC-CLIN-DXROC-018: jrc_clinical_dx_roc.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_dx_roc.R",
                        ["FILE"],
                        data("dx_roc_n200_seed7.csv"), "score")


def test_tc_clin_km_020_damaged_files(tmp_path):
    """TC-CLIN-KM-020: jrc_clinical_km.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_km.R",
                        ["FILE"],
                        data("km_aml_miller1981.csv"), "time")


def test_tc_clin_logit_014_damaged_files(tmp_path):
    """TC-CLIN-LOGIT-014: jrc_clinical_logistic.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_clinical_logistic.R",
                        ["FILE", "--predictors", "age,lwt,smoke"],
                        data("logistic_birthwt.csv"), "lwt")


def test_tc_clin_ancova_015_missing_word(tmp_path):
    """TC-CLIN-ANCOVA-015: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("ancova_anorexia.csv"), with_cell(data("ancova_anorexia.csv"), "group", value))
        r = run("jrc_clinical_ancova.R", path, "--covariates", "prewt")
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_cmean_017_missing_word(tmp_path):
    """TC-CLIN-CMEAN-017: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("means_sleep_student1908.csv"), with_cell(data("means_sleep_student1908.csv"), "group", value))
        r = run("jrc_clinical_compare_means.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_cprop_016_missing_word(tmp_path):
    """TC-CLIN-CPROP-016: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("props_2x2_constructed.csv"), with_cell(data("props_2x2_constructed.csv"), "outcome", value))
        r = run("jrc_clinical_compare_props.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_cox_019_missing_word(tmp_path):
    """TC-CLIN-COX-019: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("coxph_lung_therneau.csv"), with_cell(data("coxph_lung_therneau.csv"), "age", value))
        r = run("jrc_clinical_coxph.R", path, "--covariates", "age,sex")
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_dxacc_022_missing_word(tmp_path):
    """TC-CLIN-DXACC-022: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("dx_accuracy_n200_seed42.csv"), with_cell(data("dx_accuracy_n200_seed42.csv"), "result", value))
        r = run("jrc_clinical_dx_accuracy.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_dxcmp_020_missing_word(tmp_path):
    """TC-CLIN-DXCMP-020: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("dx_compare_paired_seed7.csv"), with_cell(data("dx_compare_paired_seed7.csv"), "reference", value))
        r = run("jrc_clinical_dx_compare.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_dxroc_019_missing_word(tmp_path):
    """TC-CLIN-DXROC-019: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("dx_roc_n200_seed7.csv"), with_cell(data("dx_roc_n200_seed7.csv"), "reference", value))
        r = run("jrc_clinical_dx_roc.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_km_021_missing_word(tmp_path):
    """TC-CLIN-KM-021: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("km_aml_miller1981.csv"), with_cell(data("km_aml_miller1981.csv"), "time", value))
        r = run("jrc_clinical_km.R", path)
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]


def test_tc_clin_logit_015_missing_word(tmp_path):
    """TC-CLIN-LOGIT-015: "n/a" is a missing value: same result as an empty cell, one row dropped"""
    out = []
    for name, value in (("na", "n/a"), ("empty", "")):
        path = write_copy(tmp_path, name, data("logistic_birthwt.csv"), with_cell(data("logistic_birthwt.csv"), "lwt", value))
        r = run("jrc_clinical_logistic.R", path, "--predictors", "age,lwt,smoke")
        assert r.returncode == 0, combined(r)
        assert re.search(r"Dropped rows +: 1 |1 row\(s\) dropped", combined(r)), combined(r)
        out.append(results(r))
    assert out[0] == out[1]
