"""
Acceptance Sampling OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, combined, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files, with_cell, write_copy  # noqa: E402


def test_tc_as_eval_014_damaged_files(tmp_path):
    """TC-AS-EVAL-014: jrc_as_evaluate.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_as_evaluate.R",
                        ["FILE", "--type", "attributes", "--c", "2"],
                        data("attr_accept_lot.csv"), "result")


def test_tc_as_eval_015_fraction_refused(tmp_path):
    """TC-AS-EVAL-015: 0.9 in a whole-number column is refused, not cut to 0"""
    path = write_copy(tmp_path, "fraction", data("attr_accept_lot.csv"), with_cell(data("attr_accept_lot.csv"), "result", "0.9"))
    r = run("jrc_as_evaluate.R", path, "--type", "attributes", "--c", "2")
    assert r.returncode != 0, combined(r)
