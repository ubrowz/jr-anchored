"""
cap OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_cap_nn_019_known_answers(tmp_path):
    """TC-CAP-NN-019: jrc_cap_nonnormal.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_cap_nonnormal.R")


def test_tc_cap_n_024_known_answers(tmp_path):
    """TC-CAP-N-024: jrc_cap_normal.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_cap_normal.R")


def test_tc_cap_s_021_known_answers(tmp_path):
    """TC-CAP-S-021: jrc_cap_sixpack.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_cap_sixpack.R")
