"""
Core OQ: data without variation (v5.1.4).

Equal readings leave rounding noise of about 1e-30 instead of 0. A test against
that noise makes everything significant or flags normal values.
"""

import os
import re

from conftest import DATA_DIR, run


def table(folder, header, rows):
    path = os.path.join(str(folder), "data.csv")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join([header] + [",".join(map(str, r)) for r in rows]) + "\n")
    return path


def output(r):
    return (r.stdout or "") + (r.stderr or "")


def test_tc_doe_ana_027_equal_centre_points(tmp_path):
    """TC-DOE-ANA-027: equal centre points are no error estimate: Lenth's method, no p-values, curvature not tested"""
    with open(os.path.join(DATA_DIR, "doe_results_full2_2f_cp.csv"), encoding="utf-8") as fh:
        text = re.sub(r"(TRUE,.*,)[0-9.]+", r"\g<1>20.3", fh.read())
    path = tmp_path / "cp.csv"
    path.write_text(text, encoding="utf-8")
    r = run("jrc_doe_analyse.R", str(path), str(tmp_path))
    out = output(r)
    assert r.returncode == 0, out
    assert "no variation at all" in out and "PSE = 4.65" in out, out
    assert "Curvature:    not tested" in out and re.search(r"Significant:\s+none", out), out
    page = next(tmp_path.glob("doe_analysis_*.html")).read_text(encoding="utf-8")
    assert "Curvature detected" not in page
    assert "Curvature test could not be performed: the repeated runs show no variation" in page


def test_tc_out_009_equal_values(tmp_path):
    """TC-OUT-009: one real outlier among 29 equal values is flagged, the equal values are not"""
    rows = [(i, 10.9 if i == 7 else 10.3) for i in range(1, 31)]
    r = run("jrc_outliers.R", table(tmp_path, "id,value", rows), "value")
    assert r.returncode == 0 and "Grubbs: 1 outlier(s) flagged: 7\n" in output(r), output(r)
    r = run("jrc_outliers.R", table(tmp_path, "id,value", [(i, 10.3) for i in range(1, 31)]), "value")
    assert r.returncode == 0 and "Grubbs: no outliers detected" in output(r), output(r)


def test_tc_ba_010_equal_differences(tmp_path):
    """TC-BA-010: equal differences: no proportional bias test; identical methods give bias 0 and no error"""
    (tmp_path / "a").mkdir()
    one = table(tmp_path / "a", "id,value", [(i, round(10.1 + 0.37 * i, 2)) for i in range(1, 31)])
    two = table(tmp_path, "id,value", [(i, round(10.4 + 0.37 * i, 2)) for i in range(1, 31)])
    r = run("jrc_bland_altman.R", one, "value", two, "value")
    assert r.returncode == 0 and "Not tested: all differences are equal" in output(r), output(r)
    r = run("jrc_bland_altman.R", one, "value", one, "value")
    assert r.returncode == 0 and "the 95% CI includes zero" in output(r), output(r)
