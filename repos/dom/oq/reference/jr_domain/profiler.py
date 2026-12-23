"""JR Anchored metadata profiler: what does a data set cover, and what can it prove?

Reads a table with one row per case (an image, an ECG, a recording) and reports, per domain dimension:
how many cases and patients each level has, how many positives, which values are missing, and which
dimensions are confounded with each other (for example one device used almost only at one site, so their
effects cannot be separated). With a claim given, it marks the subgroups with too few positive patients to
prove it. Only the metadata is read, never the images or signals, so it can run where the data lives.

Only the Python standard library is used.

Example (PTB-XL, AF as the positive class):
    python -m jr_domain.profiler ptbxl_database.csv --patient patient_id \
        --label scp_codes --positive-contains "'AFIB'" \
        --dim device=device --dim site=setting --dim nurse=operator --dim age=population:50,70 \
        --dim sex=population --dim validated_by_human=reference \
        --claim-at-least 0.90 --expected 0.95 --out profile.md

--dim COLUMN[=DIMENSION][:EDGES]
    DIMENSION is one of the seven: device, protocol, operator, population, setting, reference, user.
    EDGES turns a numeric column into bands, e.g. age=population:50,70 gives <50, 50 to <70, >=70.
"""
from __future__ import annotations

import argparse
import csv
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field

try:  # works both as part of the package and as a plain script
    from . import samplesize
except ImportError:  # pragma: no cover
    import samplesize  # type: ignore

DIMENSIONS = ["device", "protocol", "operator", "population", "setting", "reference", "user"]
DIMENSION_TEXT = {
    "device": "1. Device and settings", "protocol": "2. Protocol", "operator": "3. Operator (acquisition)",
    "population": "4. Population and case mix", "setting": "5. Setting", "reference": "6. Reference standard",
    "user": "7. User of the output",
}
MISSING = {"", "nan", "na", "n/a", "none", "null", "?", "-"}
MAX_LEVELS = 25          # more levels than this are shown as the largest ones plus "other"
CONFOUND_SHARE = 0.90    # a level with >= this share in one level of another dimension is flagged
CONFOUND_MIN_CASES = 30  # ignore tiny levels when looking for confounding
CATCH_ALL = {"other", "others", "unknown", "misc", "various", "(missing)"}
CATEGORIES = [
    ("coincide", "Dimensions that coincide", "Their effects cannot be separated with this data."),
    ("nested", "Levels tied to one level of another dimension", "A result for such a level is also a result for the level it is tied to."),
    ("contrast", "Clean contrasts", "Levels that differ in one dimension while another is held fixed: the best comparisons this data allows."),
    ("few", "Too few positives for a subgroup claim", ""),
    ("data", "Data quality and counting", ""),
    ("unrecorded", "Not recorded", ""),
]


# ---------------------------------------------------------------- reading
def read_table(path: str) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        sample = fh.read(65536)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(fh, dialect=dialect)
        cols = [c.strip() for c in reader.fieldnames or []]
        rows = [{c.strip(): clean(v) for c, v in r.items() if c is not None} for r in reader]
    return cols, rows


def clean(v) -> str:
    if v is None:
        return ""
    v = re.sub(r"\s+", " ", str(v)).strip()
    return "" if v.lower() in MISSING else v


@dataclass
class Dim:
    column: str
    dimension: str | None = None
    edges: list[float] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.column

    def value(self, row: dict[str, str]) -> str:
        v = row.get(self.column, "")
        if v == "" or not self.edges:
            return normalise_number(v)
        try:
            x = float(v)
        except ValueError:
            return v
        for i, e in enumerate(self.edges):
            if x < e:
                return f"<{fmt(e)}" if i == 0 else f"{fmt(self.edges[i - 1])} to <{fmt(e)}"
        return f">={fmt(self.edges[-1])}"


def normalise_number(v: str) -> str:
    """'0.0' -> '0', so that numeric codes read as codes."""
    if re.fullmatch(r"-?\d+\.0+", v):
        return v.split(".")[0]
    return v


def fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def parse_dim(spec: str) -> Dim:
    m = re.fullmatch(r"([^=:]+)(?:=([^:]+))?(?::(.+))?", spec)
    if not m:
        raise SystemExit(f"cannot read --dim {spec!r}; use COLUMN[=DIMENSION][:EDGES]")
    col, dim, edges = m.group(1).strip(), m.group(2), m.group(3)
    if dim is not None:
        dim = dim.strip().lower()
        if dim not in DIMENSIONS:
            raise SystemExit(f"--dim {spec!r}: dimension must be one of {', '.join(DIMENSIONS)}")
    e = sorted(float(x) for x in edges.split(",")) if edges else []
    return Dim(col, dim, e)


def band_order(levels):
    """Sort levels: numeric bands and numbers in numeric order, then text, 'missing' last."""
    def key(s):
        if s == "(missing)":
            return (3, 0, s)
        m = re.match(r"(<|>=)?(-?\d+(?:\.\d+)?)", s)
        if m:
            rank = {"<": -0.5, None: 0, ">=": 0.5}[m.group(1)]
            return (1, float(m.group(2)) + rank, s)
        return (2, 0, s.lower())
    return sorted(levels, key=key)


# ---------------------------------------------------------------- profiling
@dataclass
class Profile:
    n_records: int
    n_patients: int | None
    per_patient: tuple[int, float, int] | None      # min, median, max records per patient
    n_pos_records: int | None
    n_pos_patients: int | None
    dims: list[Dim]
    levels: dict[str, list[dict]]                    # dim -> rows of the level table
    missing: dict[str, float]                        # dim -> share missing
    confounds: list[dict]
    cramers_v: list[tuple[str, str, float]]
    need: samplesize.Plan | None
    findings: list[str]
    absent_columns: list[str]


