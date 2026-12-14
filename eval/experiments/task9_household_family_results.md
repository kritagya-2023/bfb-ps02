# Task 9: fake-household rings in the generator and the evaluation suite

Reproduce:

    git worktree add /tmp/wt6 3931820; git worktree add /tmp/wt7 e6384b5
    python eval/run_suite.py --work /tmp/suite --entry task6=/tmp/wt6/run.py --entry task7=/tmp/wt7/run.py --entry task8=run.py

## What was added

* `gen/generate.py`: family `household_cells`, opt-in for either profile (`--add-families household_cells`). A ring is
  2-4 cells; each cell is 3-4 people on one phone with one surname and one pin, own SIMs, accounts and branches,
  applying within about 30 hours. Per ring the generator draws how well the cells coordinate:
  * amounts: one amount (2 in 5), near-equal (2 in 5: +-15% on the foreign profile; on the default profile's tiered
    amount menu, the same tier or the next one up), or unrelated (1 in 5);
  * cell start spread: within 24 h (1 in 2), 36 h or 96 h.
  Requesting the family also adds **honest look-alikes**: 0.8% of honest groups become a family of 3-4 on one phone
  applying within 48 h with their own amounts (about 35-40 per file), so the family is never the only kind of household
  burst in the data.
* Nothing changes unless the family is requested: the default and foreign outputs are byte-identical to before (the
  committed `testcases/` and the 6 other evaluation datasets were checked; new tests pin the default and foreign
  files).
* `eval/run_suite.py`: builds the standard datasets (default d7/d11/d23/d42, foreign f101/f202/f303, and the same
  seven with household_cells: hd7 ... hf303), scores one or more entries with the official metric, and prints a per-family
  table pooled over datasets.

## Results (21 datasets, three detector versions)

Datasets without the new family: Task 7 and Task 8 are identical everywhere (Task 8 only acts on household cells).

| data | Task 6 | Task 7 | Task 8 | app recall T8 | ring P T8 | ring R T8 |
| --- | --- | --- | --- | --- | --- | --- |
| hd7 | 87.3 | 95.2 | 97.9 | 1.000 | .979 | .938 |
| hd11 | 87.1 | 93.7 | 96.7 | .989 | .944 | .944 |
| hd23 | 84.9 | 92.3 | 94.4 | .959 | .970 | .889 |
| hd42 | 78.0 | 87.9 | 94.4 | .930 | 1.000 | .917 |
| hf101 | 77.7 | 80.2 | 80.2 | .982 | .511 | .733 |
| hf202 | 70.7 | 77.6 | 77.6 | .974 | .424 | .733 |
| hf303 | 74.4 | 77.2 | 79.4 | .968 | .471 | .767 |

household_cells family, pooled over its 41 rings (app recall at 2% FPR / ring recall):
Task 6 0.92 / 0.68, Task 7 0.87 / 0.20, Task 8 0.93 / 0.61. All other families are unchanged between Task 7 and 8.

Reading:
* Task 6 (no household discount) finds 68% of these rings, because every cell was flagged and the Task 6 merge joined
  co-timed cells, even with unrelated amounts. But it also flags every honest look-alike (ring precision .49-.56 on
  default data), so its totals are the lowest.
* Task 7 removes the honest look-alikes and with them most of the rings (ring recall .20).
* Task 8 brings ring recall back to .61 while keeping the honest look-alikes out (no honest ring ids at all on the four
  default household datasets).

Which household_cells rings Task 8 misses (by the ring's actual amount spread and cell start spread):

| profile | linkable (band <= 1.35, starts within 24 h) | slower cells | near-equal but band > 1.35 | unrelated amounts |
| --- | --- | --- | --- | --- |
| default (26 rings) | 11 / 11 found | 4 / 4 | 1 / 3 | 0 / 8 |
| foreign (15 rings) | 4 / 5 | 3 / 7 | - | 2 / 3 |

## Finding: foreign name formats break the household rules

On the foreign household datasets, 32-88 honest rows per file get a ring id, almost all from honest look-alike
families flagged as "unrelated people used the same phone". The foreign profile writes 20% of names initial-first
("C. Ajay") and 10% surname-first ("Reddy Deepa"); the detector takes the second token as the surname, so one family
appears to have two or three surnames. `family_burst` (Task 7) then does not apply and `strangers_on_phone` (Task 5)
does. The same mismatch costs ring recall on the foreign household_cells rings. This existed before Task 9; the new
family is what made it visible, because the foreign profile's own families apply weeks apart.

## Limitations

* `testcases/` (our submitted set) does not include the new family: changing the submitted test set is a team decision.
* The near-equal amounts and spreads are our guesses at how a ring would coordinate; the detector's Task 8 thresholds
  were chosen before this family existed, but by the same people, so this is not an independent test.
* Honest look-alike rate (0.8% of honest groups) is a guess.
