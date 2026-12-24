"""
SPC OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, combined, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files, with_cell, write_copy  # noqa: E402


def test_tc_spc_imr_022_damaged_files(tmp_path):
    """TC-SPC-IMR-022: jrc_spc_imr.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_spc_imr.R",
                        ["FILE"],
                        data("imr_stable.csv"), "value")


def test_tc_spc_xbr_021_damaged_files(tmp_path):
    """TC-SPC-XBR-021: jrc_spc_xbar_r.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_spc_xbar_r.R",
                        ["FILE"],
                        data("xbar_r_stable.csv"), "value")


def test_tc_spc_xbs_019_damaged_files(tmp_path):
    """TC-SPC-XBS-019: jrc_spc_xbar_s.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_spc_xbar_s.R",
                        ["FILE"],
                        data("xbar_s_stable.csv"), "value")


def test_tc_spc_p_018_damaged_files(tmp_path):
    """TC-SPC-P-018: jrc_spc_p.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_spc_p.R",
                        ["FILE"],
                        data("p_stable.csv"), "defectives")


def test_tc_spc_c_014_damaged_files(tmp_path):
    """TC-SPC-C-014: jrc_spc_c.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_spc_c.R",
                        ["FILE"],
                        data("c_stable.csv"), "defects")


def test_tc_spc_p_019_fraction_refused(tmp_path):
    """TC-SPC-P-019: 0.9 in a whole-number column is refused, not cut to 0"""
    path = write_copy(tmp_path, "fraction", data("p_stable.csv"), with_cell(data("p_stable.csv"), "defectives", "0.9"))
    r = run("jrc_spc_p.R", path)
    assert r.returncode != 0, combined(r)