def profile(rows: list[dict[str, str]], dims: list[Dim], patient: str | None = None,
            label: str | None = None, positive: set[str] | None = None, positive_contains: str | None = None,
            need: samplesize.Plan | None = None, columns: list[str] | None = None) -> Profile:
    cols = set(columns or (rows[0].keys() if rows else []))
    absent = [d.column for d in dims if d.column not in cols]
    if patient and patient not in cols:
        absent.append(patient)
    if label and label not in cols:
        absent.append(label)
    if absent:
        raise SystemExit("column(s) not found: " + ", ".join(absent) + "\navailable: " + ", ".join(sorted(cols)))

    def is_pos(r):
        if not label:
            return None
        v = r.get(label, "")
        if positive_contains is not None:
            return positive_contains in v
        return v in (positive or set())

    pid = [normalise_number(r.get(patient, "")) or f"row{i}" for i, r in enumerate(rows)] if patient else None
    pos = [is_pos(r) for r in rows]
    n = len(rows)
    findings: list[tuple[str, str]] = []
    add = lambda cat, text: findings.append((cat, text))

    n_pat = per_pat = None
    pos_pat_total = None
    if pid:
        cnt = Counter(pid)
        n_pat = len(cnt)
        v = list(cnt.values())
        per_pat = (min(v), statistics.median(v), max(v))
        if per_pat[2] > 1:
            add("data", f"Patients have up to {per_pat[2]} records each (median {fmt(per_pat[1])}). "
                            f"Count patients, not records, and keep each patient in one split only.")
    n_pos = sum(bool(p) for p in pos) if label else None
    if label and pid:
        pos_pat_total = len({p for p, q in zip(pid, pos) if q})
    elif label:
        pos_pat_total = n_pos
    if label and n_pos == 0:
        add("data", f"No positive cases found in column '{label}'. Check --positive or --positive-contains.")

    values = {d.name: [d.value(r) or "(missing)" for r in rows] for d in dims}
    levels, missing = {}, {}
    for d in dims:
        vals = values[d.name]
        missing[d.name] = sum(v == "(missing)" for v in vals) / max(n, 1)
        if missing[d.name] >= 0.05:
            add("data", f"'{d.name}' is missing for {missing[d.name]:.0%} of records.")
        by = defaultdict(list)
        for i, v in enumerate(vals):
            by[v].append(i)
        order = band_order(by)
        if len(order) > MAX_LEVELS:
            keep = sorted(by, key=lambda k: -len(by[k]))[:MAX_LEVELS - 1]
            rest = [k for k in by if k not in keep]
            merged = [i for k in rest for i in by[k]]
            by = {k: by[k] for k in keep}
            by[f"(other, {len(rest)} levels)"] = merged
            order = band_order(keep) + [f"(other, {len(rest)} levels)"]
            add("data", f"'{d.name}' has {len(keep) + len(rest)} levels; only the {MAX_LEVELS - 1} largest are shown.")
        table = []
        for lv in order:
            idx = by[lv]
            row = {"level": lv, "records": len(idx)}
            if pid:
                row["patients"] = len({pid[i] for i in idx})
            if label:
                row["pos_records"] = sum(bool(pos[i]) for i in idx)
                row["pos_patients"] = len({pid[i] for i in idx if pos[i]}) if pid else row["pos_records"]
                if need and lv != "(missing)":
                    pp = row["pos_patients"]
                    row["status"] = "enough" if pp >= need.n_planned else ("minimum only" if pp >= need.n_minimum else "too few")
            table.append(row)
        levels[d.name] = table
        real = [r for r in table if not r["level"].startswith("(")]
        rare = [r for r in real if r["records"] <= 5] if len(real) <= 10 else []
        if rare and len(rare) < len(real):
            add("data", f"'{d.name}' has rare values: " + ", ".join(f"'{r['level']}' ({r['records']} record{'s' if r['records'] != 1 else ''})" for r in rare)
                            + ". Check for coding errors before the analysis.")
        if need and label:
            few = [r for r in table if r.get("status") == "too few"]
            if few:
                shown = ", ".join(f"{r['level']} ({r['pos_patients']})" for r in few[:6])
                more = f" and {len(few) - 6} more" if len(few) > 6 else ""
                add("few", f"'{d.name}': too few positive patients for a separate claim in {shown}{more}; "
                                f"each needs at least {need.n_minimum}, planned {need.n_planned}.")

    confounds, cv = [], []
    for a in range(len(dims)):
        for b in range(len(dims)):
            if a == b:
                continue
            A, B = dims[a].name, dims[b].name
            va, vb = values[A], values[B]
            tab = defaultdict(Counter)
            for x, y in zip(va, vb):
                if x != "(missing)" and y != "(missing)":
                    tab[x][y] += 1
            nb_levels = len({y for c in tab.values() for y in c})
            if nb_levels < 2:
                continue
            for x, c in tab.items():
                tot = sum(c.values())
                if tot < CONFOUND_MIN_CASES or len(tab) < 2:
                    continue
                y, k = c.most_common(1)[0]
                if k / tot >= CONFOUND_SHARE:
                    # how much of B-level y is A-level x? (two-way coincidence is worse)
                    tot_y = sum(cc[y] for cc in tab.values())
                    confounds.append({"a": A, "a_level": x, "b": B, "b_level": y, "share": k / tot,
                                      "reverse": k / tot_y if tot_y else 0.0, "records": tot})
            if a < b:
                cv.append((A, B, cramers_v(tab)))
    cv.sort(key=lambda t: -t[2])
    share_all = {d.name: Counter(values[d.name]) for d in dims}
    coincide, nested = [], defaultdict(list)
    done = set()
    for c in sorted(confounds, key=lambda c: (-min(c["share"], c["reverse"]), -c["records"])):
        overall = share_all[c["b"]][c["b_level"]] / max(n, 1)
        if overall >= 0.60:      # nesting into a level that holds most records anyway says little
            continue
        if c["reverse"] >= CONFOUND_SHARE:
            key = frozenset([(c["a"], c["a_level"]), (c["b"], c["b_level"])])
            if key not in done:
                done.add(key)
                coincide.append(f"{c['a']} '{c['a_level']}' and {c['b']} '{c['b_level']}' almost coincide "
                                f"({c['share']:.0%} and {c['reverse']:.0%} overlap, {c['records']:,} records).")
        else:
            nested[(c["a"], c["b"])].append(c)
    nested_text, contrasts = [], []
    for (A, B), cs in sorted(nested.items(), key=lambda kv: -sum(c["records"] for c in kv[1])):
        cs.sort(key=lambda c: -c["records"])
        shown = ", ".join(f"{c['a_level']} \u2192 {c['b_level']} ({c['share']:.0%})" for c in cs[:5])
        more = f" and {len(cs) - 5} more" if len(cs) > 5 else ""
        lv = "level" if len(cs) == 1 else "levels"
        verb = "occurs" if len(cs) == 1 else "occur"
        nested_text.append(f"{len(cs)} {lv} of {A} {verb} almost only with one {B}: {shown}{more}.")
        # clean contrasts: several A-levels sharing the same B-level differ in A only (as far as B goes)
        shared = defaultdict(list)
        for c in cs:
            shared[c["b_level"]].append(c["a_level"])
        for y, xs in shared.items():
            if len(xs) >= 2 and y.lower() not in CATCH_ALL:
                contrasts.append(f"{A} " + ", ".join(f"'{x}'" for x in xs) + f" {'both' if len(xs) == 2 else 'all'} occur with {B} '{y}'. "
                                 f"Comparing them shows the effect of {A} with {B} fixed.")
    for t in coincide: add("coincide", t)
    for t in nested_text: add("nested", t)
    for t in contrasts: add("contrast", t)

    recorded = {d.dimension for d in dims if d.dimension}
    if any(d.dimension for d in dims):
        not_rec = [DIMENSION_TEXT[k] for k in DIMENSIONS if k not in recorded]
        if not_rec:
            add("unrecorded", "Not recorded, so not validatable with this data: " + "; ".join(not_rec) + ".")
    return Profile(n, n_pat, per_pat, n_pos, pos_pat_total, dims, levels, missing, confounds, cv, need, findings, [])


