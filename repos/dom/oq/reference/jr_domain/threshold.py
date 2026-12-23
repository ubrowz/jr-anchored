"""JR Anchored threshold certifier: choose a decision threshold that carries a guarantee.

A threshold is usually set so that the calibration data reach the wanted sensitivity, for example 95 %. With few
positives that threshold rests on one or two cases and often gives less on new data. This tool picks the threshold
from the order of the positive scores so that, with the stated confidence, the true sensitivity on new data from
the same domain is at least the limit. The rule is the same exact (Clopper-Pearson) rule as the sample-size
calculator: on n calibration positives you may miss at most as many as would still prove the limit.

  - With --sensitivity-at-least L: the highest threshold that still guarantees sensitivity >= L.
  - With --specificity-at-least L: the lowest threshold that still guarantees specificity >= L.
  - With both: the range that guarantees both, if there is one.

The guarantee holds for new cases exchangeable with the calibration cases: the same devices, sites and case mix.
It does not carry over to another part of the operating domain; that is what the subgroup report tests.

Command line:
    python -m jr_domain.threshold PREDICTIONS.csv --score af_score --label af --patient patient_id \\
        --where role=calibration --sensitivity-at-least 0.90 --specificity-at-least 0.90 --out threshold.md
"""
from __future__ import annotations

import argparse
import math
import random
import statistics
from dataclasses import dataclass, replace
from functools import lru_cache

from . import samplesize
from .metrics import Case, Data, auroc, fmt_t, p3, rate, read_predictions, zero_miss_minimum


@dataclass
class Side:
    which: str                 # "sens" or "spec"
    limit: float
    n_records: int
    n_patients: int
    allowed: int               # errors allowed among the calibration cases (-1: none, cannot be guaranteed)
    threshold: float | None    # oriented: highest (sens) or lowest (spec) threshold with the guarantee
    needed: int                # fewest cases of this class that make any guarantee possible
    candidates: list[tuple[str, int, float, float]]   # (label, errors, oriented threshold, confidence)


@lru_cache(maxsize=None)
def allowed_errors(n: int, limit: float, confidence: float) -> int:
    return samplesize.max_failures(n, 1 - limit, confidence) if n else -1


def confidence_of(errors: int, n: int, limit: float) -> float:
    """Probability that the true rate is >= limit when the threshold sits at the (errors+1)-th case."""
    return 1 - samplesize.binom_cdf(errors, n, 1 - limit)


def sens_side(cases: list[Case], limit: float, confidence: float) -> Side:
    pos = sorted(c.score for c in cases if c.positive)
    n_pat = len({c.patient for c in cases if c.positive})
    # with several records per patient the records are not independent: count patients (fewer errors allowed)
    n_eff = min(len(pos), n_pat)
    allowed = allowed_errors(n_eff, limit, confidence)
    thr = pos[allowed] if 0 <= allowed < len(pos) else None
    cands = _candidates(pos, len(pos), n_eff, limit, allowed)
    return Side("sens", limit, len(pos), n_pat, allowed, thr, zero_miss_minimum(limit, confidence), cands)


def spec_side(cases: list[Case], limit: float, confidence: float) -> Side:
    neg = sorted((c.score for c in cases if not c.positive), reverse=True)
    n_pat = len({c.patient for c in cases if not c.positive})
    n_eff = min(len(neg), n_pat)
    allowed = allowed_errors(n_eff, limit, confidence)
    thr = math.nextafter(neg[allowed], math.inf) if 0 <= allowed < len(neg) else None
    cands = []
    for j in _rows(allowed, len(neg), limit):
        cands.append(("", j, math.nextafter(neg[j], math.inf), confidence_of(j, n_eff, limit)))
    _label(cands, allowed, len(neg), limit)
    return Side("spec", limit, len(neg), n_pat, allowed, thr, zero_miss_minimum(limit, confidence), cands)


def _rows(allowed: int, n: int, limit: float) -> list[int]:
    point = math.floor((1 - limit) * n)
    js = {0, point} | {allowed + d for d in (-2, -1, 0, 1, 2)}
    return sorted(j for j in js if 0 <= j < n)


def _candidates(pos, n, n_eff, limit, allowed):
    cands = [("", j, pos[j], confidence_of(j, n_eff, limit)) for j in _rows(allowed, n, limit)]
    _label(cands, allowed, n, limit)
    return cands


