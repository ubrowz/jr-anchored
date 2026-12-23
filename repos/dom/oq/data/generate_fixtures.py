"""Generate the dom OQ fixtures. Run once; the CSVs are committed.

    python3 generate_fixtures.py            (from repos/dom/oq/data/)

Each fixture has a planted, known answer; see the test files for the cases.
Standard library only, fixed seeds.
"""
import csv
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "reference"))


def write(name, header, rows, delimiter=","):
    with open(os.path.join(HERE, name), "w", newline="") as fh:
        w = csv.writer(fh, delimiter=delimiter)
        w.writerow(header)
        w.writerows(rows)


def shift_devices():
    """Prototype test table. A: as calibrated. B: scores x0.6 (ranking kept). C: 5 positives."""
    rnd = random.Random(0)
    rows, i = [], 0
    for dev, n_pos, n_neg, scale in (("A", 300, 600, 1.0), ("B", 300, 600, 0.6), ("C", 5, 100, 1.0)):
        for k in range(n_pos + n_neg):
            pos = k < n_pos
            s = rnd.uniform(0.55, 1.0) if pos else rnd.uniform(0.0, 0.5)
            if pos and rnd.random() < 0.02:
                s = rnd.uniform(0.0, 0.5)
            rows.append([i, f"P{i}", dev, int(pos), f"{s * scale:.4f}"])
            i += 1
    write("dom_shift_devices.csv", ["id", "patient", "device", "y", "score"], rows)


def ranks():
    """100 positives with scores 1..100 and 200 negatives with scores 0/200..199/200."""
    rows = [[f"p{i}", f"p{i}", 1, i] for i in range(1, 101)]
    rows += [[f"n{i}", f"n{i}", 0, f"{i / 200:.3f}"] for i in range(200)]
    write("dom_ranks.csv", ["id", "patient", "y", "score"], rows)


def few_and_paired():
    """dom_few_pos: 11 positives. dom_paired_pos: 40 positive records from 20 patients."""
    rows = [[f"p{i}", 1, f"{0.5 + i / 100:.2f}"] for i in range(11)]
    rows += [[f"n{i}", 0, f"{i / 100:.2f}"] for i in range(40)]
    write("dom_few_pos.csv", ["patient", "y", "score"], rows)
    rows = [[f"r{i}", f"p{i // 2}", 1, f"{i / 40:.3f}"] for i in range(40)]
    rows += [[f"s{i}", f"n{i}", 0, f"{i / 400:.4f}"] for i in range(100)]
    write("dom_paired_pos.csv", ["id", "patient", "y", "score"], rows)


def clustered():
    """60 AF patients x 5 records: whether a patient's records are detected is shared within
    the patient (12 patients missed on every record), so the patient-cluster bootstrap bound
    is below the exact bound, which treats the 300 records as independent."""
    rnd = random.Random(3)
    rows, rid = [], 0
    for p in range(60):
        missed_patient = p < 12
        for _ in range(5):
            s = rnd.uniform(0.0, 0.4) if missed_patient else rnd.uniform(0.6, 1.0)
            rows.append([f"R{rid}", f"P{p:03d}", "X", 1, f"{s:.4f}"])
            rid += 1
    for p in range(300):
        rows.append([f"R{rid}", f"N{p:03d}", "X", 0, f"{rnd.uniform(0.0, 0.5):.4f}"])
        rid += 1
    write("dom_clustered.csv", ["id", "patient", "device", "y", "score"], rows)


def messy():
    """Semicolon-separated; lower score = positive; yes/no labels; 2 missing and 1
    non-numeric score; 3 rows with no age; role column for --where."""
    rnd = random.Random(5)
    rows = []
    for i in range(400):
        pos = rnd.random() < 0.3
        s = rnd.uniform(-1.0, 0.3) if pos else rnd.uniform(-0.2, 1.0)
        age = "" if i < 3 else str(rnd.randint(20, 90))
        role = "calibration" if i % 2 else "test"
        rows.append([f"M{i}", f"Q{i}", "yes" if pos else "no", f"{s:.4f}", age, role])
    rows[10][3] = ""
    rows[11][3] = "n/a"
    rows[12][3] = "abc"
    write("dom_messy.csv", ["id", "patient", "label", "distance", "age", "role"], rows, delimiter=";")


def sim_sets():
    """20 calibration sets of 80 uniform positive scores (true sensitivity at t is 1 - t)."""
    rnd = random.Random(1)
    rows = []
    for s in range(20):
        for i in range(80):
            rows.append([f"S{s}_{i}", s, 1, f"{rnd.random():.6f}"])
    write("dom_sim_sets.csv", ["patient", "set", "y", "score"], rows)


