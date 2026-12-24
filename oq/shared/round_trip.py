"""
Round-trip checks for all OQ suites (docs/RELEASE_QUALITY.md, check 3).

A printed value that a user carries forward is copied from the output exactly
as printed and fed into the next script, which must give the same decision.
"""

import glob
import os
import re

NUMBER = r"([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"


def out(r):
    text = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, text
    return text


def printed(text, label):
    """The first number after the label, as text."""
    m = re.search(label + r"\s*" + NUMBER, text)
    assert m, f"{label!r} not found in:\n{text}"
    return m.group(1)


def write(tmp_path, name, **cols):
    path = tmp_path / name
    rows = [",".join(cols)] + [",".join(str(v) for v in row) for row in zip(*cols.values())]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(path)


def newest(folder, pattern):
    return max(glob.glob(os.path.join(str(folder), pattern)), key=os.path.getmtime)
