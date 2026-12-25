"""
cap OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_cap_n_029_unknown_arguments():
    """TC-CAP-N-029: jrc_cap_normal.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_cap_normal.R",
                            [data("cap_normal_capable.csv"), "value", "9", "11"])


def test_tc_cap_nn_020_unknown_arguments():
    """TC-CAP-NN-020: jrc_cap_nonnormal.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_cap_nonnormal.R",
                            [data("cap_nonnormal.csv"), "value", "0", "10"])


def test_tc_cap_s_022_unknown_arguments():
    """TC-CAP-S-022: jrc_cap_sixpack.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_cap_sixpack.R",
                            [data("cap_normal_capable.csv"), "value", "9", "11"])