def _label(cands, allowed, n, limit):
    point = math.floor((1 - limit) * n)
    for i, (_, j, t, c) in enumerate(cands):
        tags = []
        if j == allowed:
            tags.append("**certified**")
        if j == point:
            tags.append("calibration estimate = limit")
        cands[i] = (", ".join(tags), j, t, c)


def stability(cases: list[Case], side: str, limit: float, confidence: float, boot: int = 1000,
              seed: int = 0) -> tuple[float, float] | None:
    """5th-95th percentile of the certified threshold when the calibration patients are resampled."""
    by: dict[str, list[Case]] = {}
    for c in cases:
        by.setdefault(c.patient, []).append(c)
    pats = list(by)
    rnd = random.Random(seed)
    ts = []
    for _ in range(boot):
        # a patient drawn twice counts as two patients, as in any cluster bootstrap
        sample = [replace(c, patient=f"{p}#{i}") for i, p in enumerate(rnd.choices(pats, k=len(pats))) for c in by[p]]
        s = sens_side(sample, limit, confidence) if side == "sens" else spec_side(sample, limit, confidence)
        if s.threshold is not None:
            ts.append(s.threshold)
    if len(ts) < boot / 2:
        return None
    q = statistics.quantiles(ts, n=20)
    return q[0], q[-1]


