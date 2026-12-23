# Stage 1: domain scan — [device name]

Version [x.y] · [date] · [author]

> **How to use this template.** Fill in every section before collecting validation data. Replace the text in square brackets; delete these grey notes when done. A worked example is the JR Anchored *Example: domain scan and validation plan for an ECG AF detector*. Run the data profile (`jrc_dom_profile`, or **AI Validation → Data profile** in the JR Anchored app) on any data you already have and attach its report.

## 1. Intended use

| Item | Answer |
| --- | --- |
| What the AI component outputs | [e.g. "a flag: AF suspected / not suspected"] |
| What the output is used for | [e.g. "triage: flagged ECGs go to a cardiologist within a week"] |
| Who acts on it, and how | [e.g. "cardiologist reviews flagged ECGs; unflagged ECGs get no second look"] |
| The error that harms a patient | [e.g. "a missed AF"] |
| The error that costs time or money only | [e.g. "a false flag"] |
| Population | [age, sex, indication, care setting] |
| Where it will be used | [sites, countries, type of practice or hospital] |

> Write the harmful error first: the claim in stage 2 is about that error.

## 2. The seven dimensions

Fill in one row per dimension. "Planned data" is the data you have or plan to collect; "Intended use" is from section 1.

| Dimension | Planned data | Intended use | Recorded per case? | Gap weight |
| --- | --- | --- | --- | --- |
| 1. Device and settings | [makes, models, firmware, settings] | [what will be used in practice] | [yes: column / no] | [none / small / medium / large / unknown] |
| 2. Protocol | [acquisition steps, still or video, views] | | | |
| 3. Operator (acquisition) | [who acquires, training, how many] | | | |
| 4. Population and case mix | [age, sex, prevalence, difficulty] | | | |
| 5. Setting | [sites, type, country, workflow] | | | |
| 6. Reference standard | [who labels, how, consensus] | | | |
| 7. User of the output | [who acts on the result] | | | |

### Questions to ask per dimension

> Ask these of the people who know the clinical setting. An answer of "we don't know" is itself a finding: write it down as *unknown*.

1. **Device and settings.** Which makes and models will be used in practice? Are they all in the data? Do settings vary (resolution, compression, filters, light mode, probe frequency)? Will software or firmware updates happen?
2. **Protocol.** Are cases acquired the same way in practice as in the data: selected images or continuous video, same views, same preparation?
3. **Operator.** Who acquires the data in practice, and with what training? Are those people, or people like them, in the data? Is technique known to vary (probe handling, electrode placement)?
4. **Population and case mix.** Is the age range, sex balance, prevalence and case difficulty in the data the same as in practice? Which cases will be rare in practice but dangerous to miss?
5. **Setting.** Are the sites in the data like the sites of use (hospital or practice, country, time pressure)?
6. **Reference standard.** Who decides the truth in the data, and is that the same standard the device will be judged against? Are some labels machine-generated?
7. **User of the output.** Who sees the output, and could they over-rely on it? What do they do with an unclear or refused case?

### How to weigh a gap

| Weight | Rule |
| --- | --- |
| **None** | The intended use stays within the range in the data, and the dimension is recorded per case |
| **Small** | Differences are minor and of a kind known to have little effect (see the evidence table) |
| **Medium** | The intended use goes beyond the data on this dimension, but similar cases are present |
| **Large** | A level of the intended use is absent from the data (a device, a setting, a population), or the evidence table shows a large effect for this kind of change |
| **Unknown** | The dimension is not recorded, so the gap cannot be judged; treat as medium at least |

Evidence from JR Anchored cases, as a guide to typical sizes:

| Change | Observed effect | Case |
| --- | --- | --- |
| Another recording device, same model | AUROC kept (0.98–0.99), sensitivity at the home threshold fell from 0.95 to 0.57–0.83, and to 0.20–0.33 on one device | ECG AF, PTB-XL |
| Another operator, same machine | Error 1.3–1.5 times the home error | Fetal ultrasound planes |
| Another operator and machine | Error 2–2.5 times the home error | Fetal ultrasound planes |
| Another country | 6-way error 9 % to 69 % per country, against 5 % at home | Fetal ultrasound planes, Africa |
| Another light mode, same hospital | Dice 0.73 → 0.40 | Polyp segmentation, PolypDB |
| Video frames instead of selected stills | Dice 0.72 → 0.41 | Polyp segmentation, PolypGen |
| Another hospital | Dice 0.40–0.73 across ten sets, against 0.82 at home | Polyp segmentation |
| Too few positives at home (11) | Threshold 0.54 in one training run, 0.95 in the next | ECG AF, PTB-XL |

## 3. What the existing data shows

> Paste the "Findings" section of the `jrc_dom_profile` report, and add one line per finding on what it means for this device.

| Data profile finding | Consequence for the validation |
| --- | --- |
| [e.g. "device 'X' and site '0' almost coincide"] | [e.g. "a result for device X cannot be told apart from site 0; collect device X at another site"] |

## 4. Fields to record per case

Every validation case carries these fields. Use pseudonymised identifiers and roles, not names.

| Field | Dimension | Why |
| --- | --- | --- |
| Patient identifier (pseudonymised) | All | Count patients; keep each patient in one split only |
| [device make, model, firmware] | 1 | |
| [settings] | 1, 2 | |
| [operator role or pseudonymised ID] | 3 | |
| [age band, sex, other case-mix fields] | 4 | |
| [site identifier] | 5 | |
| [label source: who decided the truth] | 6 | |
| [quality flag] | 1–3 | |

## 5. Conclusions

For every dimension with weight *medium*, *large* or *unknown*, choose one:

- **Narrow the claim:** leave that level out of the intended use, for example name the device models.
- **Widen the data:** collect validation cases that cover it, with the field recorded.
- **Accept with a run-time check:** stop out-of-domain cases at use, for example by reading device metadata. The check itself must then be validated (stage 2).

| Dimension | Weight | Decision | Action and owner |
| --- | --- | --- | --- |
| [1. Device] | [large] | [widen the data] | [collect 3 most-used cart models; owner] |

## 6. Sign-off

| Role | Name | Date |
| --- | --- | --- |
| Prepared by | | |
| Clinical reviewer | | |
| Approved by | | |
