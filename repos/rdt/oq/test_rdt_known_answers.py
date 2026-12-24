"""
rdt OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_rdt_plan_014_known_answers(tmp_path):
    """TC-RDT-PLAN-014: jrc_rdt_plan.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_rdt_plan.R")


def test_tc_rdt_ver_021_known_answers(tmp_path):
    """TC-RDT-VER-021: jrc_rdt_verify.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_rdt_verify.R")
