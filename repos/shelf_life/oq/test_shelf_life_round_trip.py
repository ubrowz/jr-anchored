"""
shelf_life OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import newest, out, printed, write  # noqa: E402


def test_tc_shelf_lin_027_shelf_life_meets_spec(tmp_path, monkeypatch):
    """TC-SHELF-LIN-027: the printed shelf life meets the limit in jrc_shelf_life_extrapolate, also for batches, log and a rising value"""
    t = [m for m in (0, 3, 6, 9, 12, 18, 24) for _ in range(3)]
    noise = [0.31, -0.42, 0.11, -0.25, 0.38, 0.07, -0.51, 0.22, 0.44, -0.13, -0.36, 0.28, 0.05, -0.47, 0.33,
             0.19, -0.29, -0.08, 0.41, -0.17, 0.02]
    for i, (sign, step, extra) in enumerate(((-1, 0, []), (-1, 0, ["--transform", "log"]), (1, 0, []), (-1, 1.5, []),
                                             (-1, 1.5, ["--transform", "log"]), (1, 1.5, []))):
        y = [round(100 + sign * 0.55 * a + e + (step if j % 3 == 1 else 0), 3) for j, (a, e) in enumerate(zip(t, noise))]
        cols = {"batch": ["A", "B", "C"] * 7} if step else {}
        limit = 80 if sign < 0 else 120
        folder = tmp_path / str(i)
        folder.mkdir()
        monkeypatch.setenv("JR_OUT_DIR", str(folder))
        text = out(run("jrc_shelf_life_linear.R", write(tmp_path, f"d{i}.csv", **cols, time=t, value=y), limit, 0.95,
                       "--direction", "low" if sign < 0 else "high", *extra))
        life = printed(text, "crosses spec limit at:")
        text = out(run("jrc_shelf_life_extrapolate.R", newest(folder, "*_model.csv"), life))
        bound = float(printed(text, "(?:Lower|Upper) one-sided 95% CI bound:"))
        assert abs(bound - limit) < 2e-4 and "has crossed" not in text, (i, life, text)


def test_tc_shelf_lin_028_far_extrapolation_warned(tmp_path):
    """TC-SHELF-LIN-028: an estimate of more than twice the last time point gets a warning"""
    t = [m for m in (0, 6, 12, 18, 24) for _ in range(3)]
    for slope, far in ((0.30, True), (0.80, False)):
        y = [round(100 - slope * a + (0.2, -0.1, 0.05)[j % 3], 3) for j, a in enumerate(t)]
        text = out(run("jrc_shelf_life_linear.R", write(tmp_path, f"s{slope}.csv", time=t, value=y), 80, 0.95))
        assert (float(printed(text, "crosses spec limit at:")) > 48) is far, text
        assert ("more than twice the last time point" in text) is far, text
