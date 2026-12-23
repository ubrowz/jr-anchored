"""JR Anchored sample-size calculator for performance claims on a proportion.

A claim such as "sensitivity is at least 0.90" or "at most 10 % of accepted masks fail" is proven when the
one-sided exact (Clopper-Pearson) confidence bound clears the limit. This module answers three questions:

  1. claim   - I tested n cases and k succeeded: what can I claim?
  2. prove   - How many independent cases do I need to prove a limit, if the true rate is what I expect?
  3. table   - The standard planning table of the JR Anchored guideline.

Only the Python standard library is used.

Command line:
    python -m jr_domain.samplesize claim --successes 85 --n 89
    python -m jr_domain.samplesize prove --at-least 0.90 --expected 0.95
    python -m jr_domain.samplesize prove --at-most 0.10 --expected 0.05 --power 0.9
    python -m jr_domain.samplesize table
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass

__all__ = ["binom_cdf", "lower_bound", "upper_bound", "max_failures", "chance_of_success", "plan", "Plan"]


# ---------------------------------------------------------------- binomial basics
def _log_pmf(i: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 0.0 if i == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if i == n else -math.inf
    return (math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * math.log(p) + (n - i) * math.log1p(-p))


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if k > n // 2:   # fewer terms through the complement
        return max(0.0, 1.0 - sum(math.exp(_log_pmf(i, n, p)) for i in range(k + 1, n + 1)))
    return min(1.0, sum(math.exp(_log_pmf(i, n, p)) for i in range(k + 1)))


def _solve(f, target: float) -> float:
    """Find p in [0, 1] with f(p) = target for f decreasing in p (bisection, 1e-12)."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > target:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return (lo + hi) / 2


def _check(k: int, n: int, confidence: float) -> None:
    if n < 1 or not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n and n >= 1, got k={k}, n={n}")
    if not 0.5 <= confidence < 1:
        raise ValueError(f"confidence must be in [0.5, 1), got {confidence}")


def lower_bound(k: int, n: int, confidence: float = 0.95) -> float:
    """One-sided Clopper-Pearson lower bound on a proportion after k successes in n."""
    _check(k, n, confidence)
    if k == 0:
        return 0.0
    alpha = 1 - confidence
    # lower bound p_L solves P(X >= k | p_L) = alpha, i.e. P(X <= k-1 | p_L) = 1 - alpha
    return _solve(lambda p: binom_cdf(k - 1, n, p), 1 - alpha)


def upper_bound(k: int, n: int, confidence: float = 0.95) -> float:
    """One-sided Clopper-Pearson upper bound on a proportion after k events in n."""
    _check(k, n, confidence)
    if k == n:
        return 1.0
    alpha = 1 - confidence
    return _solve(lambda p: binom_cdf(k, n, p), alpha)


def max_failures(n: int, limit: float, confidence: float = 0.95) -> int:
    """Largest number of failures in n cases that still proves 'failure rate <= limit'. -1 if none does."""
    best = -1
    for f in range(n + 1):
        if upper_bound(f, n, confidence) <= limit:
            best = f
        else:
            break
    return best


def chance_of_success(n: int, limit: float, expected: float, confidence: float = 0.95) -> float:
    """Probability that a study of n cases proves 'failure rate <= limit' when the true failure rate is `expected`."""
    f = max_failures(n, limit, confidence)
    return 0.0 if f < 0 else binom_cdf(f, n, expected)


# ---------------------------------------------------------------- planning
@dataclass
class Plan:
    kind: str            # "at_least" (e.g. sensitivity) or "at_most" (e.g. failure rate)
    limit: float         # the limit to prove, on the scale the user gave
    expected: float      # the expected true rate, same scale
    confidence: float
    power: float
    n_minimum: int       # smallest n that proves the limit if the observed rate equals the expected rate
    failures_at_minimum: int
    n_planned: int       # smallest n with at least `power` chance of proving the limit
    failures_allowed: int  # failures that may occur at n_planned and still prove the limit

    def lines(self) -> list[str]:
        what = "at least" if self.kind == "at_least" else "at most"
        fail = "misses" if self.kind == "at_least" else "failures"
        return [
            f"Claim: rate {what} {self.limit:g}, one-sided {self.confidence:.0%} confidence; expected true rate {self.expected:g}.",
            f"Minimum: {self.n_minimum} independent cases, of which at most {self.failures_at_minimum} {fail}. "
            f"This only just succeeds if the result equals the expectation.",
            f"Planned: {self.n_planned} independent cases give {self.power:.0%} probability of proving the claim; "
            f"at most {self.failures_allowed} {fail} allowed.",
        ]


