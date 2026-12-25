"""
Known answers for the OQ (docs/RELEASE_QUALITY.md, check 1).

Calculates the expected results of the scripts in Python with SciPy, without
using the scripts or R, and writes them to known_answers.json next to this
file. The OQ (check_known_answers in oq/shared/known_answers.py) compares the
output of every script with that file. This program is not part of the OQ: run
it only to add or change a case, and review the difference in the JSON.

    ~/.venvs/<PROJECT_ID>/bin/python oq/shared/known_answers/reference.py

Published values are checked first (see "published" below), so a wrong
reference calculation stops here.
"""

import csv
import json
import math
import os

import numpy as np
from scipy import stats as st
from scipy.integrate import quad
from scipy.optimize import brentq, minimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
KA = "oq/shared/known_answers/"
CLIN = "repos/clinical/oq/data/"
CASES = {}
q = st.norm.ppf


def case(script, args, *checks):
    """checks: (label, values, tolerance): the numbers printed after the label;
    or a text that must be in the output."""
    out = []
    for c in checks:
        if isinstance(c, str):
            out.append(c)
        else:
            v = [float(x) for x in np.atleast_1d(c[1])]
            assert all(map(math.isfinite, v)), (script, c)
            out.append([c[0], [round(x, 10) for x in v], c[2]])
    CASES.setdefault(script, []).append({"args": [str(a) for a in args], "checks": out})


def down(v):
    """Demonstrated values are printed rounded down to 4 decimals"""
    return math.floor(v * 1e4) / 1e4


