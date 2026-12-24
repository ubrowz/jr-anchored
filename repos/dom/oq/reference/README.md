# Independent reference implementation

A verbatim copy of the JR Anchored operating-domain prototype (`jr_domain`,
Python, standard library only), used by the `dom` OQ suite as a second,
independent implementation. Each OQ test that checks a number runs this
code on the same input as the R script and compares the results.

- Source: the prototype's `metrics.py`, `samplesize.py`, `profiler.py`,
  `threshold.py`, `subgroups.py`, `domaincheck.py`, `demo.py`, copied 2026-12-23 without edits.
- Its exact bounds come from bisection on the binomial CDF; the R scripts use
  `qbeta`. The two methods are independent.
- The OQ environment has no numpy, so this code gives exact bounds only (its
  cluster bootstrap needs numpy). Parity tests therefore use data with one
  record per patient, or `--boot 0`. The R bootstrap is tested on its own
  properties (TC-DOM-SUB-005).
- Do not edit these files to make a test pass. A difference is a finding.

## Known defect in the reference

- `domaincheck.findings()` raises `TypeError` when a subgroup passes nothing
  and is flagged "refuses for nothing" (it formats the empty passed rate,
  `None`, as a percentage). `jrc_dom_check` prints "–" there instead.
  TC-DOM-CHK-010 tests the R behaviour on its own, and confirms the reference
  still fails on that input, so the deviation stays visible.

## Deliberate deviation

- Several records per patient (decided 2026-12-24, v1.1): the prototype's
  bounds use the number of records, softened only by a bootstrap that has no
  width without errors and is too optimistic with few patients. In simulation
  a claim whose true rate was exactly at the limit was called met in up to
  35 % of cases instead of 5 %. The R scripts use the exact bound on the
  number of independent patients. Parity tests use one record per patient;
  TC-DOM-SUB-006/007/021/022/023 and TC-DOM-CHK-012/013/025 test the rule.
- Specificity threshold (decided 2026-12-24, v1.1): the prototype prints the
  threshold rounded onto a negative's own score, which that negative then
  passes. The R script prints the next number on the safe side;
  `same_report(..., written_step=True)` allows for the last digit, and
  TC-DOM-THR-020/021 test that the printed value reproduces the certificate.

- Profile claim status: the prototype marks "minimum only" from
  `samplesize.plan(...).n_minimum`, which is not monotone in n (claim 0.90
  expecting 0.95: proved at 89-90, not at 91-102 or 110-115, steadily from
  116). `jrc_dom_profile` marks **enough / underpowered / cannot prove**
  against the planned size and the monotone zero-miss floor (decided
  2026-12-23). Parity tests leave out the claim sentences, the size findings
  and the status column (`same_report(..., claim_status_deviates=True)`);
  TC-DOM-PRO-023/024 test the new rule on its own.
- Duplicate check: v1 ports the `ids` and `files` checks only (decided
  2026-12-23); `images`, `signals` and `vectors` are refused with a message.
  The reference's closing line for `files` points to those checks, so
  `normalise()` leaves it out. Relative paths in a `.lst` list are read from
  the list's own folder (the prototype reads them from the working folder,
  which jrrun does not keep); TC-DOM-DUP-006 tests both.
