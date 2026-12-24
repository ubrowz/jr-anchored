"""
spc OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_spc_c_015_known_answers(tmp_path):
    """TC-SPC-C-015: jrc_spc_c.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_spc_c.R")


def test_tc_spc_imr_023_known_answers(tmp_path):
    """TC-SPC-IMR-023: jrc_spc_imr.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_spc_imr.R")


def test_tc_spc_p_020_known_answers(tmp_path):
    """TC-SPC-P-020: jrc_spc_p.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_spc_p.R")


def test_tc_spc_xbr_022_known_answers(tmp_path):
    """TC-SPC-XBR-022: jrc_spc_xbar_r.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_spc_xbar_r.R")


def test_tc_spc_xbs_020_known_answers(tmp_path):
    """TC-SPC-XBS-020: jrc_spc_xbar_s.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_spc_xbar_s.R")
