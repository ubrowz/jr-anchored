"""
clinical OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_clin_ancova_016_known_answers(tmp_path):
    """TC-CLIN-ANCOVA-016: jrc_clinical_ancova.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_ancova.R")


def test_tc_clin_cmean_018_known_answers(tmp_path):
    """TC-CLIN-CMEAN-018: jrc_clinical_compare_means.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_compare_means.R")


def test_tc_clin_cprop_017_known_answers(tmp_path):
    """TC-CLIN-CPROP-017: jrc_clinical_compare_props.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_compare_props.R")


def test_tc_clin_cox_020_known_answers(tmp_path):
    """TC-CLIN-COX-020: jrc_clinical_coxph.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_coxph.R")


def test_tc_clin_dxacc_023_known_answers(tmp_path):
    """TC-CLIN-DXACC-023: jrc_clinical_dx_accuracy.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_dx_accuracy.R")


def test_tc_clin_dxcmp_021_known_answers(tmp_path):
    """TC-CLIN-DXCMP-021: jrc_clinical_dx_compare.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_dx_compare.R")


def test_tc_clin_dxroc_020_known_answers(tmp_path):
    """TC-CLIN-DXROC-020: jrc_clinical_dx_roc.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_dx_roc.R")


def test_tc_clin_dxss_022_known_answers(tmp_path):
    """TC-CLIN-DXSS-022: jrc_clinical_dx_ss.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_dx_ss.R")


def test_tc_clin_km_022_known_answers(tmp_path):
    """TC-CLIN-KM-022: jrc_clinical_km.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_km.R")


def test_tc_clin_logit_016_known_answers(tmp_path):
    """TC-CLIN-LOGIT-016: jrc_clinical_logistic.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_logistic.R")


def test_tc_clin_means_015_known_answers(tmp_path):
    """TC-CLIN-MEANS-015: jrc_clinical_ss_means.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_ss_means.R")


def test_tc_clin_props_012_known_answers(tmp_path):
    """TC-CLIN-PROPS-012: jrc_clinical_ss_props.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_ss_props.R")


def test_tc_clin_surv_012_known_answers(tmp_path):
    """TC-CLIN-SURV-012: jrc_clinical_ss_survival.R gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_clinical_ss_survival.R")
