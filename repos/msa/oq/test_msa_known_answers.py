"""
msa OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_msa_att_014_known_answers(tmp_path):
    """TC-MSA-ATT-014: jrc_msa_attribute.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_attribute.R")


def test_tc_msa_grr_020_known_answers(tmp_path):
    """TC-MSA-GRR-020: jrc_msa_gauge_rr.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_gauge_rr.R")


def test_tc_msa_lb_014_known_answers(tmp_path):
    """TC-MSA-LB-014: jrc_msa_linearity_bias.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_linearity_bias.R")


def test_tc_msa_ngr_014_known_answers(tmp_path):
    """TC-MSA-NGR-014: jrc_msa_nested_grr.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_nested_grr.R")


def test_tc_msa_t1_015_known_answers(tmp_path):
    """TC-MSA-T1-015: jrc_msa_type1.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_type1.R")
