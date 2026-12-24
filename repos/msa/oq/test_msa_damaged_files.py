"""
MSA OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file refuses a stray quote, a short row, a
character that is not UTF-8 and text in a number column, and reads a file saved
by Excel as "CSV UTF-8" with the same results.
"""

import os
import sys

from conftest import PROJECT_ROOT, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from damaged_files import check_damaged_files  # noqa: E402


def test_tc_msa_grr_019_damaged_files(tmp_path):
    """TC-MSA-GRR-019: jrc_msa_gauge_rr.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_msa_gauge_rr.R",
                        ["FILE"],
                        data("gauge_rr_balanced.csv"), "value")


def test_tc_msa_ngr_013_damaged_files(tmp_path):
    """TC-MSA-NGR-013: jrc_msa_nested_grr.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_msa_nested_grr.R",
                        ["FILE"],
                        data("nested_grr_good.csv"), "value")


def test_tc_msa_lb_013_damaged_files(tmp_path):
    """TC-MSA-LB-013: jrc_msa_linearity_bias.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_msa_linearity_bias.R",
                        ["FILE"],
                        data("linearity_bias_good.csv"), "value")


def test_tc_msa_t1_014_damaged_files(tmp_path):
    """TC-MSA-T1-014: jrc_msa_type1.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_msa_type1.R",
                        ["FILE", "--reference", "10.000", "--tolerance", "0.5"],
                        data("type1_good.csv"), "value")


def test_tc_msa_att_013_damaged_files(tmp_path):
    """TC-MSA-ATT-013: jrc_msa_attribute.R refuses damaged files and reads an Excel file"""
    check_damaged_files(run, tmp_path, "jrc_msa_attribute.R",
                        ["FILE"],
                        data("attribute_with_ref.csv"), "trial")
