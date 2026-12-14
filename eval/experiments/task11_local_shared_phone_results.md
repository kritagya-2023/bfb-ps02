# Task 11: choosing the next improvement — phones shared within one district

Task 11 was open-ended: find the most valuable next improvement, try candidate fixes, and implement the best one
without significant regressions elsewhere. The baseline is commit 159ed7b (Task 10).

Reproduce:

    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task11_local_shared_phone_experiment.py --work /tmp/suite

Unless stated otherwise, every number below is a mean over the datasets in each scenario: `d` covers the 4 default
datasets and `f` covers the 3 foreign ones. The columns are:

* **total**: the official score
* **rec**: application recall at 2% FPR
* **P / R**: ring precision / ring recall
* **hon ids**: honest applications given a ring id

## 1. Where points are lost (verified)

| profile | total, 159ed7b | main losses |
| --- | --- | --- |
| default (d7/d11/d23/d42) | 98.1 – 99.7 | almost none |
| default + household_cells | 94.4 – 97.9 | household_cells ring recall 0.61 |
| foreign (f101/f202/f303) | 90.3 – 93.8 | device_rotation: app recall 0.88, ring recall 0.13 |
| foreign + household_cells | 87.6 – 91.2 | device_rotation, household_cells ring recall 0.73 |

The generated data is close to the ceiling on the default profile. Two areas have room left:

* **Foreign profile:** most of the loss comes from `device_rotation` rings.
* **Honest probes:** these are the shared-phone scenarios that the generator does not contain. With hard honest rows
  plus untuned honest families (`otherfam`), Task 10's format-aware probe still gave **57–59 honest applications a
  ring id** on each dataset (d 90.4, f 82.6).

Real data will contain many honest shared phones. The second area is therefore the larger risk for the judged test
set, and the one that was chosen.

## 2. Candidates tried and rejected

### 2a. Linking phones used by strangers in the same week (aimed at device_rotation)

A device_rotation ring spreads its people over several phones, and each phone is used by 2–3 unrelated people in
one week. The tried fix linked such phones whenever they were active over the same days, then scored them as one
group. The table compares the best variant with the base detector.

| scenario | base | linked (w = 2.0) |
| --- | --- | --- |
| f-gen | 91.9 | 92.6 – 95.2 |
| d-shared3 (honest: 40 phones × 3 unrelated people, one week) | 95.4 (18 hon ids) | 87.0 – 87.3 (106 – 113) |
| f-shared3 | 85.5 | 78.5 – 84.1 |
| f-hard+shared3 | 84.8 | 76.0 – 80.6 |

On the honest stress probe, linking gives up 3–8 points and adds about 100 honest ring ids. A safer variant
changed ring ids only and only for already-flagged phones. It gained nothing (f-gen 91.9 → 91.9).

**Conclusion:** with the fields available, a rotation ring looks the same as a set of honest shared phones that happen
to be busy in the same week. The fix was rejected.

### 2b. Relaxing the Task 6 fragment merge

The tried variants dropped the amount-level check, dropped the time-span check, or added an "application rhythm"
similarity. The best variant (`noamt`) moved the scores as follows:

* f-gen: 91.9 → 92.1
* f-household-gen: 89.0 → 90.5
* d-cells: 92.0 → 92.2
* everything else: ±0.2

The rhythm variants were worse (f-cells 86.4 → 85.9). The gain is small, and the amount check was a deliberate
false-merge guard in Task 6, so this was rejected.

## 3. Chosen: `local_shared_phone`

### Root cause

`strangers_on_phone` (Task 5, +1.5) fires whenever one phone is used by people with two or more surnames within a
week. Honest cases trip it too:

* a household with a member who kept a different surname (the Task 7 limitation);
* a neighbour, a shopkeeper or a local agent helping 3–6 people from the same area apply on their phone.

Both look like "strangers on a phone", but everyone involved lives in **one district**. A rotation ring recruits
people from wherever it can.

### Rule (weight −2.5)

The rule fires only when every condition below holds:

* `strangers_on_phone` fired;
* the group has 3 or more people;
* every application's pin code has the same first 3 digits (one district);
* each person applied once (`len(idx) == n_people`);
* no payout account is shared between people;
* no SIM is shared between people.

Strangers from different districts, a shared account, a shared SIM or a repeat applicant all keep the full weight.

### Results: probes

Each cell reads "before → after".

