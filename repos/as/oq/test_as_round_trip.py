"""
as OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import out, printed, write  # noqa: E402


def test_tc_as_attr_016_plan_gives_same_risks(tmp_path):
    """TC-AS-ATTR-016: the jrc_as_attributes plan has the same risks in jrc_as_oc_curve and c is applied by jrc_as_evaluate"""
    plan = out(run("jrc_as_attributes.R", 500, 0.01, 0.10)).split("Double")[0]
    n, c = printed(plan, r"Sample size \(n\):"), printed(plan, r"Acceptance number \(c\):")
    oc = out(run("jrc_as_oc_curve.R", n, c, "--lot-size", 500, "--aql", 0.01, "--rql", 0.10))
    assert abs(1 - float(printed(oc, r"\n +0\.010 ")) - float(printed(plan, r"risk \(α\):"))) < 1.1e-4
    assert abs(float(printed(oc, r"\n +0\.100 ")) - float(printed(plan, r"risk +\(β\):"))) < 1.1e-4
    for bad, verdict in ((int(c), "ACCEPT"), (int(c) + 1, "REJECT")):
        f = write(tmp_path, f"lot{bad}.csv", id=range(int(n)), result=[1] * bad + [0] * (int(n) - bad))
        assert f"Verdict: {verdict}" in out(run("jrc_as_evaluate.R", f, "--type", "attributes", "--c", c))
