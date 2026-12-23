# Stage 4: validation report — [device name]

Version [x.y] · [date] · [author] · Validation plan version [x.y] · Domain scan version [x.y]

> **How to use this template.** Write this report after the single analysis run that the plan describes. Every number comes from that run or from a JR Anchored tool output kept with this report; say which in section 11. Results are judged only against the criteria in the signed plan. Delete these grey notes when done.

## 1. Summary

[One or two sentences: which claim was tested, on how many patients from which sites, and the decision. Example: "The AF flag met both criteria on cart models A and B and missed the sensitivity criterion on cart model C; the intended use is limited to A and B."]

| Subgroup with a claim | Criterion | Result | One-sided 95 % bound | Limit | Met |
| --- | --- | --- | --- | --- | --- |
| [cart model A] | [sensitivity] | [193 / 203 = 0.951] | [≥ 0.918] | [≥ 0.90] | [yes] |
| [cart model A] | [specificity] | | | | |

> Take the bound from the `jrc_dom_subgroups` report. A criterion is met only if the bound, not the estimate, clears the limit.

## 2. Plan and deviations

| Deviation from the plan | Reason | Effect on the result | Approved by |
| --- | --- | --- | --- |
| [none] | | | |

> A deviation is anything done differently from the signed plan: a site that dropped out, a changed exclusion, a subgroup that fell short. If a criterion or threshold was changed after the data were seen, the result is exploratory, not a validation.

## 3. Frozen model

| Item | Value |
| --- | --- |
| Model version | [name and version] |
| Model file hash (SHA-256) | [hash] |
| Threshold | [value, from the calibration set; threshold certificate attached] |
| Frozen on | [date; before the validation data were released to the team] |
| Run-time checks in the device | [quality check, domain check, plausibility rule; versions] |

## 4. Data

### Flow of cases

| Step | Patients | Cases | Reason |
| --- | --- | --- | --- |
| Collected | | | |
| Excluded before analysis | | | [per reason, as listed in the plan] |
| Removed as duplicates or shared with training | | | [from the duplicate check] |
| Analysed | | | |

### Coverage against the plan

| Subgroup | Planned positives | Analysed positives | Planned negatives | Analysed negatives |
| --- | --- | --- | --- | --- |
| [cart model A] | [203] | | [221] | |

> Attach the data profile of the validation metadata (`jrc_dom_profile`). List here any finding it made: dimensions that coincide, rare values, unrecorded dimensions, subgroups that are underpowered or cannot prove the claim.

### Independence from the training data

| Check | Result | Report |
| --- | --- | --- |
| Shared patient identifiers (`jrc_dom_dupcheck ids`) | [0 of n patients] | [file name] |
| Identical files (`jrc_dom_dupcheck files`) | | |
| Near-duplicate cases (resized, recompressed or cropped copies) | [method used, if any; not covered by JR Anchored v1] | |
| Sources, sites and dates compared | [the validation sites and period do not occur in the training data] | |

## 5. Run-time checks

| Subgroup | Cases | Refused by a run-time check | Error among refused | Error among accepted |
| --- | --- | --- | --- | --- |
| [cart model A] | | [share] | | |

> State how refused cases were counted for the claim, as the plan says: as errors, or left out with the refusal rate reported. Generate this table with `jrc_dom_check` and attach its report. Any subgroup it marks as a silent failure, or where the check passes the wrong cases, leaves the intended use (section 9).

## 6. Primary results

| Subgroup | Positives found / positives | Sensitivity (lower bound) | Negatives correct / negatives | Specificity (lower bound) | Met |
| --- | --- | --- | --- | --- | --- |
| [cart model A] | | | | | |
| [pooled, bootstrap over sites] | | | | | [reported, no claim] |

> Generate this table with `jrc_dom_subgroups` on the validation predictions, with the frozen threshold and the subgroups the plan names. Attach its report. List any subgroup it marks **not met**, and any threshold that no longer fits, in section 8.

## 7. Secondary results (no claim)

| Analysis | Result |
| --- | --- |
| [AUROC per subgroup] | |
| [error per age band, sex, quality flag] | |
| [error per class, for multi-class outputs] | |
| [predictive values at the real prevalence] | |

## 8. Review of the errors

> Look at every error, or a random sample of at least 30, and group them. This shows whether errors cluster in a part of the domain.

| Error type | Count | Typical cause | Inside the claimed domain? |
| --- | --- | --- | --- |
| [missed AF with noisy baseline] | | | [yes] |

## 9. Conclusion: the validated domain

[State the operating domain for which the claim is now supported, dimension by dimension, and what is excluded.]

| Dimension | Validated for | Not validated for |
| --- | --- | --- |
| 1. Device and settings | [cart models A, B; firmware x.y] | [cart model C; other makers] |
| 2. Protocol | | |
| 3. Operator | | |
| 4. Population and case mix | | |
| 5. Setting | | |
| 6. Reference standard | | |
| 7. User of the output | | |

## 10. Limitations

- [What the data did not cover, and what that means for use.]

## 11. Traceability

| Item | Value |
| --- | --- |
| Analysis code | [repository, version or hash] |
| Command run | [exact command] |
| Output files | [list] |
| JR Anchored version and OQ evidence | [version; `admin_dom_oq` evidence file (dom_oq_execution_*.txt), date] |

## 12. Sign-off

| Role | Name | Date |
| --- | --- | --- |
| Prepared by | | |
| Statistician or reviewer | | |
| Approved by | | |