def plan(limit: float, expected: float, kind: str = "at_most", confidence: float = 0.95,
         power: float = 0.8, n_max: int = 100_000) -> Plan:
    """Sample size to prove a limit.

    kind="at_least": prove a success rate >= limit (sensitivity, specificity, accuracy).
    kind="at_most":  prove a failure rate <= limit (failures among accepted cases).
    `expected` is the true rate you expect, on the same scale as `limit`.
    """
    if kind not in ("at_least", "at_most"):
        raise ValueError("kind must be 'at_least' or 'at_most'")
    lim_f, exp_f = (1 - limit, 1 - expected) if kind == "at_least" else (limit, expected)
    if not 0 < lim_f < 1:
        raise ValueError("the limit must be strictly between 0 and 1")
    if not 0 <= exp_f < lim_f:
        raise ValueError("the expected rate must be better than the limit, otherwise no sample size proves it")
    n_min = None
    for n in range(1, n_max + 1):
        f = round(exp_f * n)
        if upper_bound(f, n, confidence) <= lim_f:
            n_min, f_min = n, f
            break
    if n_min is None:
        raise ValueError(f"no n up to {n_max} proves this limit")
    # chance of success is not monotone in n (saw-tooth); take the first n from which it stays >= power
    # (window: the next max(10, n/10) sample sizes must also reach it, so one extra case cannot break the plan)
    n_plan = None
    n = n_min
    while n <= n_max:
        if chance_of_success(n, lim_f, exp_f, confidence) >= power:
            window = max(10, n // 10)
            if all(chance_of_success(m, lim_f, exp_f, confidence) >= power for m in range(n + 1, n + window + 1)):
                n_plan = n
                break
        n += 1
    if n_plan is None:
        raise ValueError(f"no n up to {n_max} reaches power {power}")
    return Plan(kind, limit, expected, confidence, power, n_min, f_min, n_plan, max_failures(n_plan, lim_f, confidence))


def claim_lines(successes: int, n: int, confidence: float = 0.95) -> list[str]:
    lo, hi = lower_bound(successes, n, confidence), upper_bound(successes, n, confidence)
    return [
        f"{successes} of {n} = {successes / n:.3f}.",
        f"With {confidence:.0%} confidence the true rate is at least {lo:.3f} (one-sided lower bound)",
        f"and at most {hi:.3f} (one-sided upper bound).",
        f"So you can claim: success rate >= {math.floor(lo * 1000) / 1000:.3f}, or failure rate <= {math.ceil((1 - lo) * 1000) / 1000:.3f}.",
    ]


STANDARD_TABLE = [(0.10, 0.00), (0.10, 0.02), (0.10, 0.05), (0.10, 0.07), (0.05, 0.00), (0.05, 0.02)]


def table_lines(confidence: float = 0.95, power: float = 0.8) -> list[str]:
    out = [f"| Limit to prove | Expected failure rate | Minimum cases | Failures allowed | Cases for {power:.0%} chance |",
           "| --- | --- | --- | --- | --- |"]
    for lim, exp in STANDARD_TABLE:
        p = plan(lim, exp, "at_most", confidence, power)
        out.append(f"| {lim:.0%} | {exp:.0%} | {p.n_minimum} | {p.failures_at_minimum} | {p.n_planned} |")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m jr_domain.samplesize", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("claim", help="what can I claim from k successes in n cases?")
    c.add_argument("--successes", type=int, required=True)
    c.add_argument("--n", type=int, required=True)
    c.add_argument("--confidence", type=float, default=0.95)
    p = sub.add_parser("prove", help="how many cases do I need?")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--at-least", type=float, help="prove a success rate of at least this (e.g. sensitivity 0.90)")
    g.add_argument("--at-most", type=float, help="prove a failure rate of at most this (e.g. 0.10)")
    p.add_argument("--expected", type=float, required=True, help="the true rate you expect, same scale")
    p.add_argument("--confidence", type=float, default=0.95)
    p.add_argument("--power", type=float, default=0.8, help="wanted chance that the study succeeds")
    t = sub.add_parser("table", help="print the standard planning table")
    t.add_argument("--confidence", type=float, default=0.95)
    t.add_argument("--power", type=float, default=0.8)
    a = ap.parse_args(argv)
    if a.cmd == "claim":
        print("\n".join(claim_lines(a.successes, a.n, a.confidence)))
    elif a.cmd == "prove":
        kind, lim = ("at_least", a.at_least) if a.at_least is not None else ("at_most", a.at_most)
        print("\n".join(plan(lim, a.expected, kind, a.confidence, a.power).lines()))
    else:
        print("\n".join(table_lines(a.confidence, a.power)))


if __name__ == "__main__":
    main()
