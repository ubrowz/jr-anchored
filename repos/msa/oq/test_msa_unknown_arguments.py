"""
msa OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_msa_att_015_unknown_arguments():
    """TC-MSA-ATT-015: jrc_msa_attribute.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_msa_attribute.R",
                            [data("attribute_with_ref.csv")])
