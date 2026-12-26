"""
msa OQ: data without variation (v5.1.4).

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


def crossed(value):
    return [(p, o, value(p, o)) for p in range(1, 11) for o in "ABC" for _ in range(2)]


def test_tc_msa_grr_021_no_variation(tmp_path):
    """TC-MSA-GRR-021: all readings equal: a clear stop; equal repeats of different parts: 0% GRR, no huge F or ndc"""
    head = "part,operator,value"
    r = run("jrc_msa_gauge_rr.R", table(tmp_path, head, crossed(lambda p, o: 10.3)))
    assert r.returncode != 0 and "All readings are equal" in output(r), output(r)
    r = run("jrc_msa_gauge_rr.R", table(tmp_path, head, crossed(lambda p, o: round(10.1 + 0.3 * p, 1))))
    out = output(r)
    assert r.returncode == 0 and "(p = 1.0000 > 0.05)" in out, out
    assert "%GRR (%Study Var): 0.00%" in out and "(ndc): \u221e" in out, out


def test_tc_msa_ngr_015_no_variation(tmp_path):
    """TC-MSA-NGR-015: all readings equal: a clear stop; equal repeats: repeatability 0, F infinite"""
    head = "operator,part,replicate,value"

    def rows(value):
        return [(o, p, k, value(i, p)) for i, o in enumerate("ABC") for p in range(1, 6) for k in (1, 2)]
    r = run("jrc_msa_nested_grr.R", table(tmp_path, head, rows(lambda i, p: 10.3)))
    assert r.returncode != 0 and "All readings are equal" in output(r), output(r)
    r = run("jrc_msa_nested_grr.R", table(tmp_path, head, rows(lambda i, p: round(52.1 + 0.3 * p + 0.7 * i, 1))))
    line = next(x for x in output(r).splitlines() if x.strip().startswith("Part(Operator)"))
    assert r.returncode == 0 and line.split()[-2:] == ["Inf", "0.0000"], output(r)
