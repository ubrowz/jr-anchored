"""
corr OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_corr_pb_017_known_answers(tmp_path):
    """TC-CORR-PB-017: jrc_corr_passing_bablok.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_corr_passing_bablok.R")


def test_tc_corr_p_017_known_answers(tmp_path):
    """TC-CORR-P-017: jrc_corr_pearson.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_corr_pearson.R")


def test_tc_corr_r_016_known_answers(tmp_path):
    """TC-CORR-R-016: jrc_corr_regression.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_corr_regression.R")


def test_tc_corr_s_013_known_answers(tmp_path):
    """TC-CORR-S-013: jrc_corr_spearman.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_corr_spearman.R")