def table(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
    return {k: np.array([r[k] for r in rows]) for k in rows[0]}


def write(name, **cols):
    keys = list(cols)
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(",".join(keys) + "\n")
        for row in zip(*cols.values()):
            fh.write(",".join(str(x) for x in row) + "\n")
    return KA + name


def published(name, got, expected, tol):
    assert abs(got - expected) <= tol, f"{name}: calculated {got}, published {expected}"


# --- Core: tolerance factors -------------------------------------------------
def k1(n, p, c):
    return st.nct.ppf(c, n - 1, q(p) * math.sqrt(n)) / math.sqrt(n)


def k2(n, p, c):
    def r(x):
        return brentq(lambda y: st.norm.cdf(x + y) - st.norm.cdf(x - y) - p, 0, 40)

    def g(k):
        return 2 * quad(lambda x: st.chi2.sf((n - 1) * r(x) ** 2 / k ** 2, n - 1)
                        * st.norm.pdf(x, scale=1 / math.sqrt(n)),
                        0, 6 / math.sqrt(n), epsabs=1e-9)[0] - c
    return brentq(g, .005, 400, xtol=1e-7)


published("one-sided k, n 10, 95/95 (Natrella)", k1(10, .95, .95), 2.911, .001)
published("two-sided k, n 10, 95/95 (ISO 16269-6)", k2(10, .95, .95), 3.393, .001)


def sym(n, mean=20, sd=2):
    """Symmetric data with exactly this mean and SD: no transformation applied"""
    x = q((np.arange(1, n + 1) - .375) / (n + .25))
    return mean + sd * x / x.std(ddof=1)


for n, two, d in ((10, 0, 3), (15, 1, 3.0), (30, 1, 2.7)):
    f = write(f"normal_n{n}.csv", id=range(1, n + 1), value=sym(n))
    K = k2 if two else k1
    lim = [20 - 2 * d, 20 + 2 * d if two else "-"]
    case("jrc_verify_attr.R", [.95, .95, f, "value", *lim], ("K-factor[^:]*:", K(n, .95, .95), 6e-4))
    m = 2
    while K(m, .95, .95) > d:
        m += 1
    case("jrc_ss_attr.R", [.95, .95, f, "value", *lim],
         ("required sample size for verification:", m, 0))
    pa = brentq(lambda p: K(n, p, .95) - d, .3, 1 - 1e-7)
    case("jrc_ss_attr_ci.R", [.95, f, "value", *lim],
         ("proportion achieved at [0-9.]+ confidence:", down(pa), 0))
    for N, verdict in ((m, "PASS"), (m - 1, "FAIL")):
        case("jrc_ss_attr_check.R", [.95, .95, f, "value", *lim, N],
             ("k-factor from pilot sample:", d, 6e-5),
             (r"k-factor required for N = \d+ :", K(N, .95, .95), 6e-4), verdict + ":")


# --- Core: pass/fail data ----------------------------------------------------
def n_binom(p, c, f):
    n = f + 1
    while st.binom.cdf(f, n, 1 - p) > 1 - c + 1e-12:
        n += 1
    return n


published("95/95, 0 failures", n_binom(.95, .95, 0), 59, 0)
published("95/95, 1 failure", n_binom(.95, .95, 1), 93, 0)
for p, c in ((.95, .95), (.99, .95), (.9, .9), (.995, .99), (.8, .95)):
    case("jrc_ss_discrete.R", [p, c],
         *[(rf"f = +{k} +n =", n_binom(p, c, k), 0) for k in (0, 1, 2, 5, 10)])
for c, n, k in ((.95, 30, 1), (.95, 59, 0), (.9, 125, 3), (.99, 20, 5)):
    case("jrc_ss_discrete_ci.R", [c, n, k],
         ("proportion achieved:", down(st.beta.ppf(1 - c, n - k, k + 1)), 0))
for n, k in ((125, 2), (93, 1), (92, 1), (59, 0), (58, 0)):
    u = st.beta.ppf(.95, k + 1, n - k)
    case("jrc_verify_discrete.R", [n, k, .95, .95], ("CI bound:", 100 * u, .006),
         "VERIFICATION PASSED" if u <= .05 else "VERIFICATION FAILED")
for r, c, b, a in ((.9, .95, 2, 1), (.9, .95, 2, 2), (.99, .9, 1.5, 1.5)):
    case("jrc_ss_fatigue.R", [r, c, b, a],
         *[(rf"f = {k} +n =", n_binom(r ** (a ** b), c, k), 0) for k in range(4)])


# --- Core: t-test sample sizes -----------------------------------------------
def power_t(n, d, conf, two):
    nc = d * math.sqrt(n)
    if two:
        t = st.t.ppf((1 + conf) / 2, n - 1)
        return st.nct.sf(t, n - 1, nc) + st.nct.cdf(-t, n - 1, nc)
    return st.nct.sf(st.t.ppf(conf, n - 1), n - 1, nc)


def power_tost(n, d, conf):
    t = st.t.ppf(conf, n - 1)
    top = d * math.sqrt(n) / t
    return quad(lambda s: (2 * st.norm.cdf(d * math.sqrt(n) - t * s) - 1)
                * st.chi2.pdf((n - 1) * s * s, n - 1) * 2 * (n - 1) * s, 0, top,
                epsabs=1e-10, limit=300, points=[min(1, top / 2)])[0]


def smallest(f, target):
    n = 2
    while f(n) < target:
        n += 1
    return n


published("paired t, d 0.5, alpha 0.05, power 0.80 (Cohen; G*Power)",
          smallest(lambda n: power_t(n, .5, .95, True), .8), 34, 0)
LV = (.9, .95, .99)
for d in (.5, 1, 2):
    for sides in (1, 2):
        t = [[smallest(lambda n: power_t(n, d, c, sides == 2), p) for c in LV] for p in LV]
        rows = [(rf"p = {p:.2f}", t[i], 0) for i, p in enumerate(LV)]
        case("jrc_ss_paired.R", [d, 1, sides], *rows, ("common choice\\): N >=", t[1][1], 0))
        case("jrc_ss_sigma.R", [d, 1, 2 if sides == 2 else "-"], *rows)
        e = t if sides == 1 else [[smallest(lambda n: power_tost(n, d, c), p) for c in LV] for p in LV]
        case("jrc_ss_equivalence.R", [d, 1, sides],
             *[(rf"p = {p:.2f}", e[i], 0) for i, p in enumerate(LV)],
             ("at 95/95 requires N >=", t[1][1], 0))


# --- Core: Weibull with censoring (own likelihood) ----------------------------
def weibull(path, args):
    x = table(path)
    t, s = np.log(x[args[0]].astype(float)), x[args[1]].astype(float)

    def nll(th):
        z = (t - th[0]) / math.exp(th[1])
        return -np.sum(s * (z - th[1]) - np.exp(z))
    th = minimize(nll, [t.mean() + .3, -.5], method="Nelder-Mead",
                  options=dict(xatol=1e-11, fatol=1e-13, maxiter=9999)).x
    h = 1e-4
    E = np.eye(2) * h
    H = np.array([[(nll(th + a + b) - nll(th + a - b) - nll(th - a + b) + nll(th - a - b)) / 4 / h / h
                   for b in E] for a in E])
    V, sig, z = np.linalg.inv(H), math.exp(th[1]), q(.975)
    seb = math.sqrt(V[1, 1])
    checks = [("\n +beta \\(β\\)", [1 / sig, math.exp(-z * seb) / sig, math.exp(z * seb) / sig], 6e-4),
              ("\n +eta \\(η\\)", math.exp(th[0]) * np.exp(np.array([0, -1, 1]) * z * math.sqrt(V[0, 0])), .02)]
    for b in (1, 10, 50):
        g = np.array([1, sig * math.log(-math.log(1 - b / 100))])
        m, se = th[0] + g[1], math.sqrt(g @ V @ g)
        checks.append((f"\n +B{b} ", np.exp([m, m - z * se, m + z * se]), .02))
    case("jrc_weibull.R", [path, *args], *checks)


rng = np.random.default_rng(2026)
weibull("oq/data/weibull_n20_seed42.csv", ["cycles", "status"])
t = np.round(1000 * rng.weibull(.6, 30), 2)
weibull(write("weibull_beta06.csv", id=range(1, 31), cycles=np.minimum(t, 1500),
              status=(t < 1500).astype(int)), ["cycles", "status"])

# --- Core: descriptive, normality, Grubbs, Bland-Altman, capability ----------
n = 40
x = np.round(rng.normal(10, 1, n), 4)
y = np.round(.5 + 1.02 * x + rng.normal(0, .3, n), 4)
w = np.round(rng.lognormal(1, .5, n), 4)
ids = range(1, n + 1)
FX, FY, FW = (write(f, id=ids, value=v) for f, v in (("x.csv", x), ("y.csv", y), ("lognormal.csv", w)))
FXY = write("xy.csv", x=x, y=y)
tq = st.t.ppf(.975, n - 1)
case("jrc_descriptive.R", [FW, "value"],
     *[(a, b, 1.1e-4) for a, b in (("mean:", w.mean()), ("median:", np.median(w)), ("SD:", w.std(ddof=1)),
       ("skewness:", st.skew(w) * ((n - 1) / n) ** 1.5), ("kurtosis:", (st.kurtosis(w) + 3) * (1 - 1 / n) ** 2 - 3),
       ("5th:", np.percentile(w, 5)), ("95th:", np.percentile(w, 95)),
       ("lower:", w.mean() - tq * w.std(ddof=1) / n ** .5))])
for f, v in ((FX, x), (FW, w)):
    z = np.sort((v - v.mean()) / v.std(ddof=1))
    A = -n - np.mean((2 * np.arange(1, n + 1) - 1) * (st.norm.logcdf(z) + st.norm.logsf(z[::-1])))
    case("jrc_normality.R", [f, "value"], ("W statistic:", st.shapiro(v)[0], 6e-5), ("A statistic:", A, 6e-5))
xo = x.copy()
xo[7], xo[20] = 16, 15.2
FO = write("outliers.csv", id=ids, value=xo)
v, checks = xo.copy(), []
for i in (1, 2, 3):
    m = len(v)
    j = np.argmax(np.abs(v - v.mean()))
    g = abs(v[j] - v.mean()) / v.std(ddof=1)
    p = min(1, 2 * m * st.t.sf(math.sqrt(m * (m - 2) * g * g / ((m - 1) ** 2 - m * g * g)), m - 2))
    checks.append((rf"\n +{i} +\d+ +[\d.]+", p, 6e-5))
    v = np.delete(v, j)
case("jrc_outliers.R", [FO, "value"], *checks)
d = y - x
s, m = d.std(ddof=1), d.mean()
L = q(.975)
h = tq * s * math.sqrt(3 / n)   # Bland & Altman 1986, SE of a limit = sqrt(3 s^2 / n)
case("jrc_bland_altman.R", [FX, "value", FY, "value"],
     ("  bias", [m, m - tq * s / n ** .5, m + tq * s / n ** .5], 1.1e-4),
     *[(k, [c, c - h, c + h], 1.1e-4) for k, c in (("upper LoA", m + L * s), ("lower LoA", m - L * s))])
s, m = x.std(ddof=1), x.mean()
cp, ck = 7 / 6 / s, min(m - 7, 14 - m) / 3 / s
h = L * math.sqrt(1 / 9 / n + ck * ck / 2 / (n - 1))
case("jrc_capability.R", [FX, "value", 7, 14],
     ("CI on sigma:", s * np.sqrt((n - 1) / st.chi2.ppf([.975, .025], n - 1)), 1.1e-4),
     ("Cp/Pp", [cp, *cp * np.sqrt(st.chi2.ppf([.025, .975], n - 1) / (n - 1))], 1.1e-4),
     ("Cpk/Ppk", [ck, ck - h, ck + h], 2e-4))
for g, p in ((10, "process"), (25, "tolerance")):
    tot = .5 if p == "process" else 1
    parts = tot * math.sqrt(1 - (g / 100) ** 2)
    case("jrc_msa_grr_design.R", [g, p, .5 if p == "process" else 6],
         ("sigma_gauge \\(target\\):", tot * g / 100, 6e-6), ("sigma_parts:", parts, 6e-6),
         ("ndc \\(distinct categories\\):", int(1.41 * parts / (tot * g / 100)), 0))


# --- Core: DoE analysis of a full 2^3 design with centre points ---------------
def doe(path, resp, factors):
    r = table(path)
    fac = r["is_centre"] == "FALSE"
    y = r[resp].astype(float)[fac]
    X = [r[f].astype(float)[fac] for f in factors]
    X = [np.sign(c - c.mean()) for c in X]
    eff = {f: c for f, c in zip(factors, X)}
    eff.update({f"{a}:{b}": eff[a] * eff[b] for i, a in enumerate(factors) for b in factors[i + 1:]})
    ss = {k: (c @ y) ** 2 / len(y) for k, c in eff.items()}
    c = r[resp].astype(float)[~fac]
    pure = ((c - c.mean()) ** 2).sum() if len(c) else 0.0   # repeated centre points
    df = len(y) - 1 - len(ss) + max(len(c) - 1, 0)
    ms = (((y - y.mean()) ** 2).sum() - sum(ss.values()) + pure) / df
    out = [(rf"<td[^>]*>{k}</td>", [v, 1, v, v / ms, st.f.sf(v / ms, 1, df)], 6e-5) for k, v in ss.items()]
    out = [(a, b[:4], c) for a, b, c in out]
    if len(c):
        sc = len(y) * len(c) * (y.mean() - c.mean()) ** 2 / (len(y) + len(c))
        out.append(("Curvature: +(?:not )?significant \\(p =", st.f.sf(sc / ms, 1, df), 6e-5))
    case("jrc_doe_analyse.R", [path, "OUT"], *out)


doe("oq/data/doe_results_full2_3f_cp.csv", "SealStrength_N", ["Temperature", "Pressure", "DwellTime"])
doe("oq/data/doe_results_montgomery_2p4_cp.csv", "Rate", ["A", "B", "C", "D"])


# --- Reliability demonstration -------------------------------------------------
for r, c, b, a in ((.95, .9, 2, 1), (.9, .95, 1.5, 2), (.99, .9, 3, 1.5)):
    case("jrc_rdt_plan.R", ["--reliability", r, "--confidence", c, "--target_life", 1000,
                            "--beta", b, "--accel_factor", a],
         *[(rf"k = {j} +n =", math.ceil(st.chi2.ppf(c, 2 * j + 2) / (2 * -math.log(r) * a ** b) - 1e-9), 0)
           for j in range(3)])
for name, r, c, b, tm, sts in (("rdt_no_failure.csv", .95, .9, 2, [1000.] * 45, [0] * 45),
                               ("rdt_one_failure.csv", .95, .9, 2, [1400.] * 24 + [700.], [0] * 24 + [1])):
    f = write(name, unit_id=range(1, len(tm) + 1), time=tm, status=sts)
    k = sum(sts)
    rb = 1 - st.beta.ppf(c, k + 1, len(tm) - k)
    rw = math.exp(-1000 ** b * st.chi2.ppf(c, 2 * k + 2) / 2 / sum(v ** b for v in tm))
    case("jrc_rdt_verify.R", [f, "--reliability", r, "--confidence", c, "--target_life", 1000, "--beta", b],
         ("Demonstrated R lower bound: R_lower =", down(rb), 0), ("Demonstrated R at 1000:", down(rw), 0),
         "Overall Verdict: " + ("PASS" if rw >= r else "FAIL"))


# --- Acceptance sampling -------------------------------------------------------
def pa(n, c, p, N):
    return st.hypergeom.cdf(c, N, round(N * p), n) if n / N > .1 else st.binom.cdf(c, n, p)


def single(N, a, r, al, be):
    for n in range(2, 500):
        for c in range(n + 1):
            if 1 - pa(n, c, a, N) <= al:
                if pa(n, c, r, N) <= be:
                    return n, c
                break


for N, a, r, al, be in ((500, .01, .1, .05, .1), (5000, .01, .05, .05, .1), (1000, .004, .065, .05, .1),
                        (5000, .01, .06, .01, .05)):
    n1, c1 = single(N, a, r, al, be)
    case("jrc_as_attributes.R", [N, a, r, "--alpha", al, "--beta", be],
         ("Sample size \\(n\\):", n1, 0), ("Acceptance number \\(c\\):", c1, 0),
         ("risk \\(α\\):", 1 - pa(n1, c1, a, N), 6e-5), ("risk +\\(β\\):", pa(n1, c1, r, N), 6e-5))
case("jrc_as_oc_curve.R", [80, 2, "--lot-size", 500, "--aql", .01, "--rql", .08],
     *[(rf"\n +{p:.3f} ", pa(80, 2, p, 500), 6e-5) for p in (.01, .02, .05, .08, .1)])
case("jrc_as_oc_curve.R", [50, 1], *[(rf"\n +{p:.3f} ", st.binom.cdf(1, 50, p), 6e-5) for p in (.01, .05, .1)])


def pa1(n, k, p):
    return st.nct.sf(k * math.sqrt(n), n - 1, q(1 - p) * math.sqrt(n))


def pa2(n, k, lo, hi):
    """Integral over the density of s (the script integrates over its quantiles)"""
    zl, zu = -q(lo), -q(hi)
    top = min((zl + zu) / 2 / k, 1 + 9 / math.sqrt(n - 1))
    s = np.linspace(0, top, 4001)
    f = (np.clip(st.norm.cdf(math.sqrt(n) * (zu - k * s)) - st.norm.cdf(math.sqrt(n) * (k * s - zl)), 0, 1)
         * st.chi2.pdf((n - 1) * s * s, n - 1) * 2 * (n - 1) * s)
    return (s[1] - s[0]) / 3 * (f[0] + f[-1] + 4 * f[1:-1:2].sum() + 2 * f[2:-1:2].sum())


W = (1e-12, .003, .03, .1, .25, .5)
for N, a, r, al, be, sides in ((500, .01, .1, .05, .1, 1), (5000, .0065, .04, .05, .1, 1),
                               (500, .01, .1, .05, .1, 2), (500, .1, .35, .1, .1, 2), (5000, .0065, .04, .05, .05, 2)):
    n = 3
    while True:
        k = st.nct.ppf(al, n - 1, q(1 - a) * math.sqrt(n)) / math.sqrt(n)
        if pa1(n, k, r) <= be:
            if sides == 1:
                A, B = 1 - pa1(n, k, a), pa1(n, k, r)
                break
            low = lambda kk: min(pa2(n, kk, a * v, a * (1 - v)) for v in W)
            if low(k) < 1 - al - 1e-6:
                k = brentq(lambda kk: low(kk) - 1 + al, k - .5, k)
            A, B = 1 - low(k), max(pa2(n, k, r * v, r * (1 - v)) for v in W)
            if B <= be:
                break
        n += 1
    if sides == 2:   # third way: simulation
        g, M = np.random.default_rng(1), 400000
        xb, sd = g.standard_normal(M) / math.sqrt(n), np.sqrt(g.chisquare(n - 1, M) / (n - 1))
        sim = lambda p, v: np.mean((xb - q(p * v) >= k * sd) & (-q(p * (1 - v)) - xb >= k * sd))
        published("simulated alpha", max(1 - sim(a, v) for v in W), A, .003)
        published("simulated beta", max(sim(r, v) for v in W), B, .003)
    case("jrc_as_variables.R", [N, a, r, "--alpha", al, "--beta", be, "--sides", sides],
         ("Sample size \\(n\\):", n, 0), ("constant \\(k\\):", k, 1.5e-4),
         ("Achieved producer's risk \\(α\\):", A, 1.5e-4), ("Achieved consumer's risk +\\(β\\):", B, 1.5e-4))
ql, qu = (x.mean() - 7.5) / x.std(ddof=1), (12.5 - x.mean()) / x.std(ddof=1)
case("jrc_as_evaluate.R", [FX, "--type", "variables", "--k", 1.8, "--lsl", 7.5, "--usl", 12.5],
     (r"Q_L = [^/]*/ [\d.]+ =", ql, 6e-4), (r"Q_U = [^/]*/ [\d.]+ =", qu, 6e-4),
     "Verdict: " + ("ACCEPT" if min(ql, qu) >= 1.8 else "REJECT"))

# --- Capability module -----------------------------------------------------------
sw = np.abs(np.diff(x)).mean() / 1.128
cw = min(m - 7, 14 - m) / 3 / sw
idx = [("within, MR/d2\\):", sw, 2e-4), ("\n +Cp:", 7 / 6 / sw, 2e-4), ("Cpk:", cw, 2e-4),
       ("\n +Pp:", cp, 2e-4), ("Ppk:", ck, 2e-4)]
case("jrc_cap_normal.R", [FX, "value", 7, 14], *idx,
     ("PPM out-of-spec:", 1e6 * (st.norm.cdf((7 - m) / sw) + st.norm.sf((14 - m) / sw)), .6),
     ("Cpm \\(Taguchi\\):", 7 / 6 / math.sqrt(s * s + (m - 10.5) ** 2), 6e-5))
case("jrc_cap_sixpack.R", [FX, "value", 7, 14], *[(a, b, 2e-4) for a, b, _ in idx[2:]])
lg = np.log(w)
P = np.exp(lg.mean() + lg.std() * np.array([-1, 0, 1]) * q(.99865))
b, _, sc = st.weibull_min.fit(w, floc=0)
PW = st.weibull_min.ppf([.00135, .5, .99865], b, scale=sc)
for dist, PP, tol in (("lognormal", P, 1e-3), ("weibull", PW, 3e-3)):
    case("jrc_cap_nonnormal.R", [FW, "value", .1, 15, "--dist", dist],
         ("low tail\\):", PP[0], tol), ("\\(median\\):", PP[1], tol), ("high tail\\):", PP[2], tol),
         ("Ppk \\(percentile\\):", min((15 - PP[1]) / (PP[2] - PP[1]), (PP[1] - .1) / (PP[1] - PP[0])), 1e-3))

# --- Correlation -------------------------------------------------------------------
n = 40
for conf in (.95, .9):
    z, tc = q((1 + conf) / 2), st.t.ppf((1 + conf) / 2, n - 2)
    a = [FXY, "--conf", conf]
    r = st.pearsonr(x, y)[0]
    case("jrc_corr_pearson.R", a, ("Pearson r:", r, 6e-5),
         ("% CI:", np.tanh(np.arctanh(r) + np.array([-1, 1]) * z / math.sqrt(n - 3)), 6e-5))
    f = st.linregress(x, y)
    e = np.array([0, -1, 1]) * tc
    case("jrc_corr_regression.R", a, ("Slope +\\(b1\\):", f.slope + e * f.stderr, 6e-5),
         ("Intercept \\(b0\\):", f.intercept + e * f.intercept_stderr, 6e-5), ("R-squared:", f.rvalue ** 2, 6e-5))
    S = np.sort([(y[j] - y[i]) / (x[j] - x[i]) for i in range(n) for j in range(i + 1, n) if x[i] != x[j]])
    K, M = int((S < -1).sum()), len(S)
    M1 = round((M - z * math.sqrt(n * (n - 1) * (2 * n + 5) / 18)) / 2)
    B = S[M // 2 + K] if M % 2 else (S[M // 2 - 1 + K] + S[M // 2 + K]) / 2
    lo, hi = S[M1 - 1 + K], S[M - M1 + K]
    case("jrc_corr_passing_bablok.R", a, ("Slope[^:]*:", [B, lo, hi], 1.1e-4),
         ("Intercept[^:]*:", [np.median(y - v * x) for v in (B, hi, lo)], 1.1e-4))
case("jrc_corr_spearman.R", [FXY], ("rho:", st.spearmanr(x, y)[0], 6e-5))

# --- MSA ------------------------------------------------------------------------------
p, o, r = 10, 3, 3
Y = np.round(10 + rng.normal(0, 1, (p, 1, 1)) + rng.normal(0, .3, (1, o, 1)) + rng.normal(0, .25, (p, o, 1))
             + rng.normal(0, .2, (p, o, r)), 4)
I = [(i, j, k) for i in range(p) for j in range(o) for k in range(r)]
f = write("gauge_rr.csv", part=[i + 1 for i, _, _ in I], operator=["ABC"[j] for _, j, _ in I], value=[Y[t] for t in I])
M, cp_, co, c = Y.mean(), Y.mean((1, 2)), Y.mean((0, 2)), Y.mean(2)
MP = o * r * ((cp_ - M) ** 2).sum() / (p - 1)
MO = p * r * ((co - M) ** 2).sum() / (o - 1)
MI = r * ((c - cp_[:, None] - co[None] + M) ** 2).sum() / (p - 1) / (o - 1)
ME = ((Y - c[:, :, None]) ** 2).sum() / p / o / (r - 1)
assert st.f.sf(MI / ME, 18, 60) < .05   # interaction stays in the model
vi, vo, vp = max(0, (MI - ME) / r), max(0, (MO - MI) / p / r), max(0, (MP - MI) / o / r)
G = ME + vi + vo
case("jrc_msa_gauge_rr.R", [f], ("Repeatability \\(EV\\)", ME, 2e-6), ("Reproducibility \\(AV\\)", vo + vi, 2e-6),
     ("\n +Gauge R&R +(?=\\d)", G, 2e-6), ("\n +Part-to-Part", vp, 2e-6),
     ("\\(ndc\\):", math.floor(1.41 * math.sqrt(vp / G)), 0))
Y = np.round(10 + rng.normal(0, .4, (3, 1, 1)) + rng.normal(0, 1, (3, 6, 1)) + rng.normal(0, .2, (3, 6, 2)), 4)
I = [(i, j, k) for i in range(3) for j in range(6) for k in range(2)]
f = write("nested_grr.csv", operator=["ABC"[i] for i, _, _ in I], part=[j + 1 for _, j, _ in I],
          replicate=[k + 1 for *_, k in I], value=[Y[t] for t in I])
mo, mp = Y.mean((1, 2)), Y.mean(2)
NO, NP = 12 * ((mo - Y.mean()) ** 2).sum() / 2, 2 * ((mp - mo[:, None]) ** 2).sum() / 15
NE = ((Y - mp[:, :, None]) ** 2).sum() / 18
case("jrc_msa_nested_grr.R", [f], ("Repeatability \\(EV\\)", NE, 2e-6),
     ("Reproducibility \\(AV\\)", max(0, (NO - NP) / 12), 2e-6),
     ("Part-to-Part \\(nested\\)", max(0, (NP - NE) / 2), 2e-6))
rf = np.repeat([2., 4, 6, 8, 10], 8)
v = np.round(rf + .02 + .004 * rf + rng.normal(0, .03, 40), 4)
f = write("linearity.csv", part=np.repeat([1, 2, 3, 4, 5], 8), reference=rf, value=v)
b, g = v - rf, st.linregress(rf, v - rf)
h = st.t.ppf(.975, 39) * b.std(ddof=1) / 40 ** .5
case("jrc_msa_linearity_bias.R", [f], ("Slope \\(linearity\\):", g.slope, 2e-5), ("Intercept:", g.intercept, 2e-5),
     ("Average bias:", [b.mean(), b.mean() - h, b.mean() + h], 1.1e-5))
k, app, tr = 15, 3, 2
R = np.array([rng.random((app, tr)) < (.9 if i % 2 else .1) for i in range(k)])
RATED = R
I = [(i, j, t) for i in range(k) for j in range(app) for t in range(tr)]
f = write("attribute.csv", part=[i + 1 for i, _, _ in I], appraiser=["ABC"[j] for _, j, _ in I],
          trial=[t + 1 for *_, t in I], rating=["PASS" if R[t] else "FAIL" for t in I])


def fleiss(z):
    m, c1 = z.shape[1], z.sum(1)
    P, u = (c1 ** 2 + (m - c1) ** 2 - m) / m / (m - 1), z.mean()
    return (P.mean() - u * u - (1 - u) ** 2) / (1 - u * u - (1 - u) ** 2)


def cohen(a, b):
    e = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return ((a == b).mean() - e) / (1 - e)


case("jrc_msa_attribute.R", [f], ("Kappa \\(all trials\\):", fleiss(R.reshape(k, -1)), 6e-5),
     *[(rf"\n +{'ABC'[j]} +[\d.]+%", cohen(R[:, j, 0], R[:, j, 1]), 6e-5) for j in range(app)])
v = np.round(rng.normal(10.01, .02, 25), 4)
f, s1 = write("type1.csv", id=range(1, 26), value=v), v.std(ddof=1)
b = v.mean() - 10
case("jrc_msa_type1.R", [f, "--reference", 10, "--tolerance", 1], ("Cg:", .2 / 6 / s1, 6e-4),
     ("Cgk:", (.1 - abs(b)) / 3 / s1, 6e-4), ("\n +t =", b / s1 * 5, 6e-4), ("%Var[^:]*:", 600 * s1, 6e-3))


# --- SPC --------------------------------------------------------------------------------
def nelson(x, cl, s):
    z, f = (x - cl) / s, set()
    for i in range(len(z)):
        w = lambda k: z[i - k + 1:i + 1] if i >= k - 1 else None
        d = lambda k: np.diff(x[i - k + 1:i + 1]) if i >= k - 1 else None
        if abs(z[i]) > 3:
            f.add(1)
        if i >= 8 and abs(np.sign(w(9)).sum()) == 9:
            f.add(2)
        if i >= 5 and (min(d(6)) > 0 or max(d(6)) < 0):
            f.add(3)
        if i >= 13 and all(np.sign(d(14))[1:] == -np.sign(d(14))[:-1]) and all(d(14) != 0):
            f.add(4)
        if i >= 2 and max((w(3) > 2).sum(), (w(3) < -2).sum()) >= 2:
            f.add(5)
        if i >= 4 and max((w(5) > 1).sum(), (w(5) < -1).sum()) >= 4:
            f.add(6)
        if i >= 14 and max(abs(w(15))) < 1:
            f.add(7)
        if i >= 7 and min(abs(w(8))) > 1 and w(8).min() < 0 < w(8).max():
            f.add(8)
    return sorted(f)


seen = set()
for i, v in enumerate((rng.normal(0, 1, 40), rng.normal(0, 1, 40) + 2 * (np.arange(40) > 24),
                       np.cumsum(rng.normal(.4, .4, 40)), np.tile([1., -1.], 20) + rng.normal(0, .2, 40),
                       np.r_[rng.normal(0, .2, 20), rng.normal(0, 2, 20)],
                       np.tile([1.6, 1.4, 1.5, 1.7, -1.6, -1.4, -1.5, -1.7], 5) + rng.normal(0, .05, 40))):
    v = np.round(v, 3)
    mr = np.abs(np.diff(v)).mean()
    s1 = mr / 1.128
    rules = nelson(v, v.mean(), s1)
    seen |= set(rules)
    f = write(f"imr{i}.csv", id=range(1, 41), value=v)
    case("jrc_spc_imr.R", [f], ("\n +UCL:", v.mean() + 3 * s1, 1.1e-6), ("\n +LCL:", v.mean() - 3 * s1, 1.1e-6),
         ("UCL_MR:", 3.267 * mr, 1.1e-6), "RULES " + ",".join(map(str, rules)))
assert seen == set(range(1, 9)), seen   # every rule is triggered by at least one series
Y = np.round(rng.normal(50, 1, (20, 6)), 3)
f = write("subgroups.csv", subgroup=np.repeat(range(1, 21), 6), value=Y.ravel())
rb, sb, g = np.ptp(Y, axis=1).mean(), Y.std(axis=1, ddof=1).mean(), Y.mean()
c4 = math.sqrt(2 / 5) * math.gamma(3) / math.gamma(2.5)
published("c4, n 6", c4, .9515, 5e-5)
case("jrc_spc_xbar_r.R", [f], ("\n +UCL:", g + .483 * rb, 1.1e-6), ("UCL_R:", 2.004 * rb, 1.1e-6))
B4 = 1 + 3 * math.sqrt(1 - c4 * c4) / c4
published("B4, n 6", B4, 1.970, 5e-4)
case("jrc_spc_xbar_s.R", [f], ("\n +UCL:", g + 3 * sb / c4 / 6 ** .5, 6e-4), ("S Chart -[^U]*UCL:", B4 * sb, 6e-6))
nv, dv = [50, 80, 120, 60, 100, 90, 75, 110, 50, 130], [2, 5, 6, 1, 4, 18, 3, 5, 2, 7]
pb = sum(dv) / sum(nv)
ooc = [i + 1 for i, (a, b) in enumerate(zip(nv, dv)) if abs(b / a - pb) > 3 * math.sqrt(pb * (1 - pb) / a)]
f = write("p_chart.csv", subgroup=range(1, 11), n=nv, defectives=dv)
case("jrc_spc_p.R", [f], ("p-bar:", pb, 1e-6), ("OOC subgroups:", ooc, 0))
dc = [4, 6, 3, 5, 7, 4, 14, 5, 3, 6, 4, 5]
cb = np.mean(dc)
f = write("c_chart.csv", subgroup=range(1, 13), defects=dc)
case("jrc_spc_c.R", [f], ("c-bar:", cb, 1e-6), ("UCL:", cb + 3 * cb ** .5, 1e-6), ("LCL:", max(0, cb - 3 * cb ** .5), 1e-6),
     ("OOC points:", [i + 1 for i, v in enumerate(dc) if v > cb + 3 * cb ** .5], 0))

# --- Shelf life ---------------------------------------------------------------------------
tm = np.repeat([0, 3, 6, 9, 12, 18, 24], 3)
bt = np.tile(["A", "B", "C"], 7)
Y = np.round(100 - .5 * tm + np.where(bt == "B", 1.5, 0) + rng.normal(0, .5, 21), 3)
F1 = write("shelf_one_batch.csv", time=tm, value=Y)
F3 = write("shelf_three_batches.csv", batch=bt, time=tm, value=Y)


def bound(X, y, v, sign, conf=.95):
    XI = np.linalg.inv(X.T @ X)
    b = XI @ X.T @ y
    df = len(y) - X.shape[1]
    s = math.sqrt(((y - X @ b) ** 2).sum() / df)
    return v @ b + sign * st.t.ppf(conf, df) * s * math.sqrt(v @ XI @ v)


one = np.c_[np.ones(21), tm]
at = lambda t: np.array([1, t])
lab = "crosses spec limit at:"
case("jrc_shelf_life_linear.R", [F1, 80, .95], (lab, brentq(lambda t: bound(one, Y, at(t), -1) - 80, 1, 300), 6e-4))
case("jrc_shelf_life_linear.R", [F1, 80, .95, "--transform", "log"],
     (lab, brentq(lambda t: bound(one, np.log(Y), at(t), -1) - math.log(80), 1, 300), 6e-4))
up = np.round(200 - Y, 3)
FU = write("shelf_rising.csv", time=tm, value=up)
case("jrc_shelf_life_linear.R", [FU, 120, .9, "--direction", "high"],
     (lab, brentq(lambda t: bound(one, up, at(t), 1, .9) - 120, 1, 300), 6e-4))
D3 = np.array([bt == b for b in "ABC"], float).T
X2, X3 = np.c_[D3, tm], np.c_[D3, D3 * tm[:, None]]
rss = lambda X: ((Y - X @ np.linalg.lstsq(X, Y, rcond=None)[0]) ** 2).sum()
Fi, Fb = (rss(X2) - rss(X3)) / 2 / (rss(X3) / 15), (rss(one) - rss(X2)) / 2 / (rss(X2) / 17)
pi_, pb_ = st.f.sf(Fi, 2, 15), st.f.sf(Fb, 2, 17)
assert pi_ > .25 > pb_
case("jrc_shelf_life_poolability.R", [F3], ("interaction:", [Fi, pi_], 6e-4), ("main effect:", [Fb, pb_], 6e-4), "PARTIAL POOL")
case("jrc_shelf_life_linear.R", [F3, 80, .95],
     (lab, min(brentq(lambda t: bound(X2, Y, np.r_[np.eye(3)[j], t], -1) - 80, 1, 300) for j in range(3)), 6e-4))
MF = "repos/shelf_life/oq/data/shelf_life_extrapolate_model.csv"
mv = table(MF)
mv = dict(zip(mv["parameter"], mv["value"]))
b0, b1, se, nm, tb, sxx = (float(mv[k]) for k in ("intercept", "slope", "se_residual", "n", "t_bar", "Sxx"))
h = st.t.ppf(.95, nm - 2) * se * math.sqrt(1 / nm + (30 - tb) ** 2 / sxx)
case("jrc_shelf_life_extrapolate.R", [MF, 30], ("Fitted value:", b0 + 30 * b1, 1.1e-5),
     ("bounds:", [b0 + 30 * b1 - h, b0 + 30 * b1 + h], 1.1e-5))
case("jrc_shelf_life_arrhenius.R", [60, 25, 20, 10],
     ("\\(AF\\):", math.exp(20000 / 1.987 * (1 / 298.15 - 1 / 333.15)), 6e-4))
case("jrc_shelf_life_q10.R", [2, 55, 22, 8], ("\\(AF\\):", 2 ** 3.3, 6e-4))


# --- Clinical: sample sizes ------------------------------------------------------------------
def arg(f, pw, al, s, *r):
    return ["--framework", f, "--power", pw, "--alpha", al, "--sides", s, *r]


S_, NI, EQ = "superiority", "non_inferiority", "equivalence"
ZA, up_ = q(.975), math.ceil
for a, nc, ratio in ((arg(S_, .8, .05, 2, "--sd", 10, "--delta", 5), (ZA + q(.8)) ** 2 * 8, 1),
                     (arg(S_, .9, .05, 2, "--sd", 10, "--delta", 5, "--ratio", 2), (ZA + q(.9)) ** 2 * 6, 2),
                     (arg(NI, .9, .025, 1, "--sd", 8, "--margin", 4), (ZA + q(.9)) ** 2 * 8, 1),
                     (arg(EQ, .9, .05, 1, "--sd", 8, "--margin", 5), (2 * q(.95)) ** 2 * 5.12, 1)):
    case("jrc_clinical_ss_means.R", a, ("n treatment +:", up_(ratio * nc), 0), ("n control +:", up_(nc), 0))
for a, nc in ((arg(S_, .8, .05, 2, "--p-control", .7, "--p-treat", .85), (ZA + q(.8)) ** 2 * .3375 / .0225),
              (arg(NI, .8, .025, 1, "--p-control", .85, "--margin", .1), (ZA + q(.8)) ** 2 * .255 / .01),
              (arg(EQ, .8, .05, 1, "--p-control", .75, "--p-treat", .8, "--margin", .2),
               (q(.95) + q(.9)) ** 2 * .3475 / .0225)):
    case("jrc_clinical_ss_props.R", a, ("n treatment +:", up_(nc), 0), ("n control +:", up_(nc), 0))
published("Schoenfeld events, HR 0.7", up_(4 * (ZA + q(.8)) ** 2 / math.log(.7) ** 2), 247, 0)
for a, ev, pe in ((arg(S_, .8, .05, 2, "--hr", .7, "--event-prob", .6), 4 * (ZA + q(.8)) ** 2 / math.log(.7) ** 2, .6),
                  (arg(NI, .8, .025, 1, "--hr", 1, "--margin", 1.3, "--event-prob", .5),
                   4 * (ZA + q(.8)) ** 2 / math.log(1.3) ** 2, .5)):
    case("jrc_clinical_ss_survival.R", a, ("Events required:", up_(ev), 0))


def exact_arm(p1, p0, al, pw):
    def power(n):
        k = np.arange(n + 1)
        lb = np.where(k == 0, 0, st.beta.ppf(al, np.maximum(k, 1), n - k + 1))
        return st.binom.pmf(k, n, p1)[lb >= p0].sum()
    n = 1
    while not all(power(m) >= pw for m in range(n, n + max(10, n // 10) + 1)):
        n += 1
    return n


a = ["--sens-expected", .9, "--spec-expected", .95, "--prevalence", .1]
g = [*a, "--method", "hypothesis", "--sens-goal", .8, "--spec-goal", .9]
arm = lambda p1, p0, za, zb: up_((za * math.sqrt(p0 * (1 - p0)) + zb * math.sqrt(p1 * (1 - p1))) ** 2 / (p1 - p0) ** 2)
for args, npos, nneg in ((["--method", "precision", *a, "--halfwidth", .05], up_(ZA ** 2 * .09 / .0025), up_(ZA ** 2 * .0475 / .0025)),
                         ([*g, "--alpha", .025], arm(.9, .8, ZA, q(.8)), arm(.95, .9, ZA, q(.8))),
                         ([*g, "--exact"], exact_arm(.9, .8, .05, .8), exact_arm(.95, .9, .05, .8))):
    case("jrc_clinical_dx_ss.R", args, ("n reference \\+ +:", npos, 0), ("n reference - +:", nneg, 0))

# --- Clinical: comparisons ---------------------------------------------------------------------
n = 60
g = np.repeat(["a", "b"], 30)
v = np.round(np.where(g == "a", 5, 6) + rng.normal(0, 1.5, n), 3)
f = write("two_means.csv", id=range(1, n + 1), group=g, value=v)
a, b = v[:30], v[30:]
for test, eq, conf in (("welch", False, .95), ("student", True, .9)):
    t = st.ttest_ind(a, b, equal_var=eq)
    ci = t.confidence_interval(conf)
    sp = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    case("jrc_clinical_compare_means.R", [f, "--test", test, "--conf", conf],
         ("Mean difference \\([^)]*\\) *:", [a.mean() - b.mean(), ci.low, ci.high], 6e-5),
         ("Cohen's d +:", (a.mean() - b.mean()) / sp, 6e-5))
f = CLIN + "means_plantgrowth.csv"
v = table(f)
F = st.f_oneway(*[v["value"].astype(float)[v["group"] == g] for g in np.unique(v["group"])])
published("PlantGrowth F (R documentation)", F[0], 4.846, 5e-4)
case("jrc_clinical_compare_means.R", [f], ("\nF =", F[0], 6e-5), ("df = 2, 27 +p =", F[1], 6e-6))
f = CLIN + "props_2x2_constructed.csv"   # 15/100 against 30/100
rd, lr, lo = -.15, math.sqrt(.85 / 15 + .7 / 30), math.sqrt(1 / 15 + 1 / 85 + 1 / 30 + 1 / 70)
for conf, extra, corr in ((.95, [], True), (.9, ["--no-correction"], False)):
    z = q((1 + conf) / 2) * np.array([0, -1, 1])
    case("jrc_clinical_compare_props.R", [f, "--conf", conf, *extra],
         ("Risk difference[^:]*:", rd + z * math.sqrt(.15 * .85 / 100 + .21 / 100), 6e-5),
         ("Risk ratio[^:]*:", .5 * np.exp(z * lr), 6e-5), ("Odds ratio[^:]*:", 1050 / 2550 * np.exp(z * lo), 6e-5),
         ("Chi-square[^\n]*p =", st.chi2_contingency([[15, 85], [30, 70]], correction=corr)[1], 6e-6))
f = CLIN + "dx_accuracy_n200_seed42.csv"   # 79/95 and 99/105
for ci, conf in (("exact", .95), ("wilson", .9)):
    m = st.binomtest(79, 95), st.binomtest(99, 105)
    iv = [t.proportion_ci(conf, method=ci) for t in m]
    case("jrc_clinical_dx_accuracy.R", [f, "--ci", ci, "--conf", conf, "--prevalence", .05],
         ("Sensitivity +:", [79 / 95, *iv[0]], 6e-5), ("Specificity +:", [99 / 105, *iv[1]], 6e-5),
         ("PPV \\(adj\\) +:", 79 / 95 * .05 / (79 / 95 * .05 + 6 / 105 * .95), 6e-5))

ref = np.r_[np.ones(45, int), np.zeros(65, int)]
s1, s2 = (np.round(np.r_[rng.normal(m, 1, 45), rng.normal(0, 1, 65)], 1) for m in (1.2, .7))
FR = write("roc.csv", id=range(1, 111), reference=ref, score=s1)
FC = write("roc_two_tests.csv", id=range(1, 111), reference=ref, test_a=s1, test_b=s2)


def delong(s):
    k = np.greater.outer(s[:45], s[45:]) + .5 * np.equal.outer(s[:45], s[45:])
    return k.mean(), k.mean(1), k.mean(0)


a1, u1, w1 = delong(s1)
a2, u2, w2 = delong(s2)
sa = math.sqrt(u1.var(ddof=1) / 45 + w1.var(ddof=1) / 65)
sd = math.sqrt((u1 - u2).var(ddof=1) / 45 + (w1 - w2).var(ddof=1) / 65)
z = np.array([-1, 1])
lgt = 1 / (1 + np.exp(-(math.log(a1 / (1 - a1)) + z * q(.95) * sa / a1 / (1 - a1))))
case("jrc_clinical_dx_roc.R", [FR], ("AUC +:", a1, 6e-5), ("SE \\(DeLong\\) +:", sa, 6e-5), ("% CI +:", a1 + z * ZA * sa, 6e-5))
case("jrc_clinical_dx_roc.R", [FR, "--ci-method", "logit", "--conf", .9], ("% CI +:", lgt, 6e-5))
case("jrc_clinical_dx_compare.R", [FC, "--conf", .9], ("\nDifference +:", [a1 - a2, *(a1 - a2 + z * q(.95) * sd)], 6e-5))

# --- Clinical: models ------------------------------------------------------------------------------
f = CLIN + "logistic_birthwt.csv"
v = table(f)
X = np.c_[np.ones(len(v["age"])), v["age"].astype(float), v["lwt"].astype(float), v["smoke"] == "smoker"]
y1, be = v["outcome"].astype(float), np.zeros(4)
for _ in range(30):
    p = 1 / (1 + np.exp(-X @ be))
    H = X.T @ (X * (p * (1 - p))[:, None])
    be = be + np.linalg.solve(H, X.T @ (y1 - p))
sb = np.sqrt(np.diag(np.linalg.inv(H)))
for conf in (.95, .9):
    e = np.array([0, -1, 1]) * q((1 + conf) / 2)
    case("jrc_clinical_logistic.R", [f, "--predictors", "age,lwt,smoke", "--conf", conf],
         *[(f"\n{k} ", np.exp(be[i] + e * sb[i]), 6e-5) for i, k in ((1, "age"), (2, "lwt"), (3, "smokesmoker"))])


def cox(t, d, X, ties):
    b = np.zeros(X.shape[1])
    for _ in range(25):
        U, H, e = np.zeros(len(b)), np.zeros((len(b),) * 2), np.exp(X @ b)
        for u in np.unique(t[d == 1]):
            R, D = t >= u, (t == u) & (d == 1)
            m = D.sum()
            for l in range(m):
                w = e * R - (l / m if ties == "efron" else 0) * e * D
                xb = w @ X / w.sum()
                U += X[D].sum(0) / m - xb
                H += (X * w[:, None]).T @ X / w.sum() - np.outer(xb, xb)
        b = b + np.linalg.solve(H, U)
    return b, np.sqrt(np.diag(np.linalg.inv(H)))


f = CLIN + "coxph_lung_therneau.csv"
v = table(f)
t, d_ = v["time"].astype(float), v["event"].astype(float)
X = np.c_[v["age"].astype(float), v["sex"].astype(float)]
for ties, conf in (("efron", .95), ("breslow", .9)):
    b, sb = cox(t, d_, X - X.mean(0), ties)
    e = np.array([0, -1, 1]) * q((1 + conf) / 2)
    if ties == "efron":
        published("lung, HR of sex (Therneau)", math.exp(b[1]), .5986, 5e-5)
    case("jrc_clinical_coxph.R", [f, "--covariates", "age,sex", "--ties", ties, "--conf", conf],
         *[(f"\n{k} ", np.exp(b[i] + e * sb[i]), 6e-5) for i, k in ((0, "age"), (1, "sex"))])
f = CLIN + "km_aml_miller1981.csv"
v = table(f)
t, d_, g = v["time"].astype(float), v["event"].astype(float), v["group"]
O = E = V = 0
for u in np.unique(t[d_ == 1]):
    R, D, A = t >= u, (t == u) & (d_ == 1), g == "Maintained"
    n, m, n1 = R.sum(), D.sum(), (R & A).sum()
    O, E = O + (D & A).sum(), E + m * n1 / n
    V += m * n1 / n * (1 - n1 / n) * (n - m) / (n - 1) if n > 1 else 0
published("AML log-rank (Miller 1981)", (O - E) ** 2 / V, 3.40, 5e-3)
checks = [("Chi-square =", (O - E) ** 2 / V, 6e-5)]
for name in ("Maintained", "Nonmaintained"):
    S, G = 1, 0
    tg, dg = t[g == name], d_[g == name]
    for u in np.unique(tg[(dg == 1) & (tg <= 20)]):
        n, m = (tg >= u).sum(), ((tg == u) & (dg == 1)).sum()
        S, G = S * (1 - m / n), G + m / n / (n - m)
    checks.append((rf"\n{name} +S\(20\) =", [S, *np.minimum(1, S * np.exp(z * q(.95) * math.sqrt(G)))], 6e-5))
case("jrc_clinical_km.R", [f, "--group", "group", "--time-point", 20, "--conf", .9], *checks)
f = CLIN + "ancova_anorexia.csv"
v = table(f)
Y, c, g = v["value"].astype(float), v["prewt"].astype(float), v["group"]
lv = np.unique(g)
X = np.c_[np.array([g == k for k in lv], float).T, c]
XI = np.linalg.inv(X.T @ X)
b = XI @ X.T @ Y
df = len(Y) - 4
rs = ((Y - X @ b) ** 2).sum()
X0 = np.c_[np.ones(len(Y)), c]
r0 = ((Y - X0 @ np.linalg.lstsq(X0, Y, rcond=None)[0]) ** 2).sum()
C, checks = rs / df * XI, [("\ngroup +F =", (r0 - rs) / 2 / (rs / df), 6e-4),
                           ("\nprewt +coef =", [b[3], math.sqrt(rs / df * XI[3, 3])], 6e-5)]
for i, k in enumerate(lv):
    L = np.r_[np.eye(3)[i], c.mean()]
    m, se = L @ b, math.sqrt(L @ C @ L)
    checks.append((rf"\n{k} +adj\. mean =", [m, se, *(m + z * st.t.ppf(.95, df) * se)], 6e-5))
qt_ = st.studentized_range.ppf(.9, 3, df) / math.sqrt(2)
for i, j in ((0, 1), (0, 2), (1, 2)):
    L = np.r_[np.eye(3)[i] - np.eye(3)[j], 0]
    m, se = L @ b, math.sqrt(L @ C @ L)
    checks.append((rf"\n{lv[i]} - {lv[j]} +diff =", [m, *(m + z * qt_ * se)], 1.1e-4))
case("jrc_clinical_ancova.R", [f, "--covariates", "prewt", "--conf", .9], *checks)

# --- Curve: y = x^2 with known slope, area and crossings -------------------------------------------------
cx = np.round(np.arange(0, 10.01, .1), 1)
write("parabola.csv", x=cx, y=np.round(cx ** 2, 6))
with open(os.path.join(HERE, "parabola.cfg"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("[data]\nfile = parabola.csv\nx_col = x\ny_col = y\n\n[global]\nmax_y = yes\nauc = yes\n\n"
             "[slope]\noverall = yes\nsecant = yes\nsecant.x1 = 2\nsecant.x2 = 6\nat_x_1 = 5\n\n"
             "[query]\ny_at_x_1 = 3\nx_at_y_1 = 49\n")
case("jrc_curve_properties.py", [KA + "parabola.cfg"],
     ("AUC[^:]*:", np.trapezoid(cx ** 2, cx), 6e-3), ("slope overall +:", st.linregress(cx, cx ** 2).slope, 1e-3),
     ("slope secant[^:]*:", 8, 1e-3), ("slope at x=5.0 +:", 10, 1e-3))

# --- Secondary results: p-values, percentages, ratios, second plans ---------------------------------------
def rel(v):
    return abs(v) * 1e-4


r = st.pearsonr(x, y)
case("jrc_corr_pearson.R", [FXY], ("t-statistic:", r[0] * math.sqrt(38 / (1 - r[0] ** 2)), 6e-5), ("p-value:", r[1], rel(r[1])))
case("jrc_corr_regression.R", [FXY], ("F-statistic:", 38 * r[0] ** 2 / (1 - r[0] ** 2), 6e-5),
     ("F-statistic:[^:]*p-value:", r[1], rel(r[1])),
     ("Residual SE:", math.sqrt((1 - r[0] ** 2) * ((y - y.mean()) ** 2).sum() / 38), 6e-5))
r = st.spearmanr(x, y)
case("jrc_corr_spearman.R", [FXY], ("p-value:", r[1], rel(r[1])))
f = KA + "type1.csv"
v = table(f)["value"].astype(float)
b, s1 = v.mean() - 10, v.std(ddof=1)
case("jrc_msa_type1.R", [f, "--reference", 10, "--tolerance", 1], (",  p =", 2 * st.t.sf(abs(b) / s1 * 5, 24), 6e-5),
     ("95% CI on mean:", v.mean() + z * st.t.ppf(.975, 24) * s1 / 5, 6e-6), ("%Bias:", 100 * abs(b), 6e-3))
f = KA + "linearity.csv"
v = table(f)
rf, b = v["reference"].astype(float), v["value"].astype(float) - v["reference"].astype(float)
g, checks = st.linregress(rf, b), []
for i, u in enumerate(np.unique(rf)):
    w1 = b[rf == u]
    se = w1.std(ddof=1) / math.sqrt(8)
    checks.append((rf"\n +{i + 1} +{u:.4f} +[\d.]+", [w1.mean(), *(w1.mean() + z * st.t.ppf(.975, 7) * se),
                                                    2 * st.t.sf(abs(w1.mean()) / se, 7)], 6e-5))
case("jrc_msa_linearity_bias.R", [f, "--tolerance", 2], *checks, ("Slope \\(linearity\\):[^=]*p =", g.pvalue, 6e-5),
     ("%Bias:", 50 * b.mean(), 6e-3), ("%Linearity:", 100 * g.slope, 6e-3))
G = ME + vi + vo
T = G + vp
case("jrc_msa_gauge_rr.R", [KA + "gauge_rr.csv", "--tolerance", 8],
     *[(rf"\n +{k} +{u ** .5:.5f}", 100 * math.sqrt(u / T), 6e-3) for k, u in
       (("Repeatability \\(EV\\)", ME), ("Reproducibility \\(AV\\)", vo + vi), ("Gauge R&R", G), ("Part-to-Part", vp))],
     ("tolerance\\):", 600 * math.sqrt(G) / 8, 6e-3), ("Part:Operator +18 +[\\d.]+", MI / ME, 6e-4))
no, np_ = max(0, (NO - NP) / 12), max(0, (NP - NE) / 2)
T = NE + no + np_
case("jrc_msa_nested_grr.R", [KA + "nested_grr.csv"],
     ("%GRR \\(%Study Var\\):", 100 * math.sqrt((NE + no) / T), 6e-3),
     (r"\n +Operator +2 +[\d.]+", [NO / NP, st.f.sf(NO / NP, 2, 15)], 6e-4))
case("jrc_msa_attribute.R", [KA + "attribute.csv"],
     *[(rf"\n +{'ABC'[j]} ", 100 * (RATED[:, j, 0] == RATED[:, j, 1]).mean(), .06) for j in range(app)],
     ("agree \\(all trials\\):", 100 * np.mean([len(set(RATED[i].ravel())) == 1 for i in range(15)]), .06))
f = CLIN + "means_sleep_student1908.csv"
v = table(f)
a, b = (v["value"].astype(float)[v["group"] == g] for g in ("grp1", "grp2"))
from itertools import combinations  # noqa: E402
rk = st.rankdata(np.r_[a, b])
W0 = np.array([rk[list(c)].sum() for c in combinations(range(20), 10)])
case("jrc_clinical_compare_means.R", [f], ("\nt =", st.ttest_ind(a, b, equal_var=False)[0], 6e-5),
     ("df = 17.7765 +p =", 0.07939, 6e-6),   # Student 1908 data, Welch test (R documentation)
     ("\nW = [\\d.]+ +p =", np.mean(np.abs(W0 - 105) >= abs(rk[:10].sum() - 105) - 1e-9), 6e-6))
se, sp = 79 / 95, 99 / 105
for conf in (.95, .9):
    e = np.array([0, -1, 1]) * q((1 + conf) / 2)
    case("jrc_clinical_dx_accuracy.R", [CLIN + "dx_accuracy_n200_seed42.csv", "--conf", conf],
         ("LR\\+ +:", se / (1 - sp) * np.exp(e * math.sqrt((1 - se) / 79 + sp / 6)), 6e-5),
         ("LR- +:", (1 - se) / sp * np.exp(e * math.sqrt(se / 16 + (1 - sp) / 99)), 6e-5))
v = table(CLIN + "logistic_birthwt.csv")
X = np.c_[np.ones(189), v["age"].astype(float), v["lwt"].astype(float), v["smoke"] == "smoker"]
y1 = v["outcome"].astype(float)
nll = lambda b: np.sum(np.logaddexp(0, X @ b) - y1 * (X @ b))
be = np.log(np.array([c[1][0] for c in CASES["jrc_clinical_logistic.R"][0]["checks"]]))
be = np.r_[minimize(lambda c: nll(np.r_[c, be]), [1.], method="BFGS").x, be]
u = X @ be
auc = (np.greater.outer(u[y1 == 1], u[y1 == 0]) + .5 * np.equal.outer(u[y1 == 1], u[y1 == 0])).mean()
p0 = y1.mean()
lr = 2 * (-189 * (p0 * math.log(p0) + (1 - p0) * math.log(1 - p0)) - nll(be))
case("jrc_clinical_logistic.R", [CLIN + "logistic_birthwt.csv", "--predictors", "age,lwt,smoke"],
     ("AUC[^:]*:", auc, 6e-5), ("AIC +:", 2 * nll(be) + 8, 6e-3), ("vs null\\) : chisq =", lr, 6e-5))
arms = exact_arm(.9, .8, .05, .8)
k_ = np.arange(arms + 1)
pw = st.binom.pmf(k_, arms, .9)[st.beta.ppf(.05, np.maximum(k_, 1), arms - k_ + 1) >= .8].sum()
case("jrc_clinical_dx_ss.R", [*["--sens-expected", .9, "--spec-expected", .95, "--prevalence", .1], "--method", "hypothesis",
                              "--sens-goal", .8, "--spec-goal", .9, "--exact"], ("arm sizes\\): sens", pw, 6e-4))
# Without --exact: normal approximation at the printed total N, prevalence 0.5
za = q(.95)
arm = lambda e, g: math.ceil((za * math.sqrt(g * (1 - g)) + q(.7) * math.sqrt(e * (1 - e))) ** 2 / (e - g) ** 2)
half = max(arm(.9, .8), arm(.95, .9))
pws = [st.norm.cdf(((e - g) * math.sqrt(half) - za * math.sqrt(g * (1 - g))) / math.sqrt(e * (1 - e)))
       for e, g in ((.9, .8), (.95, .9))]
case("jrc_clinical_dx_ss.R", ["--sens-expected", .9, "--spec-expected", .95, "--prevalence", .5, "--method", "hypothesis",
                              "--sens-goal", .8, "--spec-goal", .9, "--power", .7],
     ("arm sizes\\): sens", pws[0], 6e-4), (", spec (?=0)", pws[1], 6e-4), ("Joint power[^:]*:", pws[0] * pws[1], 6e-4))
# Double plan of the AQL 1% / RQL 5% case: risks and mean sample size of the printed plan 69,0,3 / 69,3
for p, lab in ((.01, "AQL"), (.05, "RQL")):
    d = np.arange(1, 4)
    acc = st.binom.cdf(0, 69, p) + (st.binom.pmf(d, 69, p) * st.binom.cdf(3 - d, 69, p)).sum()
    case("jrc_as_attributes.R", [5000, .01, .05], "Stage 1: sample n1 = 69   Accept if d1 ≤ 0   Reject if d1 > 3",
         "Stage 2: sample n2 = 69   Accept if d1+d2 ≤ 3",
         (f"Double[\\s\\S]*risk {'.α.' if lab == 'AQL' else ' .β.'}:", 1 - acc if lab == "AQL" else acc, 6e-5),
         (f"ASN at {lab} \\(p = [\\d.]+\\):", 69 + 69 * st.binom.pmf(d, 69, p).sum(), .06))
# Tolerance limits after the Box-Cox transformation the script reports (lambda 0.3)
f = "oq/data/skewed_n30_lognormal_seed42.csv"
v = table(f)["value"].astype(float)
t = (v ** .3 - 1) / .3
lim = [(.3 * (t.mean() + s_ * k2(30, .95, .95) * t.std(ddof=1)) + 1) ** (1 / .3) for s_ in (-1, 1)]
case("jrc_verify_attr.R", [.95, .95, f, "value", .01, 50], "boxcox (lambda=0.3)",
     ("2-sided lower tolerance limit:", lim[0], 2e-4), ("2-sided upper tolerance limit:", lim[1], .02))
q1, q3 = np.percentile(xo, [25, 75])
case("jrc_outliers.R", [FO, "value"], ("mild outlier fence:", [q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)], 1.1e-4),
     ("extreme outlier fence:", [q1 - 3 * (q3 - q1), q3 + 3 * (q3 - q1)], 1.1e-4))
ts = st.chi2.ppf(.9, 2) * 1000 ** 2 / (2 * -math.log(.95))
case("jrc_rdt_plan.R", ["--reliability", .95, "--confidence", .9, "--target_life", 1000, "--beta", 2],
     (">=", ts, rel(ts)))
s, m = x.std(ddof=1), x.mean()
case("jrc_cap_sixpack.R", [FX, "value", 7, 14], ("Cpm \\(Taguchi\\):", 7 / 6 / math.sqrt(s * s + (m - 10.5) ** 2), 6e-5),
     ("PPM OOS:", 1e6 * (st.norm.cdf((7 - m) / sw) + st.norm.sf((14 - m) / sw)), .06))
f = write("shelf_model_log.csv", parameter=["script", "version", "source_file", "run_timestamp", "intercept", "slope",
                                            "se_residual", "n", "t_bar", "Sxx", "last_time", "spec_limit", "confidence",
                                            "direction", "transform"],
          value=["jrc_shelf_life_linear", "1.4", "x.csv", "2026-12-24T00:00:00", 4.61, -.0052, .0088, 21, 10.5, 1288, 24, 80,
                 .95, "low", "log"])
h = st.t.ppf(.95, 19) * .0088 * math.sqrt(1 / 21 + (30 - 10.5) ** 2 / 1288)
case("jrc_shelf_life_extrapolate.R", [f, 30], ("Fitted value:", math.exp(4.61 - .156), 1.1e-5),
     ("bounds:", [math.exp(4.61 - .156 - h), math.exp(4.61 - .156 + h)], 1.1e-5))

with open(os.path.join(HERE, "known_answers.json"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("{\n" + ",\n".join(
        json.dumps(k) + ": [\n" + ",\n".join("  " + json.dumps(c, ensure_ascii=False) for c in v) + "\n]"
        for k, v in sorted(CASES.items())) + "\n}\n")
print(len(CASES), "scripts,", sum(map(len, CASES.values())), "runs,",
      sum(len(c["checks"]) for v in CASES.values() for c in v), "comparisons")