def verdicts():
    """One device level per verdict, threshold 0.5, one record per patient, 50 negatives each:
    met 290/300, notmet 70/100, toofew 27/28, needed 93/100, atlimit 88/100 detected."""
    rows, i = [], 0
    for dev, hit, n in (("met", 290, 300), ("notmet", 70, 100), ("toofew", 27, 28),
                        ("needed", 93, 100), ("atlimit", 88, 100)):
        for k in range(n):
            rows.append([f"V{i}", dev, 1, "0.9" if k < hit else "0.1"]); i += 1
        for k in range(50):
            rows.append([f"V{i}", dev, 0, "0.2"]); i += 1
    write("dom_verdicts.csv", ["patient", "device", "y", "score"], rows)


def check_sites():
    """Prototype domain-check table. A: familiar, 4 % errors. B: passes the check, 30 % errors
    (silent failure). C: far away, refused, 40 % errors (caught). D: half refused at random,
    5 % errors either way (refuses for nothing). E: mostly refused, the few passed all wrong
    (passes the wrong cases). Extra columns: qc = pass/fail at distance 1.0 (a pass/fail
    check), confidence = 3 - distance (a check where high values pass)."""
    rnd = random.Random(3)
    rows = []

    def add(site, n, dist, err, role="test"):
        for _ in range(n):
            e = rnd.random() < err
            rows.append([site, role, f"P{len(rows)}", f"{dist():.3f}", int(not e), "plane", "plane" if not e else "other"])
    add("A", 400, lambda: rnd.uniform(0, 1), 0.04, role="calibration")
    add("A", 400, lambda: rnd.uniform(0, 1), 0.04)
    add("B", 300, lambda: rnd.uniform(0, 0.9), 0.30)
    add("C", 300, lambda: rnd.uniform(1.5, 3), 0.40)
    add("D", 300, lambda: rnd.choice([rnd.uniform(0, 0.9), rnd.uniform(1.5, 3)]), 0.05)
    for i in range(200):
        far = i >= 20
        rows.append(["E", "test", f"P{len(rows)}", f"{rnd.uniform(1.5, 3) if far else rnd.uniform(0, 0.9):.3f}",
                     int(far), "plane", "plane" if far else "other"])
    for r in rows:
        d = float(r[3])
        r += ["pass" if d <= 1.0 else "fail", f"{3 - d:.3f}"]
    write("dom_check_sites.csv", ["site", "role", "patient", "distance", "correct", "label", "pred", "qc",
                                  "confidence"], rows)


def check_verdicts():
    """One site per claim verdict for error <= 0.05 among passed cases (pass/fail check qc):
    met 2/200 wrong, notmet 30/100, toofew 0/20, notshown 5/100, nonepass all refused."""
    rows, i = [], 0
    for site, wrong, n, qc in (("met", 2, 200, "pass"), ("notmet", 30, 100, "pass"), ("toofew", 0, 20, "pass"),
                               ("notshown", 5, 100, "pass"), ("nonepass", 3, 30, "fail")):
        for k in range(n):
            rows.append([f"V{i}", site, int(k >= wrong), qc]); i += 1
    write("dom_check_verdicts.csv", ["patient", "site", "correct", "qc"], rows)


def check_clustered():
    """60 patients x 5 records, all passed; 12 patients wrong on every record, so the
    patient-cluster bootstrap upper bound on the error is above the exact one. The check
    value is unrelated to the errors (weak relation)."""
    rnd = random.Random(9)
    rows, rid = [], 0
    for p in range(60):
        for _ in range(5):
            rows.append([f"R{rid}", f"P{p:03d}", int(p >= 12), f"{rnd.uniform(0, 1):.4f}"]); rid += 1
    write("dom_check_clustered.csv", ["id", "patient", "correct", "distance"], rows)


def check_messy():
    """Semicolon-separated: 4 rows with unknown correctness, 5 with no check value."""
    rnd = random.Random(13)
    rows = []
    for i in range(120):
        corr = "" if i < 4 else str(int(rnd.random() > 0.1))
        dist = "" if 4 <= i < 9 else f"{rnd.uniform(0, 2):.3f}"
        rows.append([f"M{i}", corr, dist])
    write("dom_check_messy.csv", ["patient", "correct", "distance"], rows, delimiter=";")


