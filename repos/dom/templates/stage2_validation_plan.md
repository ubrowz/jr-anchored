# Stage 2: validation plan — [device name]

Version [x.y] · [date] · [author] · Based on domain scan version [x.y]

> **How to use this template.** Write and sign this plan before the model sees any validation case. After signing, the plan is not changed; a change makes a new version with its reason. Use `jrc_clinical_dx_ss --method hypothesis --exact` (or **AI Validation → Sample size** in the JR Anchored app) for every number in section 3.

## 1. Claim

The claim is an **operating point**: one frozen threshold and the error rates it gives, per subgroup that the intended use names. An AUC may be reported, but it is not the claim: it can stay high while the error rate at the threshold changes.

| Item | Value |
| --- | --- |
| Output and threshold | [e.g. "AF flag when score ≥ threshold fixed on the calibration set"] |
| Primary criterion | [e.g. "sensitivity for AF: one-sided 95 % lower bound ≥ 0.90"] |
| Secondary criterion | [e.g. "specificity: lower bound ≥ 0.93"] |
| Derived from | [the harmful error in the domain scan, section 1] |
| Unit of proof | [each device model separately / each site / pooled] |
| Confidence | [one-sided 95 %] |
| What counts as an error | [e.g. "a missed AF; a refused ECG counts as a miss" or "does not count"] |

> **Decide what a refusal is.** If the device can refuse a case (out of domain, poor quality, "other"), state whether a refusal counts as an error, and report the refusal rate.

### Subgroups

| Subgroup | Separate claim? | Reason |
| --- | --- | --- |
| [device model A] | [yes] | [intended use names it] |
| [age < 50] | [no, reported only] | [too few positives expected] |

## 2. Expected performance

| Criterion | Expected true rate | Source |
| --- | --- | --- |
| [sensitivity] | [0.95] | [held-out part of development data, or literature] |
| [specificity] | [0.97] | |

> Use the expectation for the *intended* domain, not the development data, if you know it is worse there. An optimistic value gives a study that fails.

## 3. Sample size

Command used: `jrc_clinical_dx_ss --method hypothesis --exact --sens-goal [limit] --sens-expected [rate] --spec-goal [limit] --spec-expected [rate] --prevalence [p] --alpha 0.05 --sides 1 --power 0.80`

| Set | Per subgroup | Subgroups | Total | Basis (tool output) |
| --- | --- | --- | --- | --- |
| Validation, positives | [203] | [3] | [609] | [203 for 80 % probability of success at expected 0.95; at least 29 to prove 0.90 at all, with no misses] |
| Validation, negatives | [221] | [3] | [663] | [221 for 80 % probability at expected 0.97; at least 42 to prove 0.93 at all] |
| Calibration, positives | [pooled] | — | [≥ 100] | At least 29 independent positives for any guarantee of 0.90 (`jrc_dom_threshold`); about 100 for a steady threshold |
| Calibration, negatives | [pooled] | — | [≥ 300] | |

Rules:

- **Count independent units.** The numbers above are patients, not records. Plan one case per patient; if patients have several records, the bounds still count patients (`jrc_dom_subgroups --patient`), so extra records of the same patients do not replace missing patients.
- **Plan with the "Planned" number**, not the floor. Between the floor and the planned number a subgroup is *underpowered*: the claim can be proved, but with less than the planned probability. Below the floor it *cannot be proved*, not even with no misses (`jrc_dom_profile` marks each subgroup this way).
- **No subgroup is pooled to reach its number.** If a subgroup falls short, its claim waits.
- **Enrichment is allowed** to reach the positives (include all confirmed positives plus a random sample of negatives). Sensitivity and specificity stay valid; predictive values must then be recalculated for the real prevalence.
- **The calibration set needs positives too.** With few positives the threshold is not reproducible, and the threshold certifier cannot give a guarantee. The calibration set must come from the same parts of the domain as the claim: a threshold set on one device does not fit another.

## 4. Data split

| Set | Source | Kept apart by |
| --- | --- | --- |
| Training | [development archive] | — |
| Calibration | [sites or practices C1–Cn] | Patient and site: no patient or site also in validation |
| Validation | [sites or practices V1–Vn] | Patient and site |

Before use (stage 3): duplicate check of calibration and validation cases against the training data (`jrc_dom_dupcheck ids` and `files`), and the data profile (`jrc_dom_profile`) on the validation metadata to confirm every subgroup reaches its number.

## 5. Frozen analysis plan

1. **Freeze.** Record the model version, its file hash and the threshold from the calibration set, chosen with `jrc_dom_threshold` (attach the certificate). Copy the threshold exactly as printed; do not round it.
2. **Run-time checks.** List every check that can refuse a case (quality, domain, plausibility). Each is applied before the model and validated in this study: the share it refuses, and the error among refused and accepted cases, per subgroup (`jrc_dom_check`). Fix the check's cut here, before the validation data are opened.
3. **Primary analysis.** Per subgroup with a claim: the criterion with its exact one-sided bound, on the number of independent patients where patients have several records (`jrc_dom_subgroups --patient`; its "all records" row gives the bound for the whole set). Pooled result with a bootstrap over sites.
4. **Secondary analysis, without a claim.** [AUROC per subgroup; error per age band, sex, quality flag; per class for multi-class outputs; predictive values at the real prevalence.]
5. **Decision.** A subgroup that meets every criterion enters the intended use. One that misses any criterion is excluded or waits for more data. No criterion is changed after the data are seen.
6. **Run once.** The analysis code runs once on the validation set; every number in the report traces back to that run.

## 6. Re-validation triggers

| Change | Action |
| --- | --- |
| New device model, firmware or settings | [new local validation for that device, sized with section 3] |
| New site type or country | |
| New operator group | |
| Model retrained | [full validation] |

## 7. Sign-off

| Role | Name | Date |
| --- | --- | --- |
| Prepared by | | |
| Statistician or reviewer | | |
| Approved by | | |
