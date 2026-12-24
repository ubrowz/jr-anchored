"""
OQ test suite — Operating-domain module: jrc_dom_dupcheck

Maps to validation plan JR-VP-DOM-001 as follows:

  TC-DOM-DUP-001  ids, the prototype's case (train 1, 2, 3, 3; test 3.0, 4,
                  5, 5) -> 3 unique test identifiers, 1 shared ('3.0' = '3');
                  report <YYYYMMDD_HHMMSS>_jrc_dom_dupcheck.md; equals the
                  independent reference (prototype, Python)
  TC-DOM-DUP-002  ids, a second set with no shared identifier and an empty
                  identifier -> 3 identifiers, "No identifier occurs in both
                  tables"; named sets; equals reference
  TC-DOM-DUP-003  Demo data: 6 of 3,700 patients also in the training ids
                  (planted leak); equals reference
  TC-DOM-DUP-004  files: 3 of 4 byte-identical to the reference (also in a
                  subfolder, a name with a space), 2 duplicates within the
                  set, copies mapped to the first reference file, hidden file
                  skipped, same-size different content not matched; equals
                  reference
  TC-DOM-DUP-005  files, no copy -> "No test files matched"; equals reference
  TC-DOM-DUP-006  .lst list with absolute paths -> equals reference; with
                  relative paths -> resolved against the .lst folder
  TC-DOM-DUP-007  A single file as reference and as test set
  TC-DOM-DUP-008  --pairs -> CSV with every reference and within-set pair
  TC-DOM-DUP-009  --review 1 -> one row per list, counts still complete
  TC-DOM-DUP-010  450 files (250 copies of 50 reference files, 200 new) ->
                  counts equal an independent hashlib SHA-256 computation
                  (exercises batched hashing)
  TC-DOM-DUP-011  No check given -> non-zero exit
  TC-DOM-DUP-012  images / signals / vectors -> refused: not in this version
  TC-DOM-DUP-013  Unknown check -> non-zero exit
  TC-DOM-DUP-014  ids without --column -> non-zero exit
  TC-DOM-DUP-015  Column not in table -> non-zero exit, columns listed
  TC-DOM-DUP-016  No --test -> non-zero exit
  TC-DOM-DUP-017  No --reference -> non-zero exit
  TC-DOM-DUP-018  Path not found -> non-zero exit
  TC-DOM-DUP-019  Folder without usable files -> non-zero exit
  TC-DOM-DUP-020  --review not a whole number >= 0 -> non-zero exit
  TC-DOM-DUP-021  Direct Rscript call without RENV_PATHS_ROOT -> non-zero
  TC-DOM-DUP-022  Training table with a stray quote -> stops, no report
  TC-DOM-DUP-023  Identifier column empty in either table -> non-zero exit
  TC-DOM-DUP-024  Some rows without an identifier -> counted in the report
  TC-DOM-DUP-025  --test NAME=PATH -> the run log has the SHA-256 of the file
  TC-DOM-DUP-026  Compared folders -> run log holds the file count and the
                  hash of the sorted "md5  path" lines (hashlib)
  TC-DOM-DUP-027  Empty --column -> stop that names the option

Scope (decided 2026-12-23): v1 has the ids and files checks only. The
prototype's image, signal and vector similarity checks need unpinned
packages, and similarity cannot show shared sources. The reference's closing
line for files names those checks; it is left out of the comparison.
"""
import csv
import hashlib
import os
import re
import sys
import time

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from conftest import run, combined, data, report_path, report_text, same_report, write_table, run_log, run_direct_rscript

SCRIPT = "jrc_dom_dupcheck.R"
TRAIN, EXT, SITEB = data("dup_files/train"), data("dup_files/external"), data("dup_files/siteB")


def ids_args():
    return ["ids", "--reference", data("dom_dup_train.csv"), "--test", data("dom_dup_test.csv"),
            "--test", "clean=" + data("dom_dup_clean.csv"), "--column", "patient"]


def result_rows(md):
    body = md.split("## Result", 1)[1].split("\n\n", 2)[1]
    rows = [[c.strip() for c in l.strip("|").split("|")] for l in body.splitlines() if l.startswith("| ")]
    return {r[0]: r[1:] for r in rows[2:]}


