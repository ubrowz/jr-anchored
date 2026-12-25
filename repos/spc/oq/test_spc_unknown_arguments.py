"""
spc OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_spc_c_016_unknown_arguments():
    """TC-SPC-C-016: jrc_spc_c.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_spc_c.R",
                            [data("c_stable.csv")])


def test_tc_spc_p_021_unknown_arguments():
    """TC-SPC-P-021: jrc_spc_p.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_spc_p.R",
                            [data("p_stable.csv")])
