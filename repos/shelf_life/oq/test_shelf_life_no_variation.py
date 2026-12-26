"""
shelf_life OQ: data without variation (v5.1.4).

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


def test_tc_shelf_pool_017_no_variation(tmp_path):
    """TC-SHELF-POOL-017: identical batches without scatter are pooled; parallel ones share the slope only"""
    def rows(shift):
        return [(b, t, round(100.1 + shift * k - 0.3 * t, 1)) for k, b in enumerate("ABC") for t in (0, 3, 6, 9, 12, 18)]
    for shift, decision in ((0, "FULL POOL"), (1, "PARTIAL POOL")):
        r = run("jrc_shelf_life_poolability.R", table(tmp_path, "batch,time,value", rows(shift)))
        assert r.returncode == 0 and decision in output(r), output(r)
    r = run("jrc_shelf_life_poolability.R",
            table(tmp_path, "batch,time,value", [(b, t, 10.3) for b in "ABC" for t in (0, 3, 6, 9)]))
    assert r.returncode == 0 and "FULL POOL" in output(r), output(r)