class TestDomDupcheck:

    def test_tc_dom_dup_001_ids_prototype_case(self):
        args = ids_args()
        r = run(SCRIPT, *args)
        assert r.returncode == 0, combined(r)
        assert re.search(r"\d{8}_\d{6}_jrc_dom_dupcheck\.md$", report_path(r))
        md = report_text(r)
        assert "Reference (training) set: dom_dup_train.csv, 3 identifiers." in md
        assert result_rows(md)["dom_dup_test.csv"] == ["3", "1", "33.3%", "\u2014"]
        assert "| 3 | 3 | 1.000 |" in md
        same_report(r, "dupcheck", *args)

    def test_tc_dom_dup_002_ids_clean_set(self):
        args = ["ids", "--reference", data("dom_dup_train.csv"), "--test", "clean=" + data("dom_dup_clean.csv"),
                "--column", "patient"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert result_rows(md)["clean"] == ["3", "0", "0.0%", "\u2014"]
        assert "No identifier occurs in both tables." in md
        same_report(r, "dupcheck", *args)

    def test_tc_dom_dup_003_demo_leak(self):
        args = ["ids", "--reference", data("demo_train_ids.csv"), "--test", "demo=" + data("demo_ecg_predictions.csv"),
                "--column", "patient_id"]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "**Not independent.** demo: 6 of 3,700 identifiers also occur in the reference." in md
        same_report(r, "dupcheck", *args)

    def test_tc_dom_dup_004_files(self):
        args = ["files", "--reference", TRAIN, "--test", EXT, "--test", "B=" + SITEB]
        r = run(SCRIPT, *args)
        md = report_text(r)
        assert "Reference (training) set: train, 4 files." in md          # .hidden skipped
        rows = result_rows(md)
        assert rows["external"] == ["4", "3", "75.0%", "2"] and rows["B"] == ["2", "0", "0.0%", "0"], rows
        assert "| external/copy one.bin | train/a.bin | 1.000 |" in md      # first reference file, not a_copy.bin
        assert "| deep/c again.bin | sub/c.bin | 1.000 |" in md
        assert "| external/copy one.bin | external/copy2.bin | 1.000 |" in md
        assert "Similarity checks for those are not part of this version" in md
        same_report(r, "dupcheck", *args)

    def test_tc_dom_dup_005_files_clean(self):
        args = ["files", "--reference", TRAIN, "--test", SITEB]
        r = run(SCRIPT, *args)
        assert "No test files matched the reference with this method." in report_text(r)
        same_report(r, "dupcheck", *args)

    def test_tc_dom_dup_006_lst_lists(self, tmp_path):
        absl = tmp_path / "abs.lst"
        absl.write_text("\n".join(os.path.join(EXT, n) for n in ("copy2.bin", "new.bin")) + "\n\n")
        args = ["files", "--reference", TRAIN, "--test", "L=" + str(absl)]
        r = run(SCRIPT, *args)
        assert result_rows(report_text(r))["L"] == ["2", "1", "50.0%", "0"]
        same_report(r, "dupcheck", *args)
        sub = tmp_path / "set"; sub.mkdir()
        (sub / "k.bin").write_bytes(b"xyz")
        (tmp_path / "rel.lst").write_text("set/k.bin\n")
        r = run(SCRIPT, "files", "--reference", TRAIN, "--test", "R=" + str(tmp_path / "rel.lst"))
        assert result_rows(report_text(r))["R"] == ["1", "1", "100.0%", "0"], combined(r)

    def test_tc_dom_dup_007_single_files(self):
        r = run(SCRIPT, "files", "--reference", os.path.join(TRAIN, "b.bin"),
                "--test", os.path.join(EXT, "copy2.bin"))
        md = report_text(r)
        assert "Reference (training) set: b.bin, 1 files." in md
        assert result_rows(md)["copy2.bin"] == ["1", "0", "0.0%", "0"]

    def test_tc_dom_dup_008_pairs_csv(self):
        r = run(SCRIPT, "files", "--reference", TRAIN, "--test", EXT, "--pairs")
        m = re.search(r"Pairs written: (\S+_jrc_dom_dupcheck_pairs\.csv)", combined(r))
        assert m, combined(r)
        with open(m.group(1), encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        assert rows[0] == ["test_set", "kind", "case", "match", "similarity"]
        kinds = [(row[1], os.path.basename(row[2]), os.path.basename(row[3])) for row in rows[1:]]
        assert kinds == [("reference", "copy one.bin", "a.bin"), ("reference", "copy2.bin", "a.bin"),
                         ("reference", "c again.bin", "c.bin"), ("within", "copy one.bin", "copy2.bin")], kinds

    def test_tc_dom_dup_009_review_limit(self):
        md = report_text(run(SCRIPT, "files", "--reference", TRAIN, "--test", EXT, "--review", "1"))
        assert "Closest matches with the reference (first 1 of 3):" in md
        assert md.count("| 1.000 |") == 2
        assert result_rows(md)["external"][1] == "3"

    def test_tc_dom_dup_010_many_files_hashlib(self, tmp_path):
        ref, test = tmp_path / "ref", tmp_path / "test"
        ref.mkdir(); test.mkdir()
        for i in range(50):
            (ref / f"r{i:03d}.dat").write_bytes(f"content-{i}".encode() * 50)
        for j in range(250):
            (test / f"c{j:03d}.dat").write_bytes(f"content-{j % 50}".encode() * 50)
        for j in range(200):
            (test / f"n{j:03d}.dat").write_bytes(f"other-{j}".encode() * 50)
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        refh = {sha(p) for p in ref.iterdir()}
        th = [sha(p) for p in sorted(test.iterdir())]
        matched = sum(h in refh for h in th)
        within = sum(th.count(h) > 1 for h in th)
        md = report_text(run(SCRIPT, "files", "--reference", str(ref), "--test", str(test)))
        assert result_rows(md)["test"] == ["450", str(matched), f"{matched / 450:.1%}", str(within)]
        assert (matched, within) == (250, 250)

    def test_tc_dom_dup_011_check_required(self):
        r = run(SCRIPT, "--reference", TRAIN, "--test", EXT)
        assert r.returncode != 0
        assert "Give the check: ids or files." in combined(r)

    def test_tc_dom_dup_012_similarity_checks_refused(self):
        for kind in ("images", "signals", "vectors"):
            r = run(SCRIPT, kind, "--reference", TRAIN, "--test", EXT)
            assert r.returncode != 0
            assert f"the '{kind}' check is not in this version" in combined(r)

    def test_tc_dom_dup_013_unknown_check(self):
        r = run(SCRIPT, "hashes", "--reference", TRAIN, "--test", EXT)
        assert r.returncode != 0
        assert "the check must be ids or files, not 'hashes'" in combined(r)

    def test_tc_dom_dup_014_ids_needs_column(self):
        r = run(SCRIPT, "ids", "--reference", data("dom_dup_train.csv"), "--test", data("dom_dup_test.csv"))
        assert r.returncode != 0
        assert "ids needs --column" in combined(r)

    def test_tc_dom_dup_015_column_not_found(self):
        r = run(SCRIPT, "ids", "--reference", data("dom_dup_train.csv"), "--test", data("dom_dup_test.csv"),
                "--column", "pid")
        assert r.returncode != 0
        assert "no column 'pid'; available: patient, x" in combined(r)

    def test_tc_dom_dup_016_test_required(self):
        r = run(SCRIPT, "files", "--reference", TRAIN)
        assert r.returncode != 0
        assert "give at least one --test" in combined(r)

    def test_tc_dom_dup_017_reference_required(self):
        r = run(SCRIPT, "files", "--test", EXT)
        assert r.returncode != 0
        assert "--reference is required" in combined(r)

    def test_tc_dom_dup_018_path_not_found(self):
        r = run(SCRIPT, "files", "--reference", TRAIN, "--test", os.path.join(TRAIN, "..", "nope"))
        assert r.returncode != 0
        assert "not found:" in combined(r)

    def test_tc_dom_dup_019_no_usable_files(self, tmp_path):
        (tmp_path / ".only_hidden").write_bytes(b"x")
        r = run(SCRIPT, "files", "--reference", TRAIN, "--test", str(tmp_path))
        assert r.returncode != 0
        assert "no usable files in" in combined(r)

    def test_tc_dom_dup_020_bad_review(self):
        r = run(SCRIPT, "files", "--reference", TRAIN, "--test", EXT, "--review", "1.5")
        assert r.returncode != 0
        assert "--review must be a whole number >= 0" in combined(r)

    def test_tc_dom_dup_021_direct_rscript_blocked_without_renv(self):
        r = run_direct_rscript("repos/dom/R/jrc_dom_dupcheck.R", "files", "--reference", TRAIN, "--test", EXT)
        assert r.returncode != 0
        assert "RENV_PATHS_ROOT" in combined(r)

    def test_tc_dom_dup_022_irregular_table_stops(self, tmp_path):
        ref = write_table(tmp_path, "train.csv", ["patient_id", "probe"],
                          [[f"p{i}", '5" probe' if i == 3 else "A"] for i in range(20)])
        tst = write_table(tmp_path, "test.csv", ["patient_id"], [[f"p{i}"] for i in range(10, 15)])
        r = run(SCRIPT, "ids", "--reference", ref, "--test", f"t={tst}", "--column", "patient_id")
        assert r.returncode != 0
        assert "line 5 has a stray" in combined(r) and "Report written" not in combined(r)

    def _ids(self, folder, name, ids):
        return write_table(folder, name, ["patient_id", "x"], [[v, 1] for v in ids])

    def test_tc_dom_dup_023_empty_identifier_column(self, tmp_path):
        full = self._ids(tmp_path, "full.csv", [f"p{i}" for i in range(10)])
        none = self._ids(tmp_path, "none.csv", [""] * 10)
        for ref, tst in ((none, full), (full, none)):
            r = run(SCRIPT, "ids", "--reference", ref, "--test", f"t={tst}", "--column", "patient_id")
            assert r.returncode != 0
            assert "column 'patient_id' has no identifiers" in combined(r)
            assert "Report written" not in combined(r)

    def test_tc_dom_dup_024_rows_without_identifier_are_reported(self, tmp_path):
        ref = self._ids(tmp_path, "ref.csv", ["a", "b", "", "", "c"])
        tst = self._ids(tmp_path, "tst.csv", ["x", "y"])
        md = report_text(run(SCRIPT, "ids", "--reference", ref, "--test", f"t={tst}", "--column", "patient_id"))
        assert "**Not compared:** 2 of 5 rows of ref.csv have no identifier in 'patient_id'." in md, md
        assert "rows of tst.csv" not in md

    def test_tc_dom_dup_025_named_test_file_is_in_the_run_log(self, tmp_path):
        name = f"tst_{os.getpid()}.csv"
        ref = self._ids(tmp_path, "ref.csv", ["a", "b"])
        tst = self._ids(tmp_path, name, ["x", "y"])
        r = run(SCRIPT, "ids", "--reference", ref, "--test", f"t={tst}", "--column", "patient_id")
        assert r.returncode == 0, combined(r)
        with open(run_log(), encoding="utf-8", errors="replace") as fh:
            entries = [l.rstrip("\n").split("\t") for l in fh if name in l and "jrrun_input" in l]
        with open(tst, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        assert entries and entries[-1][-1] == digest, entries

    def test_tc_dom_dup_026_folders_are_in_the_run_log(self, tmp_path):
        name = f"train set {time.time_ns()}"          # unique: the log keeps earlier runs
        ref, tst = tmp_path / name, tmp_path / "test"
        (ref / "sub").mkdir(parents=True)
        tst.mkdir()
        for path, content in ((ref / "b.bin", b"1"), (ref / "sub" / "a.bin", b"2"), (tst / "c.bin", b"3")):
            path.write_bytes(content)
        run(SCRIPT, "files", "--reference", str(ref), "--test", f"demo={tst}")
        lines = sorted(f"{hashlib.md5(f.read_bytes()).hexdigest()}  {f.relative_to(ref).as_posix()}"
                       for f in ref.rglob("*") if f.is_file())
        digest = hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
        with open(run_log(), encoding="utf-8", errors="replace") as fh:
            entries = [l.rstrip("\n").split("\t") for l in fh if name in l and "jrrun_input" in l]
        assert entries and entries[-1][2:] == [f"{name} (2 files)", digest], entries

    def test_tc_dom_dup_027_empty_argument(self, tmp_path):
        p = self._ids(tmp_path, "ref.csv", ["a", "b"])
        r = run(SCRIPT, "ids", "--reference", p, "--test", p, "--column", "")
        assert r.returncode != 0 and "empty argument after --column" in combined(r), combined(r)
