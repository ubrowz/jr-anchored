"""
spc OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, data, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import out, printed  # noqa: E402


def test_tc_spc_imr_024_printed_limits_give_same_signals():
    """TC-SPC-IMR-024: the printed limits, entered with --ucl and --lcl, flag the same points"""
    for name in ("imr_ooc.csv", "imr_stable.csv"):
        text = out(run("jrc_spc_imr.R", data(name)))
        again = out(run("jrc_spc_imr.R", data(name), "--ucl", printed(text, r"\n +UCL:"), "--lcl", printed(text, r"\n +LCL:")))
        def flagged(s):
            return [line.split() for line in s.split("Process Stability")[1].split("MR chart")[0].split("---")[1:]
                    for line in line.splitlines() if "[" in line]
        assert flagged(text) == flagged(again)
        assert (len(flagged(text)) > 0) is (name == "imr_ooc.csv"), text
