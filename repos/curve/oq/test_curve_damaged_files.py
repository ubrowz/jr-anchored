"""
Curve OQ: damaged data files (docs/RELEASE_QUALITY.md, check 2).
"""

from conftest import combined, data, run


def _slope(tmp_path, name, content):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "linear.csv").write_bytes(content)
    with open(data("test_slope.cfg"), encoding="utf-8") as fh:
        (folder / "slope.cfg").write_text(fh.read(), encoding="utf-8")
    return run("jrc_curve_properties.py", str(folder / "slope.cfg"))


def _lines():
    with open(data("linear.csv"), encoding="utf-8") as fh:
        return fh.read().rstrip("\n").split("\n")


def test_tc_curve_v_010_damaged_files(tmp_path):
    """TC-CURVE-V-010: stray quotes, a decimal comma and a character that is not UTF-8 are refused"""
    rows = _lines()
    rows[5] = '"' + rows[5]
    rows[15] += '"'
    r = _slope(tmp_path, "quotes", "\n".join(rows).encode())
    assert r.returncode != 0 and "line 6 has a stray" in combined(r), combined(r)
    rows = _lines()
    rows[5] = "2,5,4,5"
    r = _slope(tmp_path, "comma", "\n".join(rows).encode())
    assert r.returncode != 0 and "more fields than" in combined(r), combined(r)
    rows = _lines()
    rows[5] += "\u00fc"
    r = _slope(tmp_path, "latin1", "\n".join(rows).encode("cp1252"))
    assert r.returncode != 0 and "not UTF-8" in combined(r), combined(r)


def test_tc_curve_v_011_excel_file_and_nan(tmp_path):
    """TC-CURVE-V-011: an Excel "CSV UTF-8" file is read; nan is skipped with a message"""
    rows = _lines()
    r = _slope(tmp_path, "excel", b"\xef\xbb\xbf" + "\r\n".join(rows).encode())
    assert r.returncode == 0, combined(r)
    assert f"Rows loaded  : {len(rows) - 1}" in combined(r) or f": {len(rows) - 1} rows" in combined(r), combined(r)
    rows[5] = rows[5].split(",")[0] + ",nan"
    r = _slope(tmp_path, "nan", "\n".join(rows).encode())
    assert r.returncode == 0 and "Row 6" in combined(r), combined(r)


def test_tc_curve_v_013_line_break_in_a_quoted_cell(tmp_path):
    """TC-CURVE-V-013: a quoted cell may hold a line break, the delimiter and doubled quotes; an unclosed one is refused"""
    rows = [f"{line},note" if i == 0 else f"{line},ok" for i, line in enumerate(_lines())]
    n = len(rows) - 1
    rows[4] = rows[4][:-2] + '"first, 5"" tube\nsecond"'
    r = _slope(tmp_path, "break", "\n".join(rows).encode())
    assert r.returncode == 0 and f"Rows loaded  : {n}" in combined(r), combined(r)
    pair = rows[:6] + ['"' + rows[6]] + rows[7:9] + [rows[9] + '"'] + rows[10:]   # swallows three rows
    r = _slope(tmp_path, "pair", "\n".join(pair).encode())
    assert r.returncode != 0 and "has a stray or unclosed" in combined(r), combined(r)
    rows[8] = rows[8][:-2] + '"open'
    r = _slope(tmp_path, "open", "\n".join(rows).encode())
    assert r.returncode != 0 and "line 10 has a stray or unclosed" in combined(r), combined(r)


def test_tc_curve_v_014_missing_cell_whitespace(tmp_path):
    """TC-CURVE-V-014: whitespace-separated row with a missing cell is skipped with a message, not read from another column"""
    (tmp_path / "w.csv").write_text("t x y\n" + "".join(f"{i} {i} {2 * i}\n" if i != 4 else "4 99\n" for i in range(12)), encoding="utf-8")
    (tmp_path / "w.cfg").write_text("[data]\nfile = w.csv\nx_col = t\ny_col = x\ndelimiter = whitespace\n\n[global]\nmax_y = yes\n",
                                    encoding="utf-8")
    r = run("jrc_curve_properties.py", str(tmp_path / "w.cfg"))
    out = combined(r)
    assert r.returncode == 0 and "Row 6: 2 cells, the header has 3" in out and "Rows loaded  : 11" in out, out
