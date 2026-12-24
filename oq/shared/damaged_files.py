"""
Shared damaged-file checks for all OQ suites (docs/RELEASE_QUALITY.md, check 2).

Every script that reads a data file must read the whole file or stop and say
why. check_damaged_files() takes a command that works and repeats it on damaged
copies of the data file.
"""

import os
import re


def _split(path):
    """Lines of the file and the index of the header (after # comment lines)."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().rstrip("\n").split("\n")
    return lines, next(i for i, l in enumerate(lines) if not l.startswith("#"))


def write_copy(tmp_path, name, path, data):
    """Write data (bytes) under the original file name, in its own folder."""
    folder = tmp_path / name
    folder.mkdir()
    out = folder / os.path.basename(path)
    out.write_bytes(data)
    return str(out)


def with_cell(path, column, value, row=2):
    """The file as bytes, with one cell of a data row (1-based) replaced."""
    lines, h = _split(path)
    j = [c.strip('"') for c in lines[h].split(",")].index(column)
    fields = lines[h + row].split(",")
    fields[j] = value
    lines[h + row] = ",".join(fields)
    return ("\n".join(lines) + "\n").encode("utf-8")


def results(r):
    """Printed results: every line with a number, without paths and times."""
    return [re.sub(r"\s+", " ", l).strip() for l in (r.stdout or "").splitlines()
            if re.search(r"\d", l)
            and not re.search(r"[/\\]|20\d{6}|20\d\d-\d\d-\d\d|\.png|\.html|[Ss]eed", l)]


def refused(r, *texts):
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode != 0, f"a damaged file was accepted:\n{out}"
    for t in texts:
        assert t in out, f"expected {t!r} in:\n{out}"


def check_damaged_files(run, tmp_path, script, args, path, number_column=None,
                        compare=True):
    """args holds the literal "FILE" where the data file goes."""
    def go(p):
        return run(script, *[p if a == "FILE" else a for a in args])

    lines, h = _split(path)
    n = len(lines) - h - 1
    a, b = h + 1 + n // 4, h + 1 + (3 * n) // 4
    if b == a:
        b = a + 1

    def text(edit):
        out = list(lines)
        edit(out)
        return ("\n".join(out) + "\n").encode("utf-8")

    def two_quotes(out):
        out[a] = '5" tube ' + out[a]
        out[b] = '5" tube ' + out[b]

    def short_row(out):
        out[a] = out[a].rsplit(",", 1)[0]

    # Two stray quotes: read.csv() joined all rows between them without a word.
    refused(go(write_copy(tmp_path, "quotes", path, text(two_quotes))),
            f"line {a + 1} has a stray or unclosed double quote")
    refused(go(write_copy(tmp_path, "short", path, text(short_row))),
            f"line {a + 1} has", "but the header has")
    latin1 = text(lambda out: out.__setitem__(a, "\u00fc" + out[a])).decode("utf-8")
    refused(go(write_copy(tmp_path, "latin1", path, latin1.encode("cp1252"))),
            f"line {a + 1} has a character that is not UTF-8")
    if number_column:
        refused(go(write_copy(tmp_path, "text", path,
                              with_cell(path, number_column, "<0.5"))))

    # A valid file as Excel saves it ("CSV UTF-8") gives the same results.
    clean = go(path)
    assert clean.returncode == 0, clean.stderr
    with open(path, "rb") as fh:
        raw = fh.read().replace(b"\r\n", b"\n")
    excel = go(write_copy(tmp_path, "excel", path,
                          b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n")))
    assert excel.returncode == 0, (excel.stdout or "") + (excel.stderr or "")
    if compare:
        assert results(clean), "no results to compare"
        assert results(excel) == results(clean)
