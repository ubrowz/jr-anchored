"""Shared pieces of the JR Anchored threshold certifier and subgroup report.

Reading a predictions table, counting at a threshold, exact bounds, a patient-cluster bootstrap and AUROC.
Standard library only, except the cluster bootstrap, which uses numpy when it is installed.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from statistics import NormalDist

from . import samplesize
from .profiler import read_table

POSITIVE_WORDS = {"1", "true", "yes", "y", "pos", "positive"}


@dataclass
class Case:
    score: float          # oriented: a higher value always means "more likely positive"
    positive: bool
    patient: str
    row: dict


@dataclass
class Data:
    cases: list[Case]
    lower_is_positive: bool
    skipped: dict[str, int]    # reason -> records left out
    filters: list[str]

    def threshold_text(self, t: float) -> str:
        """The decision rule in the units of the table."""
        return f"positive if score <= {fmt_t(-t)}" if self.lower_is_positive else f"positive if score >= {fmt_t(t)}"

    def to_table_units(self, t: float) -> float:
        return -t if self.lower_is_positive else t


def fmt_t(x: float) -> str:
    return f"{x:.6g}"


def parse_where(specs: list[str] | None) -> list[tuple[str, set[str]]]:
    out = []
    for s in specs or []:
        if "=" not in s:
            raise SystemExit(f"cannot read --where {s!r}; use COLUMN=VALUE[,VALUE]")
        col, vals = s.split("=", 1)
        out.append((col.strip(), {v.strip() for v in vals.split(",")}))
    return out


def normalise(v: str) -> str:
    v = v.strip()
    if re.fullmatch(r"-?\d+\.0+", v):
        v = v.split(".")[0]
    return v.lower()


def read_predictions(path: str, score: str, label: str, positive: list[str] | None = None,
                     patient: str | None = None, lower_is_positive: bool = False,
                     where: list[str] | None = None) -> Data:
    cols, rows = read_table(path)
    for c in [score, label] + ([patient] if patient else []):
        if c not in cols:
            raise SystemExit(f"column {c!r} not in {path}; columns are: {', '.join(cols)}")
    filters = parse_where(where)
    for c, _ in filters:
        if c not in cols:
            raise SystemExit(f"--where column {c!r} not in {path}")
    pos_values = {normalise(p) for p in positive} if positive else POSITIVE_WORDS
    cases, skipped = [], {}
    for i, r in enumerate(rows):
        if any(r.get(c, "") not in vals for c, vals in filters):
            continue
        s, y = r.get(score, ""), r.get(label, "")
        if s == "" or y == "":
            skipped["score or label missing"] = skipped.get("score or label missing", 0) + 1
            continue
        try:
            x = float(s)
        except ValueError:
            skipped["score not a number"] = skipped.get("score not a number", 0) + 1
            continue
        if math.isnan(x):
            skipped["score not a number"] = skipped.get("score not a number", 0) + 1
            continue
        pid = r.get(patient, "") if patient else ""
        cases.append(Case(-x if lower_is_positive else x, normalise(y) in pos_values, pid or f"#row{i}", r))
    if not cases:
        raise SystemExit("no records left after reading and filtering")
    return Data(cases, lower_is_positive, skipped, [f"{c} in {{{', '.join(sorted(v))}}}" for c, v in filters])


# ---------------------------------------------------------------- rates and bounds
@dataclass
class Rate:
    k: int
    n: int
    lower: float | None        # one-sided bound used for the decision: the lower of exact and bootstrap
    upper: float | None
    exact_lower: float | None
    boot_lower: float | None

    @property
    def est(self) -> float | None:
        return self.k / self.n if self.n else None


def rate(cases: list[Case], t: float, which: str, confidence: float = 0.95, boot: int = 2000,
         seed: int = 0) -> Rate:
    """which = 'sens' (positives flagged) or 'spec' (negatives not flagged)."""
    want_pos = which == "sens"
    sel = [c for c in cases if c.positive == want_pos]
    k = sum(1 for c in sel if (c.score >= t) == want_pos)
    n = len(sel)
    if n == 0:
        return Rate(0, 0, None, None, None, None)
    lo, hi = samplesize.lower_bound(k, n, confidence), samplesize.upper_bound(k, n, confidence)
    b = cluster_lower(sel, lambda c: (c.score >= t) == want_pos, confidence, boot, seed)
    return Rate(k, n, lo if b is None else min(lo, b), hi, lo, b)


def proportion(items: list, success, confidence: float = 0.95, boot: int = 2000, seed: int = 0) -> Rate:
    """Share of `items` (anything with a .patient) for which success(item) is true, with exact and cluster bounds."""
    n = len(items)
    if n == 0:
        return Rate(0, 0, None, None, None, None)
    k = sum(1 for c in items if success(c))
    lo, hi = samplesize.lower_bound(k, n, confidence), samplesize.upper_bound(k, n, confidence)
    b = cluster_lower(items, success, confidence, boot, seed)
    return Rate(k, n, lo if b is None else min(lo, b), hi, lo, b)


@dataclass
class ErrorRate:
    k: int                     # errors
    n: int
    upper: float | None        # one-sided bound used for the decision: the higher of exact and bootstrap
    lower: float | None        # exact one-sided lower bound
    boot_upper: float | None

    @property
    def est(self) -> float | None:
        return self.k / self.n if self.n else None


def error_rate(items: list, is_error, confidence: float = 0.95, boot: int = 2000, seed: int = 0) -> ErrorRate:
    """Share of errors with bounds; the decision bound is the upper one, made conservative over patients."""
    r = proportion(items, lambda c: not is_error(c), confidence, boot, seed)
    if r.n == 0:
        return ErrorRate(0, 0, None, None, None)
    return ErrorRate(r.n - r.k, r.n, 1 - r.lower, 1 - r.upper, None if r.boot_lower is None else 1 - r.boot_lower)


def cluster_lower(sel: list[Case], success, confidence: float, boot: int, seed: int) -> float | None:
    """One-sided percentile lower bound from resampling patients. None when every patient has one record
    (the exact bound is then the right one) or numpy is not installed."""
    per: dict[str, list[int]] = {}
    for c in sel:
        kn = per.setdefault(c.patient, [0, 0])
        kn[0] += 1 if success(c) else 0
        kn[1] += 1
    if boot <= 0 or len(per) == len(sel) or len(per) < 2:
        return None
    try:
        import numpy as np
    except ImportError:
        return None
    kn = np.array(list(per.values()), dtype=float)
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(kn), np.full(len(kn), 1 / len(kn)), size=boot)
    r = (w @ kn[:, 0]) / np.maximum(w @ kn[:, 1], 1)
    return float(np.quantile(r, 1 - confidence))


def records_per_patient(cases: list[Case]) -> float:
    return len(cases) / len({c.patient for c in cases})


def auroc(cases: list[Case]) -> float | None:
    """Mann-Whitney AUROC with mid-ranks for ties; None without both classes."""
    n1 = sum(c.positive for c in cases)
    n0 = len(cases) - n1
    if not n1 or not n0:
        return None
    order = sorted(range(len(cases)), key=lambda i: cases[i].score)
    ranks = [0.0] * len(cases)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and cases[order[j + 1]].score == cases[order[i]].score:
            j += 1
        for m in range(i, j + 1):
            ranks[order[m]] = (i + j) / 2 + 1
        i = j + 1
    s = sum(r for r, c in zip(ranks, cases) if c.positive)
    return (s - n1 * (n1 + 1) / 2) / (n1 * n0)


@lru_cache(maxsize=None)
def zero_miss_minimum(limit: float, confidence: float = 0.95) -> int:
    """Fewest cases that can prove 'rate >= limit' at all, i.e. with no misses."""
    return samplesize.plan(limit, 1.0, "at_least", confidence).n_minimum


def p3(x: float | None) -> str:
    return "–" if x is None else f"{x:.3f}"


def approx_needed(limit: float, expected: float, confidence: float = 0.95, power: float = 0.8) -> int:
    """Normal-approximation cases needed to prove 'rate >= limit' when the true rate is `expected` (a quick hint;
    use the sample-size calculator for the plan)."""
    za, zb = NormalDist().inv_cdf(confidence), NormalDist().inv_cdf(power)
    n = ((za * math.sqrt(limit * (1 - limit)) + zb * math.sqrt(expected * (1 - expected))) / (expected - limit)) ** 2
    return max(zero_miss_minimum(limit, confidence), math.ceil(n))
