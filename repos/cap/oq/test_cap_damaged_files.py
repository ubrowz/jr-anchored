"""
Cap OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files  # noqa: E402


def test_tc_cap_n_023_damaged_files(tmp_path):
    """TC-CAP-N-023: jrc_cap_normal.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_cap_normal.R",
                        ["FILE", "value", "9.0", "11.0"],
                        data("cap_normal_capable.csv"), "value")


def test_tc_cap_nn_018_damaged_files(tmp_path):
    """TC-CAP-NN-018: jrc_cap_nonnormal.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_cap_nonnormal.R",
                        ["FILE", "value", "0.0", "6.0"],
                        data("cap_nonnormal.csv"), "value")


def test_tc_cap_s_020_damaged_files(tmp_path):
    """TC-CAP-S-020: jrc_cap_sixpack.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_cap_sixpack.R",
                        ["FILE", "value", "9.0", "11.0"],
                        data("cap_normal_capable.csv"), "value")
