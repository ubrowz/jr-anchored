"""
shelf_life OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_shelf_q10_015_unknown_arguments():
    """TC-SHELF-Q10-015: jrc_shelf_life_q10.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_shelf_life_q10.R",
                            ["2.0", "55", "25", "26"])


def test_tc_shelf_arr_015_unknown_arguments():
    """TC-SHELF-ARR-015: jrc_shelf_life_arrhenius.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_shelf_life_arrhenius.R",
                            ["55", "25", "17", "26", "--unit", "C"])


def test_tc_shelf_lin_030_unknown_arguments():
    """TC-SHELF-LIN-030: jrc_shelf_life_linear.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_shelf_life_linear.R",
                            [data("shelf_life_linear_homogeneous.csv"), "80", "0.95", "--direction", "low"])


def test_tc_shelf_pool_016_unknown_arguments():
    """TC-SHELF-POOL-016: jrc_shelf_life_poolability.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_shelf_life_poolability.R",
                            [data("shelf_life_pool_poolable.csv")])


def test_tc_shelf_ext_018_unknown_arguments():
    """TC-SHELF-EXT-018: jrc_shelf_life_extrapolate.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_shelf_life_extrapolate.R",
                            [data("shelf_life_extrapolate_model.csv"), "24"])
