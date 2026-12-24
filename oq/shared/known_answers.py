"""
Known-answer checks for all OQ suites (docs/RELEASE_QUALITY.md, check 1).

The expected values in known_answers/known_answers.json were calculated outside
the scripts, in Python with SciPy (known_answers/reference.py).
"""

import glob
import json
import os
import re

SHARED = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SHARED))
NUMBER = r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def numbers_after(text, label, count):
    """The first numbers printed after the label (confidence levels skipped)."""
    m = re.search(label, text)
    assert m, f"{label!r} not found in:\n{text}"
    rest = re.sub(r"\d+% CI", "CI", text[m.end():m.end() + 600])
    return [float(v) for v in re.findall(NUMBER, rest)[:count]]


def check_known_answers(run, tmp_path, script):
    with open(os.path.join(SHARED, "known_answers", "known_answers.json"), encoding="utf-8") as fh:
        cases = json.load(fh)[script]
    wrong = []
    for i, case in enumerate(cases):
        out_dir = tmp_path / str(i)
        out_dir.mkdir()
        args = [str(out_dir) if a == "OUT"
                else os.path.join(ROOT, *a.split("/")) if re.search(r"/.*\.(csv|cfg)$", a)
                else a for a in case["args"]]
        r = run(script, *args)
        text = (r.stdout or "") + (r.stderr or "")
        assert r.returncode == 0, text
        for page in glob.glob(str(out_dir / "*.html")):
            with open(page, encoding="utf-8") as fh:
                text += fh.read().replace("</td><td", "</td> <td")
        text = re.sub(r"(<td)[^>]*>([^<]*)(</td>)", r"\1>\2\3", text)
        for check in case["checks"]:
            if isinstance(check, str):
                if check.startswith("RULES "):
                    found = {int(n) for g in re.findall(r"\[(\d(?:, \d)*)\]", text) for n in g.split(", ")}
                    ok = sorted(found) == [int(n) for n in check[6:].split(",") if n]
                else:
                    ok = check in text
                if not ok:
                    wrong.append(f"{case['args']}: expected {check!r}")
                continue
            label, expected, tol = check
            got = numbers_after(text, label, len(expected))
            if len(got) != len(expected) or any(abs(g - e) > tol + 1e-9 for g, e in zip(got, expected)):
                wrong.append(f"{case['args']}: {label!r} gave {got}, expected {expected} (+/- {tol})")
    assert not wrong, "\n".join(wrong)
