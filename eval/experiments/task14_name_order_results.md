# Task 14: one person, many phones, with the name written in different orders

**Baseline:** commit 90218b8 (Task 13).

**Status:** this is the last detector change before the freeze.

**Reproduce:**

    git show 90218b8:detector/core.py > /tmp/core_task13.py
    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task14_name_order_experiment.py --baseline /tmp/core_task13.py --work /tmp/suite
    python eval/experiments/task12_busy_district_experiment.py --baseline /tmp/core_task13.py --work /tmp/suite
    python eval/experiments/task13_hub_identifiers_experiment.py --baseline /tmp/core_task13.py --work /tmp/suite

## The blind spot

**What happened.** Person resolution compared (first, last) name tokens in the order they were written. One identity
applying from many phones as "Ramesh Yadav", "Yadav Ramesh", "Ramesh Kumar Yadav" and "Y. Ramesh" (same DOB) was
therefore split into several people.

**Why it mattered.** This is the problem statement's own attack, and surname-first and initial-first names are common
in India.

**Background.** Task 10 had turned names round only for the household and stranger rules.

## The change

`same_person` now also accepts a match with one of the two names turned round. Nothing else about matching changed:

* Each token must still match (`tok_match`).
* `resolve_people` still requires a blocking DOB key (same DOB, ±1 day, or day and month swapped).
* A fuzzy match must still fall within `FUZZY_WINDOW_DAYS = 7` days.

## Results against Task 13

### The attack

The probe injects 10 identities, each applying 4–6 times from a fresh device, SIM, account and address. The table
shows that identity's application recall and ring recall.

| variation | days | default: Task 13 → after | foreign: Task 13 → after |
| --- | --- | --- | --- |
| word order, middle name, initial | 3 | 0.96 / 0.20 → **1.00 / 1.00** | 0.96 / 0.20 → **1.00 / 1.00** |
| word order, middle name, initial | 21 | 0.90 / 0.00 → **0.98 / 0.70** | 0.90 / 0.05 → **0.98 / 0.70** |
| exact, spelling, DOB typo, spelling + DOB | 3 and 21 | unchanged | unchanged |

### The rest of the evaluation

* **Evaluation suite (14 datasets):** 13 are identical. hf101 goes from 87.5 to 87.4, and device_rotation application
  recall pooled over the suite from 0.90 to 0.89.
* **Fresh holdout (17 unseen datasets from the final review):** 16 are identical. f501 goes from 91.0 to 90.2, as
  explained below.
* **Honest probes (Tasks 7–12):** every total is unchanged except two:
  * f hard+agents-local: 91.7 → 91.4;
  * f-cells: 93.6 → 93.5.

  Honest ring ids rise by 0.2 on the default probes, by 0.7 on f household-gen, and by 2.0 on f hard+agents-local.
* **Task 13 stresses:** every total is unchanged except d ring-at-csc, which goes from 89.4 to 89.2. Honest ring ids
  rise by 0.2 on the default stresses.
* **Unit tests:** 4 new tests. Two of them fail on Task 13:
  * `test_name_written_the_other_way_round`;
  * `test_turned_round_name_with_same_dob_is_one_person`.

  The other two guard against over-matching:
  * turned-round family members are still different people;
  * a turned-round name with another DOB is another person.
* **Checker:** passes at 98.1 and is deterministic.

### Why f501 dropped

An honest repeat borrower, "R. Pankaj" (DOB 1996-05-16, 3 applications), now matches a ring member, "Pankaj
Rajbongshi", who has the same DOB and applied 7 days later.

* Read with the surname initial first, the two names are compatible.
* With an identical DOB, a human analyst would also treat them as probably the same person.
* The generator's small name pool made this coincidence possible.

The merge pulled the honest person's 3 applications into a flagged ring, which raised the 2%-FPR threshold.

## Limitations

* A DOB typo spread over 3 weeks is still only partly reunited (ring recall 0.50–0.55). That needs a wider fuzzy
  window, which would reopen bug B3 (Task 2).
* Turned-round matching makes accidental merges slightly more likely when people share a first name, a surname
  initial and a DOB within a week. In the evaluation above this happened once: in 1 of 17 fresh datasets and none of
  the 14 suite datasets.
