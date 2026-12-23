"""JR Anchored subgroup report: judge a frozen threshold in every part of the operating domain.

Give the validation predictions, the frozen threshold, the claim and the columns that describe the domain
(device, site, age band, ...). For the whole set and for each level of each column the report gives sensitivity and
specificity with one-sided exact bounds (and a patient-cluster bootstrap bound when patients have several records),
and one of three verdicts:

  met        the lower bound clears the limit
  not met    the upper bound is below the limit: the subgroup is shown to be worse
  not shown  neither: too few cases to decide; the report says how many would be needed

It also flags subgroups where the ranking holds (AUROC as good as overall) but the threshold does not: the scores
have shifted, as on a new device. AUROC is reported, never judged.

Command line:
    python -m jr_domain.subgroups PREDICTIONS.csv --score af_score --label af --patient patient_id \\
        --where role=test --threshold 0.42 --sensitivity-at-least 0.90 --specificity-at-least 0.90 \\
        --dim device=device --dim site=setting --dim age=population:50,70 --out subgroups.md
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass

from . import samplesize
from .metrics import Case, Data, Rate, approx_needed, auroc, fmt_t, p3, rate, read_predictions, records_per_patient, zero_miss_minimum
from .profiler import DIMENSION_TEXT, Dim, band_order, parse_dim

SHIFT_AUROC = 0.02   # a level whose AUROC is within this of the overall AUROC ...
SHIFT_RATE = 0.10    # ... but whose sensitivity or specificity is this much lower: the threshold has shifted
MIN_SHIFT_CASES = 10
MAX_ROWS = 25       # per-dimension tables show the largest levels; the rest as one row


@dataclass
class Group:
    dim: str
    level: str
    cases: list[Case]
    sens: Rate
    spec: Rate
    auc: float | None
    flagged: float


def verdict(r: Rate, limit: float | None, confidence: float) -> str:
    if r.n == 0:
        return "no cases"
    if limit is None:
        return "–"
    if r.lower >= limit:
        return "met"
    if r.upper < limit:
        return "**not met**"
    if r.est <= limit:
        return "not shown (estimate ≤ limit)"
    if r.n < zero_miss_minimum(limit, confidence):
        return f"too few (< {zero_miss_minimum(limit, confidence)})"
    need = approx_needed(limit, r.est, confidence)
    return "not shown (estimate just above limit)" if need > 10_000 else f"not shown (~{need} needed)"


def judged(g: "Group", sens_lim, spec_lim, confidence) -> bool:
    """A level is judged when at least one of its criteria has enough cases to be met at all."""
    if sens_lim is None and spec_lim is None:
        return len(g.cases) >= 30
    return any(lim is not None and r.n >= zero_miss_minimum(lim, confidence)
               for r, lim in ((g.sens, sens_lim), (g.spec, spec_lim)))


def evaluate(cases: list[Case], t: float, confidence: float, boot: int, dim: str, level: str) -> Group:
    return Group(dim, level, cases, rate(cases, t, "sens", confidence, boot), rate(cases, t, "spec", confidence, boot),
                 auroc(cases), sum(c.score >= t for c in cases) / len(cases))


def analyse(data: Data, t: float, dims: list[Dim], confidence: float, boot: int):
    overall = evaluate(data.cases, t, confidence, boot, "all", "all records")
    groups: dict[str, list[Group]] = {}
    for d in dims:
        by: dict[str, list[Case]] = {}
        for c in data.cases:
            by.setdefault(d.value(c.row) or "(missing)", []).append(c)
        groups[d.name] = [evaluate(by[lv], t, confidence, boot, d.name, lv) for lv in band_order(by)]
    return overall, groups


def shifted(g: Group, ref: Group | None, sens_lim, spec_lim) -> str | None:
    """The ranking holds but the threshold does not: return the rate that suffers, else None."""
    if g.auc is None or g.sens.n < MIN_SHIFT_CASES or g.spec.n < MIN_SHIFT_CASES:
        return None
    if ref is not None and ref.auc is not None and g.auc < ref.auc - SHIFT_AUROC:
        return None
    if ref is None and g.auc < 0.9:
        return None
    sides = (("sensitivity", g.sens, sens_lim, g.spec, spec_lim, ref.sens if ref else None),
             ("specificity", g.spec, spec_lim, g.sens, sens_lim, ref.spec if ref else None))
    for what, r, lim, other, olim, o in sides:
        short_of_claim = lim is not None and r.est < lim and olim is not None and other.lower >= olim + 0.05
        short_of_overall = o is not None and o.n and r.est < o.est - SHIFT_RATE
        if short_of_claim or short_of_overall:
            return what
    return None


def findings(overall: Group, groups: dict[str, list[Group]], sens_lim, spec_lim, confidence) -> list[str]:
    out = []
    w = shifted(overall, None, sens_lim, spec_lim)
    if w:
        other = "specificity" if w == "sensitivity" else "sensitivity"
        r = overall.sens if w == "sensitivity" else overall.spec
        out.append(f"**All records: the threshold does not fit these data.** The model ranks the cases well "
                   f"(AUROC {overall.auc:.3f}) and {other} has room to spare, but {w} is {r.est:.3f}. The scores on these "
                   f"data are shifted against the calibration data. Usual cause: the threshold was set on another part "
                   f"of the domain (another device, site or population), or on too few cases. Check the threshold "
                   f"certificate; set a new threshold on calibration data from this domain, then validate again on new data.")
    for dim, gs in groups.items():
        for lim, what, cls, get in ((sens_lim, "sensitivity", "positives", lambda g: g.sens),
                                    (spec_lim, "specificity", "negatives", lambda g: g.spec)):
            if lim is None:
                continue
            have = [g for g in gs if get(g).n]
            bad = [g for g in have if get(g).upper < lim]
            zmin = zero_miss_minimum(lim, confidence)
            low = [g for g in have if g not in bad and get(g).n >= zmin and get(g).lower < lim and get(g).est <= lim]
            few = [g for g in have if g not in bad and get(g).n < zmin]
            if bad and len(bad) == len(have) and len(have) > 1:
                out.append(f"**{dim}: {what} not met in any of its {len(have)} levels**: "
                           + ", ".join(f"{g.level} ({get(g).est:.3f})" for g in bad)
                           + ". The shortfall is not in one part of this dimension; it is everywhere.")
            elif bad:
                out.append(f"**{dim}: {what} not met in {len(bad)} of {len(have)} levels**: "
                           + ", ".join(f"{g.level} ({get(g).est:.3f}, upper bound {get(g).upper:.3f})" for g in bad)
                           + ". These are shown to be worse than the limit: exclude them from the intended use, or fix the model for them.")
            if low:
                out.append(f"{dim}: {what} estimate at or below {lim:g} in " + ", ".join(
                    f"{g.level} ({get(g).k} / {get(g).n})" for g in low) + ". Not shown worse, but more cases are unlikely to make the claim.")
            if few:
                out.append(f"{dim}: {len(few)} of {len(have)} levels {'has' if len(few) == 1 else 'have'} fewer than {zero_miss_minimum(lim, confidence)} "
                           f"{cls}, so {what} ≥ {lim:g} cannot be shown there even with no errors"
                           + (": " + ", ".join(g.level for g in few) if len(few) <= 8 else "")
                           + ". Claim these only after collecting more cases, or pool them if the plan names the pool.")
        sh = [(g, shifted(g, overall, sens_lim, spec_lim)) for g in gs]
        sh = [(g, x) for g, x in sh if x]
        big = [g for g in gs if g.sens.n >= MIN_SHIFT_CASES and g.spec.n >= MIN_SHIFT_CASES]
        if sh and len(sh) < len(big):          # the shift sits in some levels, not in all
            out.append(f"{dim}: the model ranks cases as well as overall, but the threshold fits worse in "
                       + ", ".join(f"{g.level} ({x} {(g.sens if x == 'sensitivity' else g.spec).est:.3f}, AUROC {g.auc:.3f})" for g, x in sh)
                       + ". The scores have shifted there. A separate threshold for such a level needs its own calibration and validation data.")
    return out


def row(g: Group, sens_lim, spec_lim, confidence, first: str) -> str:
    def cell(r: Rate):
        if r.n == 0:
            return "–", "–"
        b = p3(r.lower)
        if r.boot_lower is not None and r.boot_lower < r.exact_lower:
            b += "ᵇ"
        return f"{r.k} / {r.n} = {r.est:.3f}", b
    s, sb = cell(g.sens)
    p, pb = cell(g.spec)
    return (f"| {first} | {len({c.patient for c in g.cases})} | {s} | {sb} | {verdict(g.sens, sens_lim, confidence)} "
            f"| {p} | {pb} | {verdict(g.spec, spec_lim, confidence)} |")


HEAD = ["| {first} | Patients | Sensitivity | Lower bound | Verdict | Specificity | Lower bound | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |"]


def report(data: Data, t: float, dims: list[Dim], overall: Group, groups, sens_lim, spec_lim,
           confidence: float, source: str) -> str:
    n_pos = sum(c.positive for c in data.cases)
    claim = " and ".join(x for x in (f"sensitivity ≥ {sens_lim:g}" if sens_lim is not None else "",
                                     f"specificity ≥ {spec_lim:g}" if spec_lim is not None else "") if x) or "none (descriptive)"
    out = [f"# Subgroup report: {source}", "",
           "Generated by the JR Anchored subgroup report. It judges one frozen threshold in every part of the "
           "operating domain that the data describe.", ""]
    out += ["## Overview", "", "| Item | Value |", "| --- | --- |",
            f"| Records | {len(data.cases)}" + (f" ({'; '.join(data.filters)})" if data.filters else "") + " |",
            f"| Patients | {len({c.patient for c in data.cases})} (records per patient {records_per_patient(data.cases):.2f}) |",
            f"| Positive / negative records | {n_pos} / {len(data.cases) - n_pos} |",
            f"| Frozen threshold | {data.threshold_text(t)} |",
            f"| Claim per subgroup | {claim}, one-sided {confidence:.0%} |",
            f"| AUROC, all records (no claim) | {p3(overall.auc)} |", ""]
    for why, k in data.skipped.items():
        out.append(f"Left out: {k} records ({why}).")
    if data.skipped:
        out.append("")

    every = [g for gs in groups.values() for g in gs]
    judged_ = [g for g in every if judged(g, sens_lim, spec_lim, confidence)]
    tally = {}
    for g in judged_:
        for r, lim in ((g.sens, sens_lim), (g.spec, spec_lim)):
            if lim is not None and r.n:
                v = verdict(r, lim, confidence).split(" (")[0].strip("*")
                tally[v] = tally.get(v, 0) + 1
    out += ["## Summary", "", *HEAD]
    out[-2] = out[-2].format(first="Subgroup")
    out.append(row(overall, sens_lim, spec_lim, confidence, "**all records**"))
    for g in judged_:
        out.append(row(g, sens_lim, spec_lim, confidence, f"{g.dim} = {g.level}"))
    skipped = {}
    for g in every:
        if g not in judged_:
            skipped[g.dim] = skipped.get(g.dim, 0) + 1
    if skipped:
        out += ["", "Not in this table, because no criterion has enough cases to be met at all: "
                + ", ".join(f"{k} levels of {d}" for d, k in skipped.items()) + ". They are listed under Per dimension."]
    out += ["", "Verdicts over the subgroup criteria in this table: " + (", ".join(f"{v} {k}" for v, k in tally.items()) or "none") + ".",
            *(["Bounds marked ᵇ come from the patient-cluster bootstrap, which was lower than the exact bound."]
              if any(r.boot_lower is not None and r.boot_lower < r.exact_lower
                     for g in [overall] + judged_ for r in (g.sens, g.spec)) else []), ""]

    f = findings(overall, groups, sens_lim, spec_lim, confidence)
    out += ["## Findings", ""] + ([f"- {x}" for x in f] if f else ["No subgroup was shown to be worse and none showed a threshold shift."]) + [""]

    if not dims:
        out += ["## Per dimension", "",
                "**No subgroups were given** (`--dim`), so only the whole set was judged. A threshold that fits overall "
                "can still fail on one device, site or population: run again with the columns that describe the domain.", ""]
    else:
        out += ["## Per dimension", ""]
    for d in dims:
        dim_text = f" — {d.dimension}: {DIMENSION_TEXT[d.dimension]}" if d.dimension else ""
        out += [f"### {d.name}{dim_text}", "",
                "| Level | Records | Positives | Flagged | AUROC (no claim) | Sensitivity | Specificity |",
                "| --- | --- | --- | --- | --- | --- | --- |"]
        gs = groups[d.name]
        keep = set(id(g) for g in sorted(gs, key=lambda g: -len(g.cases))[:MAX_ROWS])
        for g in gs:
            if id(g) in keep:
                out.append(f"| {g.level} | {len(g.cases)} | {g.sens.n} | {g.flagged:.1%} | {p3(g.auc)} "
                           f"| {p3(g.sens.est)} | {p3(g.spec.est)} |")
        rest = [g for g in gs if id(g) not in keep]
        if rest:
            n = sum(len(g.cases) for g in rest)
            out.append(f"| {len(rest)} smaller levels | {n} | {sum(g.sens.n for g in rest)} | | | | |")
        if len(gs) == 1:
            out.append("")
            out.append(f"Only one level: this dimension does not vary in these data, so they say nothing about the others.")
        out.append("")

    m = sum(tally.values())
    out += ["## How to read this", "",
            "- A criterion is met only when the lower bound, not the estimate, clears the limit.",
            "- **not met** means the subgroup is shown to be worse than the limit. **not shown** means the data cannot "
            "decide; it is not evidence that the subgroup is fine.",
            f"- Each criterion is tested at {confidence:.0%} confidence, so a subgroup that is truly worse is rarely "
            f"called met. The other way round, if each criterion has 80 % probability of being met, all {m} together "
            f"have about {0.8 ** max(m, 1):.0%}: claim only the subgroups the validation plan names, sized with the "
            "sample-size calculator, and treat the rest as description.",
            "- Subgroups found here after the data were seen are exploratory. A claim for a subgroup must be in the "
            "signed plan before the analysis.",
            "- AUROC says how well the model ranks cases, not how well the frozen threshold works.", ""]
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.subgroups", description=__doc__.split("\n\n")[0])
    ap.add_argument("table", help="predictions table (CSV, TSV or semicolon-separated)")
    ap.add_argument("--score", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--positive", action="append", help="label value(s) that mean positive (default 1, true, yes, pos)")
    ap.add_argument("--lower-is-positive", action="store_true")
    ap.add_argument("--patient", help="patient column, for the cluster bootstrap")
    ap.add_argument("--where", action="append", help="use only rows with COLUMN=VALUE[,VALUE] (repeatable)")
    ap.add_argument("--threshold", type=float, required=True, help="the frozen threshold, in the table's score units")
    ap.add_argument("--sensitivity-at-least", type=float)
    ap.add_argument("--specificity-at-least", type=float)
    ap.add_argument("--dim", action="append", default=[], help="COLUMN[=DIMENSION][:EDGES], as in the profiler")
    ap.add_argument("--confidence", type=float, default=0.95)
    ap.add_argument("--boot", type=int, default=2000, help="patient-cluster bootstrap resamples (0 = exact bounds only)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    data = read_predictions(a.table, a.score, a.label, a.positive, a.patient, a.lower_is_positive, a.where)
    dims = [parse_dim(s) for s in a.dim]
    for d in dims:
        if d.column not in data.cases[0].row:
            ap.error(f"--dim column {d.column!r} is not in the table")
    t = -a.threshold if a.lower_is_positive else a.threshold
    overall, groups = analyse(data, t, dims, a.confidence, a.boot)
    text = report(data, t, dims, overall, groups, a.sensitivity_at_least, a.specificity_at_least, a.confidence,
                  a.table.split("/")[-1])
    if a.out:
        open(a.out, "w").write(text)
        print(f"written {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
