"""
rdt OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_rdt_plan_016_unknown_arguments():
    """TC-RDT-PLAN-016: jrc_rdt_plan.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_rdt_plan.R",
                            ["--reliability", "0.95", "--confidence", "0.90", "--target_life", "5000", "--beta", "2"])


def test_tc_rdt_ver_023_unknown_arguments():
    """TC-RDT-VER-023: jrc_rdt_verify.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_rdt_verify.R",
                            [data("rdt_verify_pass.csv"), "--reliability", "0.95", "--confidence", "0.90", "--target_life", "5000", "--beta", "2"])
