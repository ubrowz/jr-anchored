"""
Core OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import newest, out, printed, write  # noqa: E402


def test_tc_disc_011_sample_size_verifies():
    """TC-DISC-011: jrc_ss_discrete n passes jrc_verify_discrete, n - 1 does not"""
    for p, c, f in ((0.95, 0.95, 0), (0.99, 0.90, 1), (0.90, 0.95, 3)):
        n = int(printed(out(run("jrc_ss_discrete.R", p, c)), rf"f = +{f} +n ="))
        assert "PASSED" in out(run("jrc_verify_discrete.R", n, f, p, c))
        assert "PASSED" not in out(run("jrc_verify_discrete.R", n - 1, f, p, c))


def test_tc_discici_010_proportion_verifies():
    """TC-DISCICI-010: the printed jrc_ss_discrete_ci proportion passes jrc_verify_discrete"""
    # Rounded to nearest (v5.1.0) all four were printed too high
    for c, n, f in ((0.95, 59, 0), (0.80, 241, 4), (0.95, 23, 0), (0.90, 91, 5)):
        p = printed(out(run("jrc_ss_discrete_ci.R", c, n, f)), "proportion achieved:")
        assert "PASSED" in out(run("jrc_verify_discrete.R", n, f, p, c)), (c, n, f, p)


def test_tc_attr_013_sample_size_checks():
    """TC-ATTR-013: jrc_ss_attr n passes jrc_ss_attr_check, n - 1 does not"""
    f = os.path.join(PROJECT_ROOT, "oq", "shared", "known_answers", "normal_n15.csv")
    args = (0.95, 0.95, f, "value", 14, 26)
    n = int(printed(out(run("jrc_ss_attr.R", *args)), "required sample size for verification:"))
    assert "PASS:" in out(run("jrc_ss_attr_check.R", *args, n))
    assert "FAIL:" in out(run("jrc_ss_attr_check.R", *args, n - 1))


def test_tc_attrci_008_proportion_verifies():
    """TC-ATTRCI-008: the printed jrc_ss_attr_ci proportion passes jrc_verify_attr"""
    f = os.path.join(PROJECT_ROOT, "oq", "shared", "known_answers", "normal_n30.csv")
    for c, lo, hi in ((0.90, 14.5, "-"), (0.95, 14.6, "-"), (0.90, 14.2, "-"), (0.95, 15.1, 25.3),
                      (0.90, 14.7, 25.9), (0.95, 14.3, 25.8)):
        p = printed(out(run("jrc_ss_attr_ci.R", c, f, "value", lo, hi)), "proportion achieved at [0-9.]+ confidence:")
        text = out(run("jrc_verify_attr.R", p, c, f, "value", lo, hi))
        assert "\u2705" in text and "\u274c" not in text, (c, lo, hi, p, text)


def test_tc_fat_010_sample_size_verifies():
    """TC-FAT-010: jrc_ss_fatigue n demonstrates the reliability at the longer test life"""
    n = int(printed(out(run("jrc_ss_fatigue.R", 0.95, 0.90, 2, 1.5)), r"f = 0 +n ="))
    p = repr(0.95 ** (1.5 ** 2))
    assert "PASSED" in out(run("jrc_verify_discrete.R", n, 0, p, 0.90))
    assert "PASSED" not in out(run("jrc_verify_discrete.R", n - 1, 0, p, 0.90))


def test_tc_gen_bc_005_usage_names_every_argument():
    """TC-GEN-BC-005: the usage line of jrc_gen_boxcox names n"""
    with open(os.path.join(PROJECT_ROOT, "help", "jrc_gen_boxcox.txt"), encoding="utf-8") as fh:
        usage = next(line for line in fh if line.startswith("Usage:"))
    assert usage.split()[2:] == ['"n"', '"shape"', '"scale"', '"output_folder"', '["seed"]'], usage


def test_tc_doe_ana_022_design_file_is_read(tmp_path):
    """TC-DOE-ANA-022: every jrc_doe_design file, filled in, is analysed by jrc_doe_analyse"""
    for kind, factors in (("full2", "doe_factors_3f_2level.csv"), ("full3", "doe_factors_2f_3level.csv"),
                          ("fractional", "doe_factors_4f_2level.csv"), ("pb", "doe_factors_6f.csv")):
        folder = tmp_path / kind
        folder.mkdir()
        out(run("jrc_doe_design.R", kind, os.path.join(PROJECT_ROOT, "oq", "data", factors), "Y", str(folder), 0, 2))
        path = newest(folder, "*.csv")
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().rstrip("\n").split("\n")
        h = next(i for i, line in enumerate(lines) if not line.startswith("#"))
        names = [c.strip('"') for c in lines[h].split(",")]
        y, first = names.index("Y"), 3
        rows = [line.split(",") for line in lines[h + 1:]]
        low = min(float(r[first]) for r in rows)
        for i, r in enumerate(rows):   # only the first factor has an effect
            r[y] = str(round(50 + (float(r[first]) - low) + 0.001 * (i * 7 % 5), 3))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines[:h + 1] + [",".join(r) for r in rows]) + "\n")
        text = out(run("jrc_doe_analyse.R", path, str(folder)))
        assert names[first] in text.split("Significant:")[1].split("\n")[0], text