def cramers_v(tab: dict) -> float:
    rows = list(tab)
    cols = sorted({y for c in tab.values() for y in c})
    n = sum(sum(c.values()) for c in tab.values())
    if n == 0 or len(rows) < 2 or len(cols) < 2:
        return 0.0
    rs = {x: sum(tab[x].values()) for x in rows}
    cs = {y: sum(tab[x][y] for x in rows) for y in cols}
    chi2 = sum((tab[x][y] - rs[x] * cs[y] / n) ** 2 / (rs[x] * cs[y] / n) for x in rows for y in cols if rs[x] and cs[y])
    return math.sqrt(chi2 / (n * (min(len(rows), len(cols)) - 1)))


# ---------------------------------------------------------------- report
def report(p: Profile, source: str, label_text: str | None) -> str:
    L = [f"# Data profile: {source}", ""]
    L.append("Generated by the JR Anchored metadata profiler. It shows what the data covers and what it can prove; "
             "it does not judge whether that matches the intended use.")
    L.append("")
    L.append("## Overview")
    L.append("")
    L.append("| Item | Value |")
    L.append("| --- | --- |")
    L.append(f"| Records | {p.n_records:,} |")
    if p.n_patients is not None:
        mn, med, mx = p.per_patient
        L.append(f"| Patients | {p.n_patients:,} (records per patient: median {fmt(med)}, max {mx}) |")
    if p.n_pos_records is not None:
        L.append(f"| Positive class | {label_text} |")
        L.append(f"| Positive records | {p.n_pos_records:,} ({p.n_pos_records / max(p.n_records, 1):.1%}) |")
        if p.n_patients is not None:
            L.append(f"| Positive patients | {p.n_pos_patients:,} |")
    if p.need:
        L.extend(["", "Claim checked: " + " ".join(p.need.lines()[:1])[7:],
                  f"A subgroup needs at least {p.need.n_minimum} positive patients to prove it at all, and "
                  f"{p.need.n_planned} for {p.need.power:.0%} probability of success."])
    L.append("")
    L.append("## Findings")
    if not p.findings:
        L.extend(["", "No problems found in the metadata."])
    i = 0
    for cat, head, note in CATEGORIES:
        items = [t for c, t in p.findings if c == cat]
        if not items:
            continue
        L.extend(["", f"### {head}", ""])
        if note:
            L.extend([note, ""])
        for t in items:
            i += 1
            L.append(f"{i}. {t}")
    L.append("")
    if any(d.dimension for d in p.dims):
        L.append("## The seven dimensions")
        L.append("")
        L.append("| Dimension | Recorded as |")
        L.append("| --- | --- |")
        for k in DIMENSIONS:
            cols = [d.name for d in p.dims if d.dimension == k]
            L.append(f"| {DIMENSION_TEXT[k]} | {', '.join(cols) if cols else '**not recorded**'} |")
        L.append("")
    L.append("## Per dimension")
    for d in p.dims:
        t = p.levels[d.name]
        L.append("")
        tag = f" ({DIMENSION_TEXT[d.dimension]})" if d.dimension else ""
        L.append(f"### {d.name}{tag}")
        L.append("")
        head = ["Level", "Records"]
        if p.n_patients is not None:
            head.append("Patients")
        if p.n_pos_records is not None:
            head += ["Positive records", "Positive patients"]
            if p.need:
                head.append("Enough for the claim")
        L.append("| " + " | ".join(head) + " |")
        L.append("| " + " | ".join("---" for _ in head) + " |")
        for r in t:
            cells = [r["level"], f"{r['records']:,}"]
            if "patients" in r:
                cells.append(f"{r['patients']:,}")
            if "pos_records" in r:
                cells += [f"{r['pos_records']:,}", f"{r['pos_patients']:,}"]
                if p.need:
                    cells.append(r.get("status", ""))
            L.append("| " + " | ".join(cells) + " |")
    if len(p.dims) > 1:
        L.append("")
        L.append("## Association between dimensions")
        L.append("")
        L.append("Cramér's V: 0 = independent, 1 = one dimension fully determines the other. Above about 0.5, "
                 "effects of the two are hard to separate.")
        L.append("")
        L.append("| Dimension | Dimension | Cramér's V |")
        L.append("| --- | --- | --- |")
        for a, b, v in p.cramers_v:
            L.append(f"| {a} | {b} | {v:.2f} |")
    L.append("")
    return "\n".join(L)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.profiler", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("table", help="CSV or TSV file, one row per case")
    ap.add_argument("--dim", action="append", default=[], metavar="COLUMN[=DIMENSION][:EDGES]")
    ap.add_argument("--patient", help="column with the patient (or other independent unit) identifier")
    ap.add_argument("--label", help="column with the reference label")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--positive", help="comma-separated label values that count as positive")
    g.add_argument("--positive-contains", help="a label counts as positive if it contains this text")
    c = ap.add_mutually_exclusive_group()
    c.add_argument("--claim-at-least", type=float, help="claim to check, e.g. sensitivity >= 0.90")
    c.add_argument("--claim-at-most", type=float, help="claim to check, e.g. failure rate <= 0.10")
    ap.add_argument("--expected", type=float, help="expected true rate for the claim")
    ap.add_argument("--confidence", type=float, default=0.95)
    ap.add_argument("--power", type=float, default=0.8)
    ap.add_argument("--out", help="write the report here (Markdown); default: print it")
    a = ap.parse_args(argv)
    if not a.dim:
        ap.error("give at least one --dim")
    if (a.claim_at_least or a.claim_at_most) and a.expected is None:
        ap.error("a claim needs --expected")
    if (a.claim_at_least or a.claim_at_most) and not a.label:
        ap.error("a claim needs --label")
    need = None
    if a.claim_at_least is not None:
        need = samplesize.plan(a.claim_at_least, a.expected, "at_least", a.confidence, a.power)
    elif a.claim_at_most is not None:
        need = samplesize.plan(a.claim_at_most, a.expected, "at_most", a.confidence, a.power)
    cols, rows = read_table(a.table)
    pos = {clean(v) for v in a.positive.split(",")} if a.positive else None
    if a.label and pos is None and a.positive_contains is None:
        ap.error("with --label, give --positive or --positive-contains")
    prof = profile(rows, [parse_dim(s) for s in a.dim], a.patient, a.label, pos, a.positive_contains, need, cols)
    label_text = None
    if a.label:
        label_text = f"'{a.label}' contains {a.positive_contains!r}" if a.positive_contains else f"'{a.label}' in {sorted(pos)}"
    text = report(prof, a.table.split("/")[-1], label_text)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {a.out}: {len(prof.findings)} findings", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
