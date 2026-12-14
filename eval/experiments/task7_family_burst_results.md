# Task 7: honest families applying together from one phone

Reproduce with `eval/experiments/task7_family_burst_experiment.py` (datasets as in
`task6_ring_reconstruction_compare.py`). "base" = the detector at the end of Task 6 (commit 3931820).

## Root cause

An injected honest family (three people, one surname, one pin code, one phone, own SIMs and accounts, applying
within two days) forms one union-find group whose score is exactly on the cut-off:

    base -4.0 + burst_people 3.0 + device_multi_people 1.0 = 0.0  ->  s = sigmoid(0) = 0.5  ->  ring id (s >= 0.5)

The rule that already discounts families, `family_device` (-1.8), only fires when the group is spread over more
than 72 hours, so a family applying together in a burst gets no discount. The reported score is 0.5 × 0.99 + tie
breaker = 0.495, which is why these rows also made up all of the "ring id but score < 0.5" rows found in Task 6.

Across all 14 runs of Task 6, 179 honest groups scored within 0.5 of the cut-off; 171 were exactly this pattern,
8 were the same pattern plus `high_amount`. No true-ring group in our data has one surname and one pin code, so
the evasion cost of any family discount had to be measured with probes (below).

## Candidates (means over datasets: d = 4 default, f = 3 foreign)

| candidate | idea |
| --- | --- |
| A_strict | give a ring id only when s > 0.5 (breaks the exact tie; scores unchanged) |
| B0_family_any_span | drop the "> 72 h" condition from family_device / family_sim |
| B6 | new rule `family_burst` -1.8: burst on a shared phone or SIM, 2-4 people, one surname, one pin, no shared account, each person once |
| **B7 (chosen)** | as B6 but phone only: not when a SIM is shared by 2+ people |
| B8 | as B7 but households of at most 3 |

(Weights 1.0, 1.5 and 3.0 were also tried in a first round: 1.8, the existing family_device weight, was as good as
3.0 on honest data and better under mimicry; 1.0 and 1.5 left some families above the 2% FPR threshold.)

Total score / application recall / ring precision / ring recall / honest rows with a ring id:

| scenario | base | A_strict | B0 | B6 | **B7** | B8 |
| --- | --- | --- | --- | --- | --- | --- |
| d as generated | 98.5 / .999 / .954 / .988 / 1.5 | 98.7 | 98.9 | 98.9 | **98.9 / .999 / .970 / .988 / 0** | 98.9 |
| d + hard honest | 89.0 / .999 / .574 / .988 / 76.5 | 98.3 | 98.9 | 98.9 | **98.9 / .999 / .970 / .988 / 0** | 98.9 |
| d + other families | 84.2 / .986 / .409 / .988 / 201.5 | 89.4 | 90.4 | 90.4 | **90.4 / .999 / .629 / .988 / 59.2** | 86.4 |
| f as generated | 91.9 / .983 / .898 / .813 / 0.3 | 91.6 | 91.9 | 91.9 | **91.9 / .983 / .898 / .813 / 0.3** | 91.9 |
| f + hard honest | 79.6 / .934 / .504 / .813 / 75.3 | 88.0 | 91.9 | 91.9 | **91.9 / .981 / .898 / .813 / 0.3** | 91.9 |
| f + other families | 70.1 / .841 / .337 / .787 / 200.3 | 74.7 | 82.6 | 82.6 | **82.6 / .981 / .526 / .813 / 59.3** | 71.6 |
| d mimicry (evasion) | 98.5 / .999 / .954 / .988 | 98.7 | 98.9 | 99.1 | **99.1 / .999 / .977 / .988** | 99.1 |
| f mimicry (evasion) | 85.5 / .861 / .896 / .800 | 81.9 | 81.7 | 84.3 | **86.7 / .862 / .958 / .787** | 86.4 |
| d household cells (evasion) | 84.9 / .999 / .551 / .847 | 92.8 | 92.8 | 92.8 | **92.8 / .999 / .963 / .752** | 92.8 |
| f household cells (evasion) | 76.8 / .947 / .483 / .695 | 84.0 | 85.2 | 85.2 | **85.2 / .965 / .898 / .581** | 85.2 |

"Other families" are honest families that were **not** used to choose the rule: 20 families of 4 within two days,
20 triples where one member has a different surname, 20 triples spread over three days.

Why B7:
* A_strict removes most honest ring ids but leaves the scores at 0.495, so on foreign data the families still sit
  above the 2% FPR threshold (f + hard application recall stays .934), and under mimicry it loses every sim_recycler
  ring (ring recall 0).
