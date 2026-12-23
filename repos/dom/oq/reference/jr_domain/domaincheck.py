"""JR Anchored domain-check evaluator: does a run-time check refuse the cases where the model fails?

A device may refuse an input before the AI judges it: a quality check, an out-of-domain detector, a confidence
rule. Such a check is only a safety measure if it refuses the cases on which the model would be wrong, and in
particular the parts of the domain where the model fails. That it passes 95 % of familiar data shows nothing.

Give one row per case with the model's correctness (or what it is derived from), the check's value or verdict,
and the columns that describe the domain. Per subgroup the report gives the share that passes, the error among
passed and refused cases, the share of all errors the check refuses, and, with a claim, whether the error among
passed cases stays below the limit. It flags:

  silent failure   the check passes most cases of a subgroup on which the model fails
  catches          the check refuses much of a subgroup, and the refused cases are the wrong ones
  refuses for nothing  the check refuses much of a subgroup without lowering the error

Command line:
    python -m jr_domain.domaincheck predictions.csv --pred predicted --label label --patient patient \\
        --check domain_distance --in-domain low --cut-on role=calibration --pass-share 0.95 \\
        --where role=test,external --error-at-most 0.05 \\
        --dim operator=operator --dim machine=device --dim country=population --out domaincheck.md
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

from . import samplesize
from .metrics import POSITIVE_WORDS, Case, ErrorRate, auroc, error_rate, fmt_t, normalise, p3, parse_where
from .profiler import DIMENSION_TEXT, Dim, band_order, parse_dim, read_table

SILENT_PASS = 0.80        # a subgroup that passes at least this share ...
SILENT_FACTOR = 2.0       # ... with an error among passed cases at least this times the reference: silent failure
REFUSE_SHARE = 0.20       # a subgroup with at least this share refused ...
CATCH_FACTOR = 2.0        # ... and refused cases this times more often wrong: the check catches it
NOTHING_FACTOR = 1.5      # ... or less than this: it refuses for nothing
MIN_CASES = 10
WEAK_AUROC = 0.70
MAX_ROWS = 25
PASS_SHARES = [1.0, 0.99, 0.95, 0.90, 0.80, 0.70, 0.60, 0.50]


@dataclass
class Item:
    error: bool
    value: float | None        # oriented: a higher value means further from the domain; None for a pass/fail check
    accepted: bool
    patient: str
    row: dict


@dataclass
class Rule:
    text: str
    basis: str
    numeric: bool


# ---------------------------------------------------------------- reading
def error_of(a, cols):
    """Return a function row -> True (error) / False / None (cannot tell), from the chosen columns."""
    def need(*cs):
        for c in cs:
            if c not in cols:
                raise SystemExit(f"column {c!r} is not in the table; columns are: {', '.join(cols)}")
    if a.correct:
        need(a.correct)
        good = {normalise(v) for v in a.correct_value} if a.correct_value else POSITIVE_WORDS
        return lambda r: None if r.get(a.correct, "") == "" else normalise(r[a.correct]) not in good
    if a.pred:
        need(a.pred, a.label)
        return lambda r: None if "" in (r.get(a.pred, ""), r.get(a.label, "")) else normalise(r[a.pred]) != normalise(r[a.label])
    need(a.score, a.label)
    pos = {normalise(v) for v in a.positive} if a.positive else POSITIVE_WORDS

    def f(r):
        try:
            s = float(r.get(a.score, ""))
        except ValueError:
            return None
        if r.get(a.label, "") == "":
            return None
        flagged = s <= a.threshold if a.lower_is_positive else s >= a.threshold
        return flagged != (normalise(r[a.label]) in pos)
    return f


def number(v: str) -> float | None:
    try:
        x = float(v)
    except ValueError:
        return None
    return None if math.isnan(x) else x


def choose_cut(rows, a) -> tuple[float, str]:
    if a.cut is not None:
        return a.cut, "given"
    flt = parse_where([a.cut_on])
    vals = sorted(x for r in rows if all(r.get(c, "") in v for c, v in flt)
                  for x in [number(r.get(a.check, ""))] if x is not None)
    if not vals:
        raise SystemExit(f"--cut-on {a.cut_on}: no rows with a numeric {a.check!r}")
    i = max(0, math.ceil(a.pass_share * len(vals)) - 1)
    cut = vals[i] if a.in_domain == "low" else vals[len(vals) - 1 - i]
    return cut, f"{a.pass_share:.0%} of the {len(vals)} rows with {a.cut_on} pass"


def read_items(a):
    cols, rows = read_table(a.table)
    if a.check not in cols:
        raise SystemExit(f"--check column {a.check!r} is not in the table; columns are: {', '.join(cols)}")
    err = error_of(a, cols)
    if a.accept_values:
        ok = {normalise(v) for v in a.accept_values}
        rule = Rule(f"passes if {a.check} is one of {', '.join(a.accept_values)}", "given", False)
        accept = lambda r: normalise(r.get(a.check, "")) in ok
        value = lambda r: None
    else:
        if a.in_domain is None:
            raise SystemExit("a numeric check needs --in-domain low (e.g. a distance) or high (e.g. a confidence)")
        cut, basis = choose_cut(rows, a)
        low = a.in_domain == "low"
        rule = Rule(f"passes if {a.check} {'<=' if low else '>='} {fmt_t(cut)}", basis, True)

        def value(r):
            x = number(r.get(a.check, ""))
            return None if x is None else (x if low else -x)
        accept = lambda r: (lambda x: x is not None and x <= (cut if low else -cut))(value(r))
    flt = parse_where(a.where)
    for c, _ in flt:
        if c not in cols:
            raise SystemExit(f"--where column {c!r} is not in the table")
    items, skipped = [], {}
    for i, r in enumerate(rows):
        if any(r.get(c, "") not in v for c, v in flt):
            continue
        e = err(r)
        if e is None:
            skipped["correctness unknown"] = skipped.get("correctness unknown", 0) + 1
            continue
        if r.get(a.check, "") == "":
            skipped["check value missing (counted as refused)"] = skipped.get("check value missing (counted as refused)", 0) + 1
        pid = r.get(a.patient, "") if a.patient else ""
        items.append(Item(e, value(r), accept(r), pid or f"#row{i}", r))
    if not items:
        raise SystemExit("no records left after reading and filtering")
    return items, rule, skipped, [f"{c} in {{{', '.join(sorted(v))}}}" for c, v in flt]


# ---------------------------------------------------------------- analysis
@dataclass
class Result:
    name: str
    items: list[Item]
    all: ErrorRate
    passed: ErrorRate
    refused: ErrorRate
    auc: float | None
    aliases: list | None = None
    alias: bool = False

    @property
    def pass_share(self) -> float:
        return self.passed.n / self.all.n

    @property
    def caught(self) -> float | None:
        return self.refused.k / self.all.k if self.all.k else None


def evaluate(name, items, confidence, boot) -> Result:
    e = lambda c: c.error
    acc = [c for c in items if c.accepted]
    ref = [c for c in items if not c.accepted]
    vals = [c for c in items if c.value is not None]
    auc = auroc([Case(c.value, c.error, c.patient, {}) for c in vals]) if vals else None
    return Result(name, items, error_rate(items, e, confidence, boot), error_rate(acc, e, confidence, boot),
                  error_rate(ref, e, confidence, 0), auc)


def verdict(r: ErrorRate, limit: float | None, confidence: float) -> str:
    if limit is None:
        return "–"
    if r.n == 0:
        return "nothing passes"
    if r.upper <= limit:
        return "met"
    if r.lower > limit:
        return "**not met**"
    need = samplesize.plan(limit, 0.0, "at_most", confidence).n_minimum
    return f"too few (< {need})" if r.n < need else "not shown"


def findings(overall: Result, reference: Result | None, groups: dict[str, list[Result]], limit, confidence, rule):
    out = []
    ref = reference or overall
    ref_err = ref.passed.est or 0.0
    ref_name = reference.name if reference else "all records"
    if overall.auc is not None and overall.auc < WEAK_AUROC:
        out.append(f"**The check value relates only weakly to the errors** (AUROC {overall.auc:.2f}; 0.5 = chance). It may "
                   f"still detect unfamiliar input, but it does not tell when the model will be wrong.")
    seen: dict[frozenset, Result] = {}         # the same records under another name (e.g. a missing value)
    for dim, rs in groups.items():
        for g in rs:
            key = frozenset(id(c) for c in g.items)
            if key in seen:
                seen[key].aliases.append(f"{dim} = {g.name}")
                g.alias = True
            else:
                seen[key] = g
                g.aliases, g.alias = [], False
    fails, catch, nothing = [], {}, []
    for dim, rs in groups.items():
        for g in rs:
            if g.alias or g.all.n < MIN_CASES:
                continue
            if g.passed.n >= MIN_CASES and g.passed.lower > max(SILENT_FACTOR * ref_err, limit or 0):
                fails.append((dim, g))
                continue
            if 1 - g.pass_share >= REFUSE_SHARE and g.refused.n >= MIN_CASES:
                # nothing passed: compare the refused cases with the reference instead
                p, r = (g.passed.est if g.passed.n else ref_err), g.refused.est
                if r >= CATCH_FACTOR * p and r > p:
                    catch.setdefault(dim, []).append(g)
                elif r < NOTHING_FACTOR * p:
                    nothing.append((dim, g))
    for dim, g in fails:
        also = f" (the same records as {', '.join(g.aliases)})" if g.aliases else ""
        wrong = (f"the model is wrong on {g.passed.est:.1%} of the {g.passed.n} cases it passes (at least "
                 f"{g.passed.lower:.1%}), against {ref_err:.1%} for {ref_name}")
        if g.pass_share >= SILENT_PASS:
            text = f"**Silent failure — {dim} = {g.name}{also}:** the check passes {g.pass_share:.0%} of these cases, but {wrong}."
        else:
            text = (f"**The check passes the wrong cases — {dim} = {g.name}{also}:** it refuses {1 - g.pass_share:.0%}, "
                    f"yet {wrong}.")
        out.append(text + " The check does not protect this part of the domain. Exclude it from the intended use, "
                   "or find a check that recognises it.")
    for dim, gs in catch.items():
        out.append(f"{dim}: the check refuses the errors in " + ", ".join(
            f"{g.name} (refuses {1 - g.pass_share:.0%}, catching {g.caught:.0%} of the errors)" for g in gs)
            + ". Report these refusal rates: users there will often get no answer.")
    for dim, g in nothing:
        out.append(f"{dim} = {g.name}: the check refuses {1 - g.pass_share:.0%} without lowering the error "
                   f"(refused {g.refused.est:.1%}, passed {g.passed.est:.1%}). This costs availability and protects nothing here.")
    if limit is not None:
        for dim, rs in groups.items():
            rs = [g for g in rs if not g.alias]
            bad = [g for g in rs if verdict(g.passed, limit, confidence) == "**not met**"]
            if bad and len(bad) == len(rs) and len(rs) > 1:
                out.append(f"**{dim}: error among passed cases shown above {limit:g} in all {len(rs)} levels.**")
            elif bad:
                out.append(f"**{dim}: error among passed cases shown above {limit:g}** in " + ", ".join(
                    f"{g.name} ({g.passed.k} / {g.passed.n} = {g.passed.est:.3f})" for g in bad) + ".")
    return out


def coverage_table(items: list[Item], confidence: float, sign: float = 1.0) -> list[str]:
    vals = sorted(c.value for c in items if c.value is not None)
    if not vals:
        return []
    out = ["| Share passed | Cut | Error among passed | Upper bound | Errors refused |",
           "| --- | --- | --- | --- | --- |"]
    n_err = sum(c.error for c in items)
    for q in PASS_SHARES:
        cut = vals[max(0, math.ceil(q * len(vals)) - 1)]
        acc = [c for c in items if c.value is not None and c.value <= cut]
        k = sum(c.error for c in acc)
        up = samplesize.upper_bound(k, len(acc), confidence) if acc else None
        caught = (n_err - k) / n_err if n_err else None
        out.append(f"| {len(acc) / len(items):.0%} | {fmt_t(sign * cut)} | {k / len(acc):.1%} | {p3(up)} | "
                   f"{'–' if caught is None else f'{caught:.0%}'} |")
    return out


# ---------------------------------------------------------------- report
def pct(x):
    return "–" if x is None else f"{x:.1%}"


def report(a, items, rule, skipped, filters, overall, reference, dims, groups, confidence) -> str:
    lim = a.error_at_most
    out = [f"# Domain-check evaluation: {a.table.split('/')[-1]}", "",
           "Generated by the JR Anchored domain-check evaluator. It tests whether a run-time check refuses the cases "
           "on which the model is wrong, per part of the operating domain.", "",
           "## Overview", "", "| Item | Value |", "| --- | --- |",
           f"| Records | {len(items)}" + (f" ({'; '.join(filters)})" if filters else "") + " |",
           f"| Patients | {len({c.patient for c in items})} |",
           f"| Check | {rule.text} (cut: {rule.basis}) |",
           f"| Passed | {overall.passed.n} ({overall.pass_share:.1%}) |",
           f"| Claim on passed cases | " + (f"error ≤ {lim:g}, one-sided {confidence:.0%}" if lim is not None else "none (descriptive)") + " |", ""]
    for why, k in skipped.items():
        out.append(f"Note: {k} records — {why}.")
    if skipped:
        out.append("")
    out += ["## Does the check refuse the errors?", "",
            "| Cases | Records | Errors | Error rate | Upper bound |", "| --- | --- | --- | --- | --- |"]
    for name, r in (("all", overall.all), ("passed", overall.passed), ("refused", overall.refused)):
        out.append(f"| {name} | {r.n} | {r.k} | {pct(r.est)} | {p3(r.upper)} |")
    out.append("")
    line = [f"The check refuses {1 - overall.pass_share:.1%} of the cases and {pct(overall.caught)} of the errors."]
    if overall.auc is not None:
        line.append(f"AUROC of the check value for an error: {overall.auc:.2f} (0.5 = chance, 1 = it ranks every error first).")
    if lim is not None:
        line.append(f"Error among passed cases: {verdict(overall.passed, lim, confidence)}.")
    out += [" ".join(line), ""]
    if reference:
        out += [f"Reference ({reference.name}): {reference.pass_share:.1%} pass, error among passed {pct(reference.passed.est)}.", ""]

    f = findings(overall, reference, groups, lim, confidence, rule)
    out += ["## Findings", ""] + ([f"- {x}" for x in f] if f else ["No silent failure, and no subgroup where the check refuses for nothing."]) + [""]

    if not dims:
        out += ["## Per dimension", "",
                "**No subgroups were given** (`--dim`). A silent failure shows only per part of the domain: overall "
                "numbers can look fine while one device, site or population fails. Run again with the columns that "
                "describe the domain.", ""]
    else:
        out += ["## Per dimension", ""]
    for d in dims:
        dim_text = f" — {d.dimension}: {DIMENSION_TEXT[d.dimension]}" if d.dimension else ""
        out += [f"### {d.name}{dim_text}", "",
                "| Level | Records | Passed | Error, all | Error, passed (upper bound) | Error, refused | Errors refused | AUROC | Claim |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        rs = groups[d.name]
        keep = {id(g) for g in sorted(rs, key=lambda g: -g.all.n)[:MAX_ROWS]}
        for g in rs:
            if id(g) in keep:
                out.append(f"| {g.name} | {g.all.n} | {g.pass_share:.0%} | {pct(g.all.est)} | {pct(g.passed.est)} ({p3(g.passed.upper)}) "
                           f"| {pct(g.refused.est)} | {pct(g.caught)} | {p3(g.auc)} | {verdict(g.passed, lim, confidence)} |")
        rest = [g for g in rs if id(g) not in keep]
        if rest:
            out.append(f"| {len(rest)} smaller levels | {sum(g.all.n for g in rest)} | | | | | | | |")
        out.append("")

    cov = coverage_table(items, confidence, -1.0 if a.in_domain == "high" else 1.0) if rule.numeric else []
    if cov:
        out += ["## Stricter or looser cuts", "",
                "The same check with other cuts, on these records. Use it to see the trade-off, not to pick the cut: "
                "a cut chosen on the validation data must be confirmed on new data.", ""] + cov + [""]
    out += ["## How to read this", "",
            "- A check is a safety measure only where it refuses the cases the model gets wrong. A high pass rate on "
            "familiar data, or many refusals of unfamiliar data, does not show that.",
            "- **Silent failure** is the finding that matters most: a part of the domain that the check lets through "
            "while the model fails there. Such a part must leave the intended use, whatever the overall numbers say.",
            "- Refused cases must be counted as the validation plan says: as errors, or left out with the refusal rate "
            "reported. A claim on passed cases alone is only honest together with that rate.",
            "- Subgroups the plan did not name are description, not claims.", ""]
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.domaincheck", description=__doc__.split("\n\n")[0])
    ap.add_argument("table")
    g = ap.add_argument_group("how to tell an error (one of three)")
    g.add_argument("--correct", help="column that is 1/true when the model's output was right")
    g.add_argument("--correct-value", action="append", help="value(s) of --correct that mean right")
    g.add_argument("--pred", help="column with the model's output; an error is pred != label")
    g.add_argument("--score", help="column with a score; an error is (score >= threshold) != label")
    g.add_argument("--label", help="column with the reference label")
    g.add_argument("--threshold", type=float, help="frozen threshold for --score")
    g.add_argument("--positive", action="append")
    g.add_argument("--lower-is-positive", action="store_true")
    c = ap.add_argument_group("the check")
    c.add_argument("--check", required=True, help="column with the check's value or pass/fail verdict")
    c.add_argument("--accept-values", action="append", help="values of --check that mean pass (a pass/fail check)")
    c.add_argument("--in-domain", choices=["low", "high"], help="low: small values pass (a distance); high: large values pass (a confidence)")
    c.add_argument("--cut", type=float, help="the frozen cut")
    c.add_argument("--cut-on", help="or set the cut on these rows, COLUMN=VALUE[,VALUE], so that --pass-share of them pass")
    c.add_argument("--pass-share", type=float, default=0.95)
    ap.add_argument("--patient")
    ap.add_argument("--where", action="append", help="evaluate only rows with COLUMN=VALUE[,VALUE] (repeatable)")
    ap.add_argument("--reference", help="COLUMN=VALUE: the familiar part of the domain, to compare subgroups with")
    ap.add_argument("--error-at-most", type=float, help="claim: error among passed cases at most this")
    ap.add_argument("--dim", action="append", default=[], help="COLUMN[=DIMENSION][:EDGES], as in the profiler")
    ap.add_argument("--confidence", type=float, default=0.95)
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if sum(x is not None for x in (a.correct, a.pred, a.score)) != 1:
        ap.error("give exactly one of --correct, --pred (with --label) or --score (with --label and --threshold)")
    if a.score and (a.label is None or a.threshold is None):
        ap.error("--score needs --label and --threshold")
    if a.pred and a.label is None:
        ap.error("--pred needs --label")
    if not a.accept_values and a.cut is None and a.cut_on is None:
        ap.error("give --cut, --cut-on or --accept-values")
    items, rule, skipped, filters = read_items(a)
    dims = [parse_dim(s) for s in a.dim]
    for d in dims:
        if d.column not in items[0].row:
            ap.error(f"--dim column {d.column!r} is not in the table")
    overall = evaluate("all records", items, a.confidence, a.boot)
    reference = None
    if a.reference:
        (col, vals), = parse_where([a.reference])
        sel = [c for c in items if c.row.get(col, "") in vals]
        if not sel:
            ap.error(f"--reference {a.reference}: no such rows among the evaluated records")
        reference = evaluate(a.reference, sel, a.confidence, a.boot)
    groups = {}
    for d in dims:
        by = {}
        for c in items:
            by.setdefault(d.value(c.row) or "(missing)", []).append(c)
        groups[d.name] = [evaluate(lv, by[lv], a.confidence, a.boot) for lv in band_order(by)]
    text = report(a, items, rule, skipped, filters, overall, reference, dims, groups, a.confidence)
    if a.out:
        open(a.out, "w").write(text)
        print(f"written {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
