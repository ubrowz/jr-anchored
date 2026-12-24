"""
as OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_as_attr_015_known_answers(tmp_path):
    """TC-AS-ATTR-015: jrc_as_attributes.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_as_attributes.R")


def test_tc_as_eval_016_known_answers(tmp_path):
    """TC-AS-EVAL-016: jrc_as_evaluate.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_as_evaluate.R")


def test_tc_as_occ_011_known_answers(tmp_path):
    """TC-AS-OCC-011: jrc_as_oc_curve.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_as_oc_curve.R")


def test_tc_as_var_013_known_answers(tmp_path):
    """TC-AS-VAR-013: jrc_as_variables.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_as_variables.R")
