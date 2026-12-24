"""
Core OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_ba_008_known_answers(tmp_path):
    """TC-BA-008: jrc_bland_altman.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_bland_altman.R")


def test_tc_cap_006_known_answers(tmp_path):
    """TC-CAP-006: jrc_capability.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_capability.R")


def test_tc_desc_006_known_answers(tmp_path):
    """TC-DESC-006: jrc_descriptive.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_descriptive.R")


def test_tc_doe_ana_021_known_answers(tmp_path):
    """TC-DOE-ANA-021: jrc_doe_analyse.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_doe_analyse.R")


def test_tc_grr_006_known_answers(tmp_path):
    """TC-GRR-006: jrc_msa_grr_design.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_msa_grr_design.R")


def test_tc_norm_008_known_answers(tmp_path):
    """TC-NORM-008: jrc_normality.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_normality.R")


def test_tc_out_007_known_answers(tmp_path):
    """TC-OUT-007: jrc_outliers.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_outliers.R")


def test_tc_attr_012_known_answers(tmp_path):
    """TC-ATTR-012: jrc_ss_attr.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_attr.R")


def test_tc_attrck_008_known_answers(tmp_path):
    """TC-ATTRCK-008: jrc_ss_attr_check.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_attr_check.R")


def test_tc_attrci_007_known_answers(tmp_path):
    """TC-ATTRCI-007: jrc_ss_attr_ci.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_attr_ci.R")


def test_tc_disc_010_known_answers(tmp_path):
    """TC-DISC-010: jrc_ss_discrete.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_discrete.R")


def test_tc_discici_009_known_answers(tmp_path):
    """TC-DISCICI-009: jrc_ss_discrete_ci.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_discrete_ci.R")


def test_tc_equiv_007_known_answers(tmp_path):
    """TC-EQUIV-007: jrc_ss_equivalence.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_equivalence.R")


def test_tc_fat_009_known_answers(tmp_path):
    """TC-FAT-009: jrc_ss_fatigue.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_fatigue.R")


def test_tc_paired_008_known_answers(tmp_path):
    """TC-PAIRED-008: jrc_ss_paired.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_paired.R")


def test_tc_sigma_008_known_answers(tmp_path):
    """TC-SIGMA-008: jrc_ss_sigma.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_ss_sigma.R")


def test_tc_ver_016_known_answers(tmp_path):
    """TC-VER-016: jrc_verify_attr.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_verify_attr.R")


def test_tc_ver_disc_012_known_answers(tmp_path):
    """TC-VER-DISC-012: jrc_verify_discrete.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_verify_discrete.R")


def test_tc_weib_008_known_answers(tmp_path):
    """TC-WEIB-008: jrc_weibull.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_weibull.R")
