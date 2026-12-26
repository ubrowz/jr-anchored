"""
clinical OQ: data without variation (v5.1.4).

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


def test_tc_clin_ancova_017_equal_values(tmp_path):
    """TC-CLIN-ANCOVA-017: an outcome with equal values stops the run"""
    rows = [(i, "a" if i < 11 else "b", 10.3, 70 + i % 7) for i in range(1, 21)]
    r = run("jrc_clinical_ancova.R", table(tmp_path, "id,group,value,prewt", rows), "--covariates", "prewt")
    assert r.returncode != 0 and "All values in column 'value' are equal" in output(r), output(r)