* B0 and B6 fix the families as well as B7, but also discount rings that share a SIM: under mimicry sim_recycler
  ring recall falls from 1.00 to 0.00 (B0) or 0.40 (B6). B7 leaves it at 1.00.
* B8 (at most 3 people) misses honest families of 4 (139 honest ring ids left instead of 59).

## Before / after (B7, every run)

| run | total | app recall | ring P | ring R | honest ring ids | ring id & score < 0.5 |
| --- | --- | --- | --- | --- | --- | --- |
| d7 | 98.1 → 98.1 | 1.000 → 1.000 | .974 → .974 | .950 → .950 | 0 → 0 | 0 → 0 |
| d7 +hard | 88.8 → 98.1 | 1.000 → 1.000 | .603 → .974 | .950 → .950 | 75 → 0 | 75 → 0 |
| d11 | 98.9 → 99.7 | .995 → .995 | .968 → 1.000 | 1.000 → 1.000 | 3 → 0 | 3 → 0 |
| d11 +hard | 89.2 → 99.7 | .995 → .995 | .577 → 1.000 | 1.000 → 1.000 | 78 → 0 | 75 → 0 |
| d23 | 98.4 → 98.4 | 1.000 → 1.000 | .938 → .938 | 1.000 → 1.000 | 0 → 0 | 0 → 0 |
| d23 +hard | 88.2 → 98.4 | 1.000 → 1.000 | .526 → .938 | 1.000 → 1.000 | 75 → 0 | 75 → 0 |
| d42 | 98.4 → 99.2 | 1.000 → 1.000 | .938 → .968 | 1.000 → 1.000 | 3 → 0 | 0 → 0 |
| d42 +hard | 89.7 → 99.2 | 1.000 → 1.000 | .588 → .968 | 1.000 → 1.000 | 78 → 0 | 72 → 0 |
| f101 | 91.4 → 91.4 | .988 → .988 | .920 → .920 | .760 → .760 | 0 → 0 | 0 → 0 |
| f101 +hard | 80.6 → 91.1 | .971 → .982 | .523 → .920 | .760 → .760 | 75 → 0 | 75 → 0 |
| f202 | 90.6 → 90.6 | .986 → .986 | .852 → .852 | .800 → .800 | 1 → 1 | 6 → 6 |
| f202 +hard | 76.2 → 90.6 | .879 → .986 | .489 → .852 | .800 → .800 | 76 → 1 | 75 → 6 |
| f303 | 93.8 → 93.8 | .975 → .975 | .923 → .923 | .880 → .880 | 0 → 0 | 0 → 0 |
| f303 +hard | 82.0 → 93.8 | .951 → .975 | .500 → .923 | .880 → .880 | 75 → 0 | 69 → 0 |

With the hard honest rows added, every dataset now scores within 0.3 of its as-generated score. The 3 natural
honest ring ids in d11 and d42 were also families of this kind. Ring recall is unchanged in all 14 runs, and no
application score of a true-ring member moved down enough to fall below the threshold (application recall is
equal or higher everywhere). Organiser checker on `testcases/`: 98.1 before and after (it contains no such family).

## Fraud-ring evasion

* **Mimicry** (every ring's members take one surname and one pin): no loss on default data; on foreign data the
  total rises (85.5 → 86.7), ring precision rises, and ring recall falls 0.800 → 0.787. Per family, only one
  device_rotation ring loses its ring id (device_rotation ring recall 0.13 → 0.07); app recall is unchanged.
* **Household cells** (the exact shape the rule discounts: 10 extra rings of three 3-person "families" each, one
  phone per cell, own accounts, within two days): this is the real cost. Before, 40% of these rings got a correct
  ring id; after, none do, because each cell now scores ~0.14 and is no longer merged by Task 6. Their applications
  are still mostly above the 2% FPR threshold (app recall 1.00 on default, 1.00 → 0.90 on foreign; one f202 run
  0.70), because the threshold is set by honest rows that score lower. At the level of one phone, such a cell is
  indistinguishable from an honest family on the fields we have; to evade, a ring must also keep every cell to 4
  people, use a separate account and SIM per member, and share a surname and pin in each cell, which limits how
  many loans it can take per phone.

## Limitations

* A family where one member has another surname (married in) is not covered: 57-60 honest ring ids remain in the
  "other families" runs. Checked on d7 and f202: all of them come from those triples (some joined in pairs by the
  Task 6 merge), except the one honest ring id f202 already had before.
* Rings built from household-sized cells lose their ring ids (above).
* All of this is measured on our own synthetic data and probes; the probes were written by us after looking at the
  rule, so they test the cases we thought of, not real-world behaviour.
