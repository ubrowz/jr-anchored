"""
shelf_life OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_shelf_arr_014_known_answers(tmp_path):
    """TC-SHELF-ARR-014: jrc_shelf_life_arrhenius.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_shelf_life_arrhenius.R")


def test_tc_shelf_ext_016_known_answers(tmp_path):
    """TC-SHELF-EXT-016: jrc_shelf_life_extrapolate.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_shelf_life_extrapolate.R")


def test_tc_shelf_lin_026_known_answers(tmp_path):
    """TC-SHELF-LIN-026: jrc_shelf_life_linear.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_shelf_life_linear.R")


def test_tc_shelf_pool_015_known_answers(tmp_path):
    """TC-SHELF-POOL-015: jrc_shelf_life_poolability.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_shelf_life_poolability.R")


def test_tc_shelf_q10_014_known_answers(tmp_path):
    """TC-SHELF-Q10-014: jrc_shelf_life_q10.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_shelf_life_q10.R")
