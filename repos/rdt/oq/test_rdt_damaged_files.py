"""
RDT OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, combined, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files, with_cell, write_copy  # noqa: E402


def test_tc_rdt_ver_019_damaged_files(tmp_path):
    """TC-RDT-VER-019: jrc_rdt_verify.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_rdt_verify.R",
                        ["FILE", "--reliability", "0.95", "--confidence", "0.90", "--target_life", "5000"],
                        data("rdt_verify_pass.csv"), "time")


def test_tc_rdt_ver_020_fraction_refused(tmp_path):
    """TC-RDT-VER-020: 0.9 in a whole-number column is refused, not cut to 0"""
    path = write_copy(tmp_path, "fraction", data("rdt_verify_pass.csv"), with_cell(data("rdt_verify_pass.csv"), "status", "0.9"))
    r = run("jrc_rdt_verify.R", path, "--reliability", "0.95", "--confidence", "0.90", "--target_life", "5000")
    assert r.returncode != 0, combined(r)
