"""JR Anchored near-duplicate check: is a test case (almost) a case the model was trained on?

A test set that shares cases with the training data measures memory, not performance. Duplicates hide in
public data: in the JR Anchored polyp study, part of one "external" set came from the same videos as the
training set, with nothing in the file names to show it. Run this check before any test (stage 3).

Five checks, from cheapest to most thorough:

  ids      Same patient (or exam) identifier in both metadata tables.            standard library
  files    Byte-identical files (SHA-256).                                       standard library
  images   Same picture after resizing, recompression or a crop of up to ~2 %.  numpy + Pillow
  signals  Same recording, e.g. an ECG copied into both sets (.npy or .csv).     numpy
  vectors  Same case by your own fingerprint, e.g. model embeddings (.csv).      numpy

Examples:
    python -m jr_domain.dupcheck ids --reference train.csv --test test.csv --column patient_id
    python -m jr_domain.dupcheck files --reference data/train --test external=data/ext
    python -m jr_domain.dupcheck images --reference data/train --test siteB=data/siteB --test siteC=data/siteC \
        --out dupcheck.md --pairs pairs.csv

Image method: each image becomes a 32x32 grey thumbnail of its central part (default 80 %), with mean 0 and
length 1. Two images whose thumbnails correlate at or above the threshold (default 0.95) count as the same
picture. Measured on colonoscopy images: copies resized to a quarter and recompressed are all
found; copies cropped by 2 % per side 98 %, by 3 % 92 %, by 5 % only 32 %. Signals: each channel is standardised and averaged down to 64 points; same rule. Vectors: cosine
similarity of the given numbers.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp"}
SIGNAL_EXT = {".npy", ".csv", ".txt"}


# ---------------------------------------------------------------- inputs
def list_files(path: str, exts: set[str] | None = None) -> list[Path]:
    """A directory (searched recursively), a single file, or a text file listing one path per line (.lst)."""
    p = Path(path)
    if p.is_file() and p.suffix == ".lst":
        files = [Path(line.strip()) for line in p.read_text().splitlines() if line.strip()]
    elif p.is_file():
        files = [p]
    elif p.is_dir():
        files = sorted(f for f in p.rglob("*") if f.is_file() and not f.name.startswith("."))
    else:
        raise SystemExit(f"not found: {path}")
    if exts:
        files = [f for f in files if f.suffix.lower() in exts]
    if not files:
        raise SystemExit(f"no usable files in {path}")
    return files


def parse_sets(specs: list[str]) -> list[tuple[str, str]]:
    out = []
    for s in specs:
        name, _, path = s.partition("=") if "=" in s else (Path(s).name, "", s)
        out.append((name, path))
    return out


def need_numpy():
    try:
        import numpy as np
        return np
    except ImportError:
        raise SystemExit("this check needs numpy: pip install numpy")


# ---------------------------------------------------------------- fingerprints
def image_fingerprints(files: list[Path], size: int = 32, central: float = 0.8):
    np = need_numpy()
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("the image check needs Pillow: pip install pillow")
    m = (1 - central) / 2
    out = np.zeros((len(files), size * size), np.float32)
    for i, f in enumerate(files):
        with Image.open(f) as im:
            im = im.convert("L")
            w, h = im.size
            im = im.crop((int(w * m), int(h * m), w - int(w * m), h - int(h * m))).resize((size, size), Image.BILINEAR)
            v = np.asarray(im, np.float32).ravel()
        out[i] = unit(v - v.mean())
    return out


def load_signal(f: Path):
    np = need_numpy()
    if f.suffix.lower() == ".npy":
        x = np.load(f, allow_pickle=False)
    else:
        x = np.loadtxt(f, delimiter="," if f.suffix.lower() == ".csv" else None, ndmin=2)
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[None, :]
    if x.ndim != 2:
        raise SystemExit(f"{f}: a signal must be 1-D or 2-D (channels x time)")
    if x.shape[0] > x.shape[1]:   # time along the first axis: turn it
        x = x.T
    return x


def signal_fingerprints(files: list[Path], points: int = 64):
    np = need_numpy()
    rows = []
    for f in files:
        x = load_signal(f)
        x = (x - x.mean(1, keepdims=True)) / (x.std(1, keepdims=True) + 1e-9)
        edges = np.linspace(0, x.shape[1], points + 1).astype(int)
        v = np.stack([x[:, a:b].mean(1) if b > a else x[:, min(a, x.shape[1] - 1)] for a, b in zip(edges[:-1], edges[1:])], 1)
        rows.append(v.ravel())
    width = max(len(r) for r in rows)
    out = np.zeros((len(rows), width), np.float32)
    for i, r in enumerate(rows):
        out[i, :len(r)] = r
        out[i] = unit(out[i] - out[i].mean())
    return out


def vector_table(path: str, id_column: str | None):
    np = need_numpy()
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    head, body = rows[0], [r for r in rows[1:] if r]
    idc = head.index(id_column) if id_column else 0
    ids = [r[idc] for r in body]
    vals = np.array([[float(v) for j, v in enumerate(r) if j != idc] for r in body], np.float32)
    vals -= vals.mean(1, keepdims=True)
    vals /= np.linalg.norm(vals, axis=1, keepdims=True) + 1e-9
    return ids, vals


def unit(v):
    np = need_numpy()
    return v / (np.linalg.norm(v) + 1e-9)


# ---------------------------------------------------------------- matching
@dataclass
class SetResult:
    name: str
    n: int
    matched: int = 0                       # cases with a near-duplicate in the reference
    pairs: list[tuple[str, str, float]] = field(default_factory=list)   # (test case, reference case, similarity)
    within: int = 0                        # cases with a near-duplicate inside the same set
    within_pairs: list[tuple[str, str, float]] = field(default_factory=list)
    quantiles: tuple[float, float, float, float] | None = None   # median, 90th, 99th percentile, max of best similarity
    closest: list[tuple[str, str, float]] = field(default_factory=list)  # closest pairs, threshold or not


def best_matches(A, B, chunk: int = 2048):
    """For each row of A: index and value of the most similar row of B (rows have unit length)."""
    np = need_numpy()
    idx = np.zeros(len(A), int)
    val = np.full(len(A), -1.0, np.float32)
    for s in range(0, len(A), chunk):
        sims = A[s:s + chunk] @ B.T
        idx[s:s + chunk] = sims.argmax(1)
        val[s:s + chunk] = sims.max(1)
    return idx, val


def within_matches(A, threshold: float, chunk: int = 2048):
    """Pairs i < j inside one set with similarity >= threshold."""
    np = need_numpy()
    pairs = []
    for s in range(0, len(A), chunk):
        sims = A[s:s + chunk] @ A.T
        for r, c in zip(*np.nonzero(sims >= threshold)):
            i = s + r
            if i < c:
                pairs.append((i, int(c), float(sims[r, c])))
    return pairs


def compare(ref_names, ref_fp, sets, threshold: float, check_within: bool, review: int = 10) -> list[SetResult]:
    np = need_numpy()
    out = []
    for name, names, fp in sets:
        res = SetResult(name, len(names))
        idx, val = best_matches(fp, ref_fp)
        hit = val >= threshold
        res.matched = int(hit.sum())
        order = sorted((i for i in range(len(names)) if hit[i]), key=lambda i: -val[i])
        res.pairs = [(names[i], ref_names[idx[i]], float(val[i])) for i in order]
        q = np.quantile(val, [0.5, 0.9, 0.99, 1.0])
        res.quantiles = tuple(float(x) for x in q)
        res.closest = [(names[i], ref_names[idx[i]], float(val[i])) for i in np.argsort(-val)[:review]]
        if check_within:
            wp = within_matches(fp, threshold)
            res.within = len({i for p in wp for i in p[:2]})
            res.within_pairs = [(names[i], names[j], s) for i, j, s in sorted(wp, key=lambda p: -p[2])]
        out.append(res)
    return out


def hash_files(files: list[Path]) -> list[str]:
    out = []
    for f in files:
        h = hashlib.sha256()
        with open(f, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        out.append(h.hexdigest())
    return out


def compare_hashes(ref_files, sets) -> list[SetResult]:
    ref = {}
    for f, h in zip(ref_files, hash_files(ref_files)):
        ref.setdefault(h, str(f))
    out = []
    for name, files in sets:
        hs = hash_files(files)
        res = SetResult(name, len(files))
        res.pairs = [(str(f), ref[h], 1.0) for f, h in zip(files, hs) if h in ref]
        res.matched = len(res.pairs)
        seen = {}
        for f, h in zip(files, hs):
            if h in seen:
                res.within_pairs.append((seen[h], str(f), 1.0))
            else:
                seen[h] = str(f)
        res.within = len({x for p in res.within_pairs for x in p[:2]})
        out.append(res)
    return out


def read_ids(path: str, column: str) -> list[str]:
    try:
        from . import profiler
    except ImportError:  # pragma: no cover
        import profiler  # type: ignore
    cols, rows = profiler.read_table(path)
    if column not in cols:
        raise SystemExit(f"{path}: no column '{column}'; available: {', '.join(cols)}")
    return [profiler.normalise_number(r[column]) for r in rows if r[column]]


def compare_ids(ref_path, sets, column) -> list[SetResult]:
    ref = set(read_ids(ref_path, column))
    out = []
    for name, path in sets:
        ids = read_ids(path, column)
        uniq = sorted(set(ids))
        res = SetResult(name, len(uniq))
        shared = [i for i in uniq if i in ref]
        res.matched = len(shared)
        res.pairs = [(i, i, 1.0) for i in shared]
        out.append(res)
    return out


# ---------------------------------------------------------------- report
def report(kind: str, ref_label: str, n_ref: int, results: list[SetResult], threshold: float | None,
           unit_word: str = "cases", show: int = 10) -> str:
    L = ["# Near-duplicate check", ""]
    method = {
        "ids": "shared identifiers in the metadata tables",
        "files": "byte-identical files (SHA-256)",
        "images": f"grey 32x32 thumbnails of the central image part, correlation >= {threshold}",
        "signals": f"standardised signals averaged to 64 points per channel, correlation >= {threshold}",
        "vectors": f"cosine similarity of the given vectors >= {threshold}",
    }[kind]
    L.append(f"Generated by the JR Anchored near-duplicate check. Method: {method}. "
             f"Reference (training) set: {ref_label}, {n_ref:,} {unit_word}.")
    L.append("")
    L.append("## Result")
    L.append("")
    L.append(f"| Test set | {unit_word.capitalize()} | Also in the reference | Share | Duplicates within the set |")
    L.append("| --- | --- | --- | --- | --- |")
    for r in results:
        share = r.matched / r.n if r.n else 0
        within = f"{r.within:,}" if kind != "ids" else "—"
        L.append(f"| {r.name} | {r.n:,} | {r.matched:,} | {share:.1%} | {within} |")
    L.append("")
    bad = [r for r in results if r.matched]
    if bad:
        L.append("**Not independent.** " + "; ".join(f"{r.name}: {r.matched:,} of {r.n:,}" for r in bad) +
                 f" {unit_word} also occur in the reference. Remove them, and every other {unit_word[:-1] if unit_word.endswith('s') else unit_word} "
                 f"of the same patient, before using the set as a test; then run the check again.")
    elif kind == "ids":
        L.append("No identifier occurs in both tables. This holds only if both tables use the same identifiers for "
                 "the same patients: two sources that pseudonymise separately can give one patient two identifiers.")
    else:
        L.append(f"No test {unit_word} matched the reference with this method. This does not prove independence: "
                 f"the same patient can appear in a different picture or recording. Also compare patient "
                 f"identifiers, sources, sites and dates.")
    dup_within = [r for r in results if r.within]
    if dup_within:
        L.append("")
        L.append("**Duplicates within a test set** count the same case more than once and make the confidence "
                 "bounds too narrow: " + "; ".join(f"{r.name}: {r.within:,} {unit_word}" for r in dup_within) +
                 ". Keep one per group, or count per patient.")
    if any(r.quantiles for r in results):
        L.extend(["", "## How similar are the test cases to the reference?", "",
                  "Similarity of each test case to its closest reference case. Sets from unrelated sources also reach "
                  "high values when all cases look alike (the same organ, the same view); compare the sets with each other.", "",
                  "| Test set | Median | 90th percentile | 99th percentile | Highest |", "| --- | --- | --- | --- | --- |"])
        for r in results:
            if r.quantiles:
                L.append(f"| {r.name} | " + " | ".join(f"{x:.3f}" for x in r.quantiles) + " |")
    for r in results:
        if not r.pairs and not r.within_pairs and not r.closest:
            continue
        L.extend(["", f"## {r.name}"])
        if r.pairs:
            L.extend(["", f"Closest matches with the reference (first {min(show, len(r.pairs))} of {len(r.pairs):,}):", "",
                      "| Test | Reference | Similarity |", "| --- | --- | --- |"])
            L.extend(f"| {short(a)} | {short(b)} | {s:.3f} |" for a, b, s in r.pairs[:show])
        if r.closest and not r.pairs:
            L.extend(["", f"Closest pairs to look at, below the threshold ({len(r.closest)}):", "",
                      "| Test | Reference | Similarity |", "| --- | --- | --- |"])
            L.extend(f"| {short(a)} | {short(b)} | {s:.3f} |" for a, b, s in r.closest)
        if r.within_pairs:
            L.extend(["", f"Duplicates within the set (first {min(show, len(r.within_pairs))} of {len(r.within_pairs):,} pairs):", "",
                      "| Case | Case | Similarity |", "| --- | --- | --- |"])
            L.extend(f"| {short(a)} | {short(b)} | {s:.3f} |" for a, b, s in r.within_pairs[:show])
    if kind == "ids":
        L.append("")
        return "\n".join(L)
    if kind == "files":
        L.extend(["", "Byte-identical copies only: a resized, recompressed or converted copy has different bytes. "
                  "Use the images, signals or vectors check for those.", ""])
        return "\n".join(L)
    L.extend(["", "## What this check cannot show", "",
              "- **It finds copies, not shared sources.** Two frames of the same video, or two recordings of the same "
              "patient on different days, can be as different as cases from another hospital. In the JR Anchored polyp "
              "study, a set that shares colonoscopy videos with the training data had no more high-similarity images than "
              "a set from another country; the overlap showed only in the on-screen date and time. Independence is "
              "shown with patient, video, site and date information, not with this check alone.",
              "- **Look at the closest pairs side by side.** The threshold can be fooled by near-blank or very uniform "
              "cases, and real duplicates can fall just below it.",
              "- **For other features,** compute your own per-case vectors (for example a pretrained network's "
              "embeddings) and use the `vectors` check.", ""])
    return "\n".join(L)


def short(p: str, keep: int = 2) -> str:
    parts = Path(p).parts
    return str(Path(*parts[-keep:])) if len(parts) > keep else p


def write_pairs(path: str, results: list[SetResult]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["test_set", "kind", "case", "match", "similarity"])
        for r in results:
            for a, b, s in r.pairs:
                w.writerow([r.name, "reference", a, b, f"{s:.4f}"])
            for a, b, s in r.within_pairs:
                w.writerow([r.name, "within", a, b, f"{s:.4f}"])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.dupcheck", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("kind", choices=["ids", "files", "images", "signals", "vectors"])
    ap.add_argument("--reference", required=True, help="training data: directory, file list (.lst), or table (ids, vectors)")
    ap.add_argument("--test", action="append", required=True, metavar="[NAME=]PATH", help="a test set; repeat for several")
    ap.add_argument("--column", help="ids: identifier column; vectors: id column (default: first)")
    ap.add_argument("--threshold", type=float, default=0.95)
    ap.add_argument("--central", type=float, default=0.8, help="images: central share of the image used (removes borders)")
    ap.add_argument("--review", type=int, default=10, help="number of closest pairs listed for a visual check")
    ap.add_argument("--no-within", action="store_true", help="skip the check for duplicates inside each test set")
    ap.add_argument("--out", help="write the report here (Markdown); default: print it")
    ap.add_argument("--pairs", help="write all matched pairs to this CSV")
    a = ap.parse_args(argv)
    sets = parse_sets(a.test)

    if a.kind == "ids":
        if not a.column:
            ap.error("ids needs --column")
        results = compare_ids(a.reference, sets, a.column)
        n_ref = len(set(read_ids(a.reference, a.column)))
        text = report("ids", Path(a.reference).name, n_ref, results, None, "identifiers")
    elif a.kind == "files":
        ref = list_files(a.reference)
        results = compare_hashes(ref, [(n, list_files(p)) for n, p in sets])
        text = report("files", Path(a.reference).name, len(ref), results, None, "files")
    else:
        if a.kind == "vectors":
            ref_names, ref_fp = vector_table(a.reference, a.column)
            loaded = [(n, *vector_table(p, a.column)) for n, p in sets]
        else:
            exts = IMAGE_EXT if a.kind == "images" else SIGNAL_EXT
            make = (lambda fs: image_fingerprints(fs, central=a.central)) if a.kind == "images" else signal_fingerprints
            ref_files = list_files(a.reference, exts)
            ref_names, ref_fp = [str(f) for f in ref_files], make(ref_files)
            loaded = []
            for n, p in sets:
                fs = list_files(p, exts)
                loaded.append((n, [str(f) for f in fs], make(fs)))
        results = compare(ref_names, ref_fp, loaded, a.threshold, not a.no_within, a.review)
        text = report(a.kind, Path(a.reference).name, len(ref_names), results, a.threshold)
    if a.pairs:
        write_pairs(a.pairs, results)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"wrote {a.out}: " + "; ".join(f"{r.name} {r.matched}/{r.n}" for r in results), file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
