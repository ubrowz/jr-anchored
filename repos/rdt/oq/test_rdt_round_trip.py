"""
rdt OQ: round trip (docs/RELEASE_QUALITY.md, check 3).

Printed values are copied as printed into the next script and must give the same
decision.
"""

import os
import sys

from conftest import PROJECT_ROOT, run

sys.path.insert(0, os.path.join(PROJECT_ROOT, "oq", "shared"))
from round_trip import out, printed, write  # noqa: E402


def test_tc_rdt_plan_015_plan_verifies(tmp_path):
    """TC-RDT-PLAN-015: a test run to the jrc_rdt_plan n passes jrc_rdt_verify, n - 1 does not"""
    for extra, k in (([], 0), (["--beta", 2], 1), (["--beta", 1.2, "--accel_factor", 1.5], 2)):
        claim = ["--reliability", 0.95, "--confidence", 0.90, "--target_life", 1000, *extra]
        n = int(printed(out(run("jrc_rdt_plan.R", *claim, "--k_allowed", k)), rf"\n +k = {k} +n ="))
        for m, verdict in ((n, "PASS"), (n - 1, "FAIL")):
            f = write(tmp_path, f"t{m}_{k}.csv", unit_id=range(m), time=[1000] * m, status=[1] * k + [0] * (m - k))
            assert f"Overall Verdict: {verdict}" in out(run("jrc_rdt_verify.R", f, *claim)), (extra, k, m)


def test_tc_rdt_ver_022_demonstrated_reliability_verifies(tmp_path):
    """TC-RDT-VER-022: the printed reliability passes as claim, and life extension uses no acceleration factor in the help"""
    for n, c, extra, label in ((161, 0.80, [], "R_lower ="), (76, 0.95, ["--beta", 1.2, "--accel_factor", 1.5], "Demonstrated R at 1000:"),
                               (44, 0.80, ["--beta", 3.3, "--accel_factor", 2], "Demonstrated R at 1000:")):
        for k in (0, 2):
            f = write(tmp_path, f"t{n}_{k}.csv", unit_id=range(n), time=[1000] * n, status=[1] * k + [0] * (n - k))
            rest = ["--confidence", c, "--target_life", 1000, *extra]
            r = printed(out(run("jrc_rdt_verify.R", f, "--reliability", 0.5, *rest)), label)
            assert "Overall Verdict: PASS" in out(run("jrc_rdt_verify.R", f, "--reliability", r, *rest)), (n, k, r)
    with open(os.path.join(PROJECT_ROOT, "repos", "rdt", "help", "jrc_rdt_verify.txt"), encoding="utf-8") as fh:
        example = fh.read().split("With life extension")[1].split("Do not add")[0]
    assert "--accel_factor" not in example, example
