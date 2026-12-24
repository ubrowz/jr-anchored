"""
Corr OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files  # noqa: E402


def test_tc_corr_p_016_damaged_files(tmp_path):
    """TC-CORR-P-016: jrc_corr_pearson.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_corr_pearson.R",
                        ["FILE"],
                        data("corr_linear.csv"), "y")


def test_tc_corr_s_012_damaged_files(tmp_path):
    """TC-CORR-S-012: jrc_corr_spearman.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_corr_spearman.R",
                        ["FILE"],
                        data("corr_linear.csv"), "y")


def test_tc_corr_r_015_damaged_files(tmp_path):
    """TC-CORR-R-015: jrc_corr_regression.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_corr_regression.R",
                        ["FILE"],
                        data("corr_linear.csv"), "y")


def test_tc_corr_pb_016_damaged_files(tmp_path):
    """TC-CORR-PB-016: jrc_corr_passing_bablok.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_corr_passing_bablok.R",
                        ["FILE"],
                        data("corr_method_comp.csv"), "y")
