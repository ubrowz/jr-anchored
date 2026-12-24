"""
curve OQ: known answers (docs/RELEASE_QUALITY.md, check 1).

The expected results were calculated without the scripts, in Python with SciPy
(oq/shared/known_answers/reference.py).
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from known_answers import check_known_answers  # noqa: E402


def test_tc_curve_v_012_known_answers(tmp_path):
    """TC-CURVE-V-012: jrc_curve_properties.py gives the results calculated independently in SciPy"""
    check_known_answers(run, tmp_path, "jrc_curve_properties.py")
