"""
Core OQ: unknown arguments (v5.1.4).

An extra value or a misspelled option stops the run instead of being ignored.
"""

import os
import sys

from conftest import DATA_DIR, run

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared"))
from unknown_arguments import check_unknown_arguments  # noqa: E402


def data(name):
    return os.path.join(DATA_DIR, name)


def test_tc_ba_009_unknown_arguments():
    """TC-BA-009: jrc_bland_altman.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_bland_altman.R",
                            [data("bland_altman_method1_seed42.csv"), "value", data("bland_altman_method2_seed42.csv"), "value"])


def test_tc_cap_007_unknown_arguments():
    """TC-CAP-007: jrc_capability.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_capability.R",
                            [data("normal_n30_mean10_sd1_seed42.csv"), "value", "7.0", "13.0"])


def test_tc_desc_007_unknown_arguments():
    """TC-DESC-007: jrc_descriptive.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_descriptive.R",
                            [data("normal_n30_mean10_sd1_seed42.csv"), "value"])


def test_tc_doe_ana_026_unknown_arguments(tmp_path):
    """TC-DOE-ANA-026: jrc_doe_analyse.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_doe_analyse.R",
                            [data("doe_results_full2_3f.csv"), str(tmp_path)])


def test_tc_doe_des_021_unknown_arguments(tmp_path):
    """TC-DOE-DES-021: jrc_doe_design.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_doe_design.R",
                            ["full2", data("doe_factors_3f_2level.csv"), "Strength", str(tmp_path), "3", "2"])


def test_tc_gen_n_006_unknown_arguments(tmp_path):
    """TC-GEN-N-006: jrc_gen_normal.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_gen_normal.R",
                            ["20", "10", "1", str(tmp_path), "42"])


def test_tc_gen_ln_005_unknown_arguments(tmp_path):
    """TC-GEN-LN-005: jrc_gen_lognormal.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_gen_lognormal.R",
                            ["20", "1", "0.5", str(tmp_path), "42"])


def test_tc_gen_sq_005_unknown_arguments(tmp_path):
    """TC-GEN-SQ-005: jrc_gen_sqrt.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_gen_sqrt.R",
                            ["20", "3", "1", str(tmp_path), "42"])


def test_tc_gen_bc_006_unknown_arguments(tmp_path):
    """TC-GEN-BC-006: jrc_gen_boxcox.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_gen_boxcox.R",
                            ["20", "2", "1", str(tmp_path), "42"])


def test_tc_gen_u_005_unknown_arguments(tmp_path):
    """TC-GEN-U-005: jrc_gen_uniform.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_gen_uniform.R",
                            ["20", "1", "2", str(tmp_path), "42"])


def test_tc_grr_007_unknown_arguments():
    """TC-GRR-007: jrc_msa_grr_design.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_msa_grr_design.R",
                            ["20", "process", "1.0"])


def test_tc_norm_009_unknown_arguments():
    """TC-NORM-009: jrc_normality.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_normality.R",
                            [data("normal_n30_mean10_sd1_seed42.csv"), "value"])


def test_tc_out_008_unknown_arguments():
    """TC-OUT-008: jrc_outliers.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_outliers.R",
                            [data("normal_n30_mean10_sd1_seed42.csv"), "value"])


def test_tc_attr_014_unknown_arguments():
    """TC-ATTR-014: jrc_ss_attr.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_attr.R",
                            ["0.95", "0.95", data("normal_n30_mean10_sd1_seed42.csv"), "value", "5.0", "15.0"])


def test_tc_attrck_009_unknown_arguments():
    """TC-ATTRCK-009: jrc_ss_attr_check.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_attr_check.R",
                            ["0.95", "0.95", data("normal_n30_mean10_sd1_seed42.csv"), "value", "5.0", "15.0", "30"])


def test_tc_attrci_009_unknown_arguments():
    """TC-ATTRCI-009: jrc_ss_attr_ci.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_attr_ci.R",
                            ["0.95", data("normal_n30_mean10_sd1_seed42.csv"), "value", "5.0", "15.0"])


def test_tc_disc_012_unknown_arguments():
    """TC-DISC-012: jrc_ss_discrete.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_discrete.R",
                            ["0.95", "0.95"])


def test_tc_discici_011_unknown_arguments():
    """TC-DISCICI-011: jrc_ss_discrete_ci.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_discrete_ci.R",
                            ["0.95", "125", "2"])


def test_tc_equiv_008_unknown_arguments():
    """TC-EQUIV-008: jrc_ss_equivalence.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_equivalence.R",
                            ["0.5", "1.0", "2"])


def test_tc_fat_011_unknown_arguments():
    """TC-FAT-011: jrc_ss_fatigue.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_fatigue.R",
                            ["0.90", "0.95", "2.0", "1.0"])


def test_tc_paired_009_unknown_arguments():
    """TC-PAIRED-009: jrc_ss_paired.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_paired.R",
                            ["0.5", "1.0", "2"])


def test_tc_sigma_009_unknown_arguments():
    """TC-SIGMA-009: jrc_ss_sigma.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_ss_sigma.R",
                            ["1.0", "7", "13"])


def test_tc_ver_017_unknown_arguments():
    """TC-VER-017: jrc_verify_attr.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_verify_attr.R",
                            ["0.95", "0.95", data("normal_n30_mean10_sd1_seed42.csv"), "value", "5.0", "15.0"])


def test_tc_ver_disc_013_unknown_arguments():
    """TC-VER-DISC-013: jrc_verify_discrete.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_verify_discrete.R",
                            ["125", "2", "0.95", "0.95"])


def test_tc_weib_009_unknown_arguments():
    """TC-WEIB-009: jrc_weibull.R stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_weibull.R",
                            [data("weibull_n20_seed42.csv"), "cycles", "status"])


def test_tc_ccsv_011_unknown_arguments():
    """TC-CCSV-011: jrc_convert_csv.py stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_convert_csv.py",
                            [data("convert_multicolumn.txt"), "ForceN", "3", "tab"])


def test_tc_ctxt_009_unknown_arguments():
    """TC-CTXT-009: jrc_convert_txt.py stops at an extra value and at a misspelled option"""
    check_unknown_arguments(run, "jrc_convert_txt.py",
                            [data("convert_singlecolumn.txt"), "150", "200"])