def profile_tables():
    """dom_profile_coincide: the prototype's profiler test table. Device A only at site 1 and
    site 1 only device A (coincide); B and C at sites 2 and 3 (no contrast); two records per
    patient; one record in ten positive (AF); age 30..89.
    dom_profile_quirks: the same with device missing on row 0 and a rare site '9' on row 1.
    dom_profile_nested: operators O1, O2 only on machine E6 (a clean contrast), O3 only on
    Aloka; 'Other' operators on machines S10 and Other (no contrast in a catch-all level).
    dom_profile_many: a 'reader' column with 30 levels (sizes 30 down to 1).
    dom_profile_contains: semicolon-separated, header with spaces, PTB-XL-style label
    "{'AFIB': 100.0}" for --positive-contains, values 'nan' read as missing."""
    spec = [(100, "A", "1"), (80, "B", "2"), (70, "C", "2"), (60, "B", "3"), (60, "C", "3")]
    rows = []
    for count, dev, site in spec:
        for _ in range(count):
            i = len(rows)
            rows.append([dev, site, str(i // 2), "AF" if i % 10 == 0 else "SR", str(30 + (i % 60))])
    hdr = ["device", "site", "pid", "label", "age"]
    write("dom_profile_coincide.csv", hdr, rows)
    q = [list(r) for r in rows]
    q[0][0] = ""
    q[1][1] = "9"
    write("dom_profile_quirks.csv", hdr, q)
    rows = []
    for op, machine in (("O1", "E6"), ("O2", "E6"), ("O3", "Aloka"), ("Other", "S10"), ("Other", "Other")):
        rows += [[op, machine] for _ in range(50)]
    write("dom_profile_nested.csv", ["op", "machine"], rows)
    rows = []
    for k in range(30):
        rows += [[f"R{k:02d}", f"S{k % 3}"] for _ in range(30 - k)]
    write("dom_profile_many.csv", ["reader", "site"], rows)
    rnd = random.Random(21)
    rows = []
    for i in range(240):
        af = rnd.random() < 0.15
        codes = "{'AFIB': 100.0, 'SR': 0.0}" if af else "{'NORM': 100.0, 'SR': 0.0}"
        rows.append([f"E{i}", str(i // 3), codes, rnd.choice(["Op. 1 ", "Op. 2", "nan"]),
                     rnd.choice(["E6 ", "Aloka", "S10"])])
    write("dom_profile_contains.csv", ["Name", "Patient_num", "scp_codes", "Operator ", "Machine"],
          rows, delimiter=";")


def profile_status():
    """Claim-status boundaries: one record per patient, all positive; groups with 28, 29,
    95, 202 and 203 positive patients (claim >= 0.90 expecting 0.95: floor 29, planned 203;
    95 is where the prototype's "minimum only" fails at the expected performance)."""
    rows = []
    for size in (28, 29, 95, 202, 203):
        rows += [[f"G{size}_{i}", f"g{size}", 1] for i in range(size)]
    write("dom_profile_status.csv", ["pid", "grp", "y"], rows)


def dup_tables():
    """ids: the prototype's test (train 1, 2, 3, 3; test 3.0, 4, 5, 5 -> 3 unique, 1 shared),
    plus a second test table with no shared id and an empty id.
    files: dup_files/train has a.bin 'abc', a_copy.bin 'abc', b.bin 'xyz', sub/c.bin 'same-c'
    and a hidden .hidden 'abc' (skipped); dup_files/external has 'copy one.bin' and copy2.bin
    'abc', new.bin 'new', deep/c again.bin 'same-c' (3 of 4 in the reference, 2 within);
    dup_files/siteB has x.bin and y.bin, both new."""
    write("dom_dup_train.csv", ["patient", "x"], [[i, 0] for i in ["1", "2", "3", "3"]])
    write("dom_dup_test.csv", ["patient", "x"], [[i, 0] for i in ["3.0", "4", "5", "5"]])
    write("dom_dup_clean.csv", ["patient", "x"], [[i, 0] for i in ["7", "8", "", "9"]])
    tree = {
        "train/a.bin": b"abc", "train/a_copy.bin": b"abc", "train/b.bin": b"xyz",
        "train/sub/c.bin": b"same-c", "train/.hidden": b"abc",
        "external/copy one.bin": b"abc", "external/copy2.bin": b"abc", "external/new.bin": b"new",
        "external/deep/c again.bin": b"same-c",
        "siteB/x.bin": b"fresh1", "siteB/y.bin": b"fresh2",
    }
    for rel, content in tree.items():
        f = os.path.join(HERE, "dup_files", rel)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as fh:
            fh.write(content)


if __name__ == "__main__":
    dup_tables()
    profile_status()
    profile_tables()
    shift_devices(); ranks(); few_and_paired(); clustered(); messy(); sim_sets(); verdicts()
    check_sites(); check_verdicts(); check_clustered(); check_messy()
    print("fixtures written")