| scenario | total | ring P | hon ids |
| --- | --- | --- | --- |
| d-otherfam | 90.4 → **98.9** | 0.629 → 0.970 | 59.2 → **0.0** |
| f-otherfam | 82.6 → **91.7** | 0.534 → 0.898 | 57.3 → **0.3** |
| d-cells (Task 8 probe) | 92.0 → **99.1** | 0.690 → 0.977 | 59.2 → 0.0 |
| f-cells | 86.4 → **93.6** | 0.638 → 0.926 | 57.3 → 0.3 |
| d-agents-local (new: 40 agent phones, 3–6 neighbours each) | 95.8 → **98.7** | 0.847 → 0.964 | 18.5 → 1.5 |
| f-agents-local | 87.9 → **91.6** | 0.771 → 0.888 | 17.7 → 2.3 |
| d-hard+agents-local | 96.2 → 98.5 | 0.864 → 0.955 | 21.5 → 3.8 |
| f-hard+agents-local | 88.2 → 91.7 | 0.787 → 0.898 | 18.7 → 0.3 |
| gen, hard, d-household-gen, shared3, agents-random-pins (both profiles) | unchanged | unchanged | unchanged |
| f-household-gen | 89.0 → 88.9 | 0.834 → 0.841 | 2.7 → 2.7 |

In the cells probes, the household-cell rings are still all caught: application recall and ring recall stay at
1.00 / 1.00.

### Results: evaluation suite (`eval/run_suite.py`, all 14 datasets)

Before is 159ed7b; after is this commit.

* **12 datasets:** identical.
* **hf101:** 88.3 → 87.3. One household_cells ring (4 rows) is lost.
* **hf202:** 87.6 → 88.2. One ring is lost, but ring precision rises.
* **household_cells**, pooled: ring recall 0.66 → 0.63; application recall stays at 0.93.

### Weight sweep

| weight | d-otherfam | f-otherfam | d-agents-local |
| --- | --- | --- | --- |
| 1.5 | 90.4 | 82.6 | 96.1 |
| 2.0 | 98.5 | 91.1 | 98.5 |
| **2.5** | **98.9** | **91.7** | **98.7** |
| 3.0 | 98.9 | 91.7 | 98.7 |

* 1.5 is too weak to undo `strangers_on_phone` together with the burst rules.
* 2.0 leaves a few honest groups flagged.
* 3.0 changes nothing more except f-cells (93.6 → 93.8).

We kept 2.5, the smaller of the two equivalent weights.

Requiring 80% of pins in one district instead of all of them gave the same results. We kept "all", which is
stricter and easier to explain.

## 4. Trade-offs and limitations (verified unless marked)

* **Evasion cost.** A rotation ring that knows this rule could give all its members addresses in one district. We
  simulated this on the foreign datasets (`f-evasion-rotation-local`):
  * total: 91.9 → 87.7
  * device_rotation application recall: 0.88 → 0.33
  * device_rotation ring recall: 0.13 → 0.00

  Rotation rings were already hard to separate from honest shared phones (2a). The rule makes them easier still to
  hide, at the price of a consistent address story. We judged this acceptable against 57–59 honest ring ids per
  dataset, but it is a real trade-off.
* **Agents whose customers keep scattered addresses.** These are still flagged: agents-random-pins scores the same
  before and after (d 94.9, f 84.2, with 23 honest ring ids). The district check cannot help when addresses really
  are scattered. Telling such an agent from a rotation ring needs a signal we do not have (2a).
* **household_cells dip on foreign data (hf101, hf202).** We examined the lost rings. Each is a fake household
  surnamed Yadav, with some members written as "Y. Ramesh". The surname initial "Y" should join "Yadav", but the
  Task 10 initial check compares the initial with the *phonetic skeleton* of the surname. The skeleton of "yadav" is
  "idv", so "Y" does not match and the household was read as strangers. Before this task, the ring was caught only
  because of that misreading; now the household is read as local and discounted.
  * The same bug affects surnames starting with W, Z, Q, X or Ph.
  * Fixing it (comparing the initial with the surname's first letter) changes no number in this file, because the
    district rule already discounts those groups.
  * It was left for a separate task, so that this commit stays limited to one rule.
* **Assumption.** We assume a 3-digit pin prefix stands for "one district". It is the postal sorting district in
  India, but it varies in size.

## 5. Tests changed

The rule deliberately changes one behaviour: strangers who all live in one district are no longer a ring on their
own. Three existing tests built their strangers in a single pin. Their pins were moved to different districts so
that they still test what they were written for:

* `tests/test_phone_rotation.py::test_rotation_pool_is_flagged`
* `tests/test_family_burst.py::test_different_surnames_are_not_a_household`
* `tests/test_name_formats.py::test_strangers_in_mixed_formats_still_flagged`

The new tests are in `tests/test_local_shared_phone.py`:

* A local agent phone and a married-in household are not rings. Both of these tests fail on 159ed7b.
* Strangers from three districts, a shared account and a shared SIM are still rings.
* The rule needs three people. Two strangers on one phone were never a ring on their own (Task 5), and they are
  still not one.
