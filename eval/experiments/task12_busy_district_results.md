# Task 12: busy-district guard for local shared phones, and the surname-initial fix

**Baseline:** commit 7d21f8b (Task 11).

**Background:** after Task 11, the team asked for a review of the one-district rotation trade-off. That review
compared a household-only rule, several guard windows and thresholds, and linking the phones into one ring (see
"Rejected variants"). The team approved the busy-district guard "g2_0" together with the surname-initial fix.

**Reproduce:**

    git show 7d21f8b:detector/core.py > /tmp/core_task11.py
    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task12_busy_district_experiment.py --baseline /tmp/core_task11.py --work /tmp/suite

**How to read the tables:** numbers are means over the datasets of a profile. d means default, f foreign, and hd/hf
the household versions. "Hon ids" counts honest applications that were given a ring id.

## What changed in `detector/core.py`

1. **Surname-initial fix (`surname_set`).**
   * An initial such as "Y." now joins a full surname that starts with the same letter as written.
   * Before, the initial was compared with the surname's phonetic skeleton. The skeleton of "yadav" is "idv", so "Y."
     never joined Yadav. The same happened with W, Z, Q, X and Ph surnames.
   * Person resolution (`tok_match`) already compared raw letters and is unchanged.
2. **Busy-district guard (`busy_districts`, `BUSY_DISTRICT_PHONES = 2`).** This is a pre-pass before scoring.
   * **What it looks for:** "local stranger phones". These are groups where `strangers_on_phone` fires and every pin
     is in one 3-digit district.
   * **When it acts:** a phone counts as busy when at least 2 other local stranger phones in the same district are
     active over overlapping days. That means 3 or more such phones at once.
   * **What it does:** busy phones do not get the Task 11 `local_shared_phone` discount. They are scored exactly as
     before Task 11.
   * **What it leaves alone:** no weight changed, and no phones are linked into rings.

The code reproduces the experiment variant "g2_0 + fix" row for row: scores and ring ids are identical on all 73
scenario datasets of the review.

## Results against Task 11

### Evaluation suite (`eval/run_suite.py`, 14 datasets)

All 14 datasets are identical to Task 11 (`task11` against `after`), and so is every per-family number.

### Stress tests and probes

Rows marked "unchanged" score the same for Task 11 and Task 12.

| scenario | Task 11 | **Task 12** | before Task 11 (159ed7b) |
| --- | --- | --- | --- |
| f rotation with one-district addresses: total | 87.7 | **90.6** | 91.9 |
| f rotation with one-district addresses: rotation app recall | 0.33 | **0.74** | 0.88 |
| f every ring with one-district addresses: total | 87.3 | **90.3** | 91.4 |
| hf every ring with one-district addresses: total | 85.7 | **87.8** | — |
| hf every ring with one-district addresses: rotation app recall | 0.26 | **0.70** | — |
| d / hd every ring with one-district addresses | 99.1 / 95.9 | **unchanged** | — |
| otherfam (married-in households), d / f hon ids | 0 / 0.3 | **unchanged** | 59 / 57 |
| cells probe, d / f hon ids | 0 / 0.3 | **unchanged** | 59 / 57 |
| agents-local (40 helper phones, spread out), d / f hon ids | 1.5 / 2.3 | **unchanged** | 18.5 / 17.7 |
| hard + agents-local, d / f | 98.5 / 91.7 | **unchanged** | 96.2 / 88.2 |
| **agents-dense** (40 helper phones in 4 districts within 4 weeks): d total | 98.9 | **96.2** | 95.5 |
| agents-dense: f total | 91.9 | **88.0** | 87.2 |
| agents-dense: d / f hon ids | 0 / 0.3 | **17 / 17.3** | 28 / 28.3 |
| gen, hard, household-gen, shared3, agents with scattered pins | — | **unchanged** | — |

### Threshold sweep

| `BUSY_DISTRICT_PHONES` | f rotation-local app recall | agents-dense hon ids (d / f) | f cells hon ids | f otherfam hon ids |
| --- | --- | --- | --- | --- |
| 1 | 0.79 | 25 / 25.3 | 4.3 | 2.3 |
| **2** | **0.74** | **17 / 17.3** | **0.3** | **0.3** |
| 3 | 0.37 | 6 / 6.3 | 0.3 | 0.3 |

* A threshold of 1 adds little recall, and it starts flagging married-in households and cells again.
* A threshold of 3 loses most of the gain.

### Surname-initial probe

The probe is an honest family of 3 on one phone within a day and one pin, with one member written "Y. Ramesh".

| detector | max score | ring id? |
| --- | --- | --- |
| Task 10 | 0.81 | ring |
| Task 11 | 0.27 | no ring (masked by the district rule) |
| **Task 12** | **0.14** | **no ring** |

A Wani family behaves the same way. A Kumar family (the control) scores 0.14 throughout.

**How the two changes interact.** Without the fix, such a family reads as a third "stranger phone" in its district.
If two honest helper phones are active nearby at the same time, all three are flagged. With the fix it is a
household and does not count towards a busy district.

Unit test `test_family_with_surname_initial_does_not_make_a_district_busy` covers this case. It fails when the old
`surname_set` is restored.

The fix on its own ("noguard" in the experiment output) changes no suite or stress number. It is a correctness fix
for real names, and it is what keeps the guard from counting such families.

## Limitations

**Verified on our probes:**

* **Rotation app recall is still below its pre-Task 11 level** for rings with one-district addresses: 0.74 now,
  0.88 before Task 11. Ring recall for rotation stays at 0–0.07, as it was before Task 11 (0.13 at most). The
  guard only withdraws a discount; it does not link phones into rings.
* **Densely packed honest helpers lose part of the Task 11 fix.** About 10 helper phones per district per month,
  active in the same weeks, bring back 17 of the 28 pre-Task 11 honest ring ids. This is the price of the recovered
  rotation recall. In the review, every guard window and threshold traded the two at about the same rate.
* **One-district rings that use only one or two phones at a time are not caught by the guard.** A single phone used
  by 3 local strangers, each with their own SIM and account, is indistinguishable from an honest helper's phone in
  our fields.

**Assumptions:**

* A 3-digit pin prefix is one district.
* Honest helper phones in one district rarely overlap in time. Our generator has only 42 district prefixes, which
  makes overlaps more common than they would be across India's several hundred.

## Rejected variants (from the review)

* **household only:** discount only exact-pin, shared-surname households. This recovers rotation fully (app recall
  0.88), but the local-helper fix is lost (agents-local back to 18.5 / 17.7 honest ids).
* **tighter time windows:** starts and ends within 1–3 days of each other. These sit on the same trade-off curve.
  With a 2-day window, rotation-local app recall is 0.43 and agents-dense has 5 honest ids; with a 3-day window,
  0.55 and 11.
* **linking busy phones into one ring:** no ring-recall gain, and 65 honest ids on agents-dense.
