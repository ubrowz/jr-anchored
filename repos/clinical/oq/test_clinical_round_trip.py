"""
clinical OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import out, printed, write  # noqa: E402


def test_tc_clin_dxroc_021_cutoff_gives_same_accuracy(tmp_path):
    """TC-CLIN-DXROC-021: the printed cutoff gives the same sensitivity and specificity in jrc_clinical_dx_accuracy"""
    ref = [1] * 12 + [0] * 12
    base = [1.4, 0.9, 2.1, 0.3, 1.7, 0.65271694, 1.2, 0.8, 2.4, 1.9, 0.1, 1.1,
            0.2, -0.5, 0.65271612, 0.4, -1.1, 0.0, 0.5, -0.3, 0.7, -0.8, 0.35, -1.6]
    for i, (scale, shift, side) in enumerate(((1, 0, "higher"), (100, 1000, "higher"), (-1, 0, "lower"), (-1e6, 5e6, "lower"))):
        score = [round(b * scale + shift, 8) for b in base]
        text = out(run("jrc_clinical_dx_roc.R", write(tmp_path, f"roc{i}.csv", id=range(24), reference=ref, score=score),
                       "--direction", side))
        cut = float(printed(text, "score [<>]="))
        assert cut in score, (cut, score)
        result = [int(s >= cut if side == "higher" else s <= cut) for s in score]
        again = out(run("jrc_clinical_dx_accuracy.R", write(tmp_path, f"acc{i}.csv", id=range(24), reference=ref, result=result)))
        for label in ("Sensitivity +:", "Specificity +:"):
            assert printed(text, label) == printed(again, label), (i, cut, label)