# ---------------------------------------------------------------- report
def report(data: Data, sides: list[Side], confidence: float, source: str, boot: int) -> str:
    cases = data.cases
    tu = data.to_table_units
    n_pos = sum(c.positive for c in cases)
    out = [f"# Threshold certificate: {source}", "",
           "Generated by the JR Anchored threshold certifier. It chooses a threshold on calibration data so that the "
           "claim holds, with the stated confidence, on new cases from the same domain.", ""]
    out += ["## Calibration data", "",
            "| Item | Value |", "| --- | --- |",
            f"| Records used | {len(cases)}" + (f" ({'; '.join(data.filters)})" if data.filters else "") + " |",
            f"| Patients | {len({c.patient for c in cases})} |",
            f"| Positive / negative records | {n_pos} / {len(cases) - n_pos} |",
            f"| AUROC (ranking only, no claim) | {p3(auroc(cases))} |",
            f"| Score direction | {'lower score = positive' if data.lower_is_positive else 'higher score = positive'} |",
            f"| Confidence | one-sided {confidence:.0%} |", ""]
    for why, k in data.skipped.items():
        out.append(f"Left out: {k} records ({why}).")
    if data.skipped:
        out.append("")

    names = {"sens": ("sensitivity", "positives", "missed"), "spec": ("specificity", "negatives", "flagged")}
    for s in sides:
        what, cls, err = names[s.which]
        out += [f"## {what.capitalize()} at least {s.limit:g}", ""]
        if s.n_patients < s.n_records:
            out.append(f"The {s.n_records} calibration {cls} come from {s.n_patients} patients. Records of one patient "
                       f"are not independent, so the rule counts patients: fewer {err} are allowed.")
            out.append("")
        if s.threshold is None:
            out += [f"**No threshold can guarantee this.** Even with no {cls} {err}, {min(s.n_records, s.n_patients)} "
                    f"independent {cls} prove a {what} of at most "
                    f"{samplesize.lower_bound(min(s.n_records, s.n_patients), min(s.n_records, s.n_patients), confidence):.3f}. "
                    f"At least {s.needed} independent {cls} are needed before any threshold can carry this guarantee.", ""]
        else:
            out += [f"**Certified threshold: {data.threshold_text(s.threshold)}.** At most {s.allowed} of "
                    f"{s.n_records} calibration {cls} {err}. With {confidence:.0%} confidence the {what} on new cases "
                    f"from the same domain is at least {s.limit:g}.", ""]
        out += [f"| Rule | {cls.capitalize()} {err} | Threshold | Calibration {what} | Confidence that true {what} ≥ {s.limit:g} |",
                "| --- | --- | --- | --- | --- |"]
        for tag, j, t, c in s.candidates:
            out.append(f"| {tag} | {j} | {fmt_t(tu(t))} | {(s.n_records - j) / s.n_records:.3f} | {c:.0%} |")
        out.append("")
        if boot and s.threshold is not None:
            st = stability(cases, s.which, s.limit, confidence, boot)
            if st:
                a, b = sorted((tu(st[0]), tu(st[1])))
                out += [f"Stability: when the calibration patients are resampled ({boot} times), the certified threshold "
                        f"lies between {fmt_t(a)} and {fmt_t(b)} in 90 % of resamples.", ""]
        if s.n_records < 3 * s.needed and s.threshold is not None:
            out += [f"Few {cls}: the threshold sits at the score of one case and the next few cases are far apart. "
                    f"Expect it to move when the calibration set changes; more {cls} make it steadier.", ""]

    out += ["## Decision", ""]
    sens = next((s for s in sides if s.which == "sens"), None)
    spec = next((s for s in sides if s.which == "spec"), None)
    chosen = None
    if sens and spec:
        if sens.threshold is None or spec.threshold is None:
            out.append("Both guarantees cannot be given: see above. Collect more calibration cases first.")
        elif spec.threshold <= sens.threshold:
            chosen = sens.threshold
            lo, hi = sorted((tu(spec.threshold), tu(sens.threshold)))
            out.append(f"Thresholds from {fmt_t(lo)} to {fmt_t(hi)} carry both guarantees. "
                       f"Use **{data.threshold_text(chosen)}** to favour specificity, or the other end to favour sensitivity; "
                       f"write the choice in the plan before the validation data are opened.")
        else:
            out.append("No threshold carries both guarantees on this calibration set: the threshold needed for "
                       f"sensitivity ({fmt_t(tu(sens.threshold))}) gives too many false alarms. Lower one of the limits, "
                       "improve the model, or narrow the domain.")
    elif sens or spec:
        s = sens or spec
        chosen = s.threshold
        out.append("No threshold can carry the guarantee: see above." if chosen is None
                   else f"Use **{data.threshold_text(chosen)}**.")
    out.append("")
    if chosen is not None:
        for s, which in ((sens, "sens"), (spec, "spec")):
            r = rate(cases, chosen, which, confidence)
            if r.n:
                out.append(f"At this threshold the calibration {names[which][0]} is {r.k} / {r.n} = {r.est:.3f}.")
        out.append("")
    out += ["## What this certificate does not show", "",
            "- It covers new cases like the calibration cases. On another device, site, operator or population the "
            "scores shift and the guarantee does not hold: test that on the validation data with "
            "`python -m jr_domain.subgroups`.",
            "- The calibration cases must not be part of the validation data, and the threshold must be frozen "
            "before the validation data are opened.",
            "- The guarantee assumes the calibration cases are independent. Several records of one patient are "
            "counted once; cases from one video, session or day may still be alike.", ""]
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.threshold", description=__doc__.split("\n\n")[0])
    ap.add_argument("table", help="predictions table (CSV, TSV or semicolon-separated)")
    ap.add_argument("--score", required=True, help="column with the model score")
    ap.add_argument("--label", required=True, help="column with the reference label")
    ap.add_argument("--positive", action="append", help="label value(s) that mean positive (default 1, true, yes, pos)")
    ap.add_argument("--lower-is-positive", action="store_true", help="a lower score means positive")
    ap.add_argument("--patient", help="patient column; records of one patient are not counted as independent")
    ap.add_argument("--where", action="append", help="use only rows with COLUMN=VALUE[,VALUE] (repeatable)")
    ap.add_argument("--sensitivity-at-least", type=float)
    ap.add_argument("--specificity-at-least", type=float)
    ap.add_argument("--confidence", type=float, default=0.95)
    ap.add_argument("--boot", type=int, default=1000, help="resamples for the stability range (0 = skip)")
    ap.add_argument("--out", help="write the Markdown report here instead of printing it")
    a = ap.parse_args(argv)
    if a.sensitivity_at_least is None and a.specificity_at_least is None:
        ap.error("give --sensitivity-at-least and/or --specificity-at-least")
    data = read_predictions(a.table, a.score, a.label, a.positive, a.patient, a.lower_is_positive, a.where)
    sides = []
    if a.sensitivity_at_least is not None:
        sides.append(sens_side(data.cases, a.sensitivity_at_least, a.confidence))
    if a.specificity_at_least is not None:
        sides.append(spec_side(data.cases, a.specificity_at_least, a.confidence))
    text = report(data, sides, a.confidence, a.table.split("/")[-1], a.boot)
    if a.out:
        open(a.out, "w").write(text)
        print(f"written {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
