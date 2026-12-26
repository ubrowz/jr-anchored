"""
corr OQ: data without variation (v5.1.4).

Equal readings leave rounding noise of about 1e-30 instead of 0. A test against
that noise makes everything significant or flags normal values.
"""

import os

from conftest import run


def table(folder, header, rows):
    path = os.path.join(str(folder), "data.csv")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join([header] + [",".join(map(str, r)) for r in rows]) + "\n")
    return path


def output(r):
    return (r.stdout or "") + (r.stderr or "")


def test_tc_corr_p_019_equal_values(tmp_path):
    """TC-CORR-P-019: a column with equal values stops the run and is named"""
    r = run("jrc_corr_pearson.R", table(tmp_path, "x,y", [(i, 10.3) for i in range(1, 13)]))
    assert r.returncode != 0 and "All values in column 'y' are equal" in output(r), output(r)


def test_tc_corr_r_018_equal_values(tmp_path):
    """TC-CORR-R-018: a column with equal values stops the run and is named"""
    r = run("jrc_corr_regression.R", table(tmp_path, "x,y", [(i, 10.3) for i in range(1, 13)]))
    assert r.returncode != 0 and "All values in column 'y' are equal" in output(r), output(r)


def test_tc_corr_s_014_equal_values(tmp_path):
    """TC-CORR-S-014: a column with equal values stops the run and is named"""
    r = run("jrc_corr_spearman.R", table(tmp_path, "x,y", [(i, 10.3) for i in range(1, 13)]))
    assert r.returncode != 0 and "All values in column 'y' are equal" in output(r), output(r)
