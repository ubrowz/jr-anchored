"""
Shelf Life OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files  # noqa: E402


def test_tc_shelf_lin_025_damaged_files(tmp_path):
    """TC-SHELF-LIN-025: jrc_shelf_life_linear.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_shelf_life_linear.R",
                        ["FILE", "80.0", "0.95"],
                        data("shelf_life_linear_homogeneous.csv"), "value")


def test_tc_shelf_pool_014_damaged_files(tmp_path):
    """TC-SHELF-POOL-014: jrc_shelf_life_poolability.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_shelf_life_poolability.R",
                        ["FILE"],
                        data("shelf_life_pool_poolable.csv"), "value")


def test_tc_shelf_ext_015_damaged_files(tmp_path):
    """TC-SHELF-EXT-015: jrc_shelf_life_extrapolate.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_shelf_life_extrapolate.R",
                        ["FILE", "20"],
                        data("shelf_life_extrapolate_model.csv"))
