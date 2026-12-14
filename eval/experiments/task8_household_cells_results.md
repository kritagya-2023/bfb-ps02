# Task 8: rings that hide as several household-sized cells

Reproduce with `eval/experiments/task8_household_cells_experiment.py` (datasets as in
`task6_ring_reconstruction_compare.py`). "base" = end of Task 7 (commit e6384b5).

## The problem

Task 7 discounts a household on one phone (`family_burst`). A ring can exploit that by splitting into cells that each
look like a household: 3-4 people, one phone, one surname, one pin, own SIMs and accounts, applying within two days.
In Task 7 such probe rings lost their ring ids. Re-measured here with the untuned honest families also present
(hard+otherfam), the damage is larger than Task 7 reported: their **application** recall is also low (0.03 default,
0.01-0.17 foreign), because the extra honest families push the 2% FPR threshold above the cells' score of ~0.14.

## Which signals separate ring cells from honest families

Fields available per application: time, name, DOB, pin, device, SIM, account, IFSC, amount, channel. Measured on
honest household cells (hard honest + untuned families, about 66 per dataset) against cells of the same probe ring
(+-15% amounts, 40 h window):

| pair condition | honest pairs (of ~2,100) | same-ring pairs (of 30) |
| --- | --- | --- |
| first applications within 48 h | 93-111 | 30 |
| ... and all amounts of both cells within a 1.35 band | 25-38 | 30 |
| ... and the exact same median amount | 0-15 | 0-2 |
| ... and same 3-digit pin prefix | 0-5 | 0-2 |
| ... and same bank (IFSC prefix) | 35-83 | 15-25 |

Timing alone links far too many honest families. Amount agreement over *every* member of both cells is the strongest
signal we have (an honest family's three amounts are independent), and with a 24 h start window it removes every
honest link in the controls. Pin prefix and bank say nothing in our data (the probe does not inject them, and honest
banks are concentrated), so they are not used. DOB, names and IDs carry no coordination in a ring that is careful.

## Candidates

| name | rule |
| --- | --- |
| pair_s24_b1.35 | link two cells whose first applications are <= 24 h apart, all amounts within a 1.35 band, similar channel mix; ring ids only |
| pairU_s24_b1.35 | as above, then score the linked cells as one group with the ordinary rules (ring id only if >= 0.5) |
| pairU_s48_b1.35 | 48 h start window |
| core2U_s48_b1.35 | require every cell to link to 2+ others (needs 3+ coordinated cells) |
| pairU_s24_b1.6_r1e-3 | wider amount band, with the rarity guard |
| **pairU_s24_b1.35_r1e-3 (chosen)** | pairU_s24_b1.35 plus a rarity guard: amount agreement only counts if (share of all applications in that band)^(members-1) <= 0.001 |

The rarity guard matters when most applicants ask for the same few amounts (product tiers). The control
"hard+otherfam+tiers" sets every honest amount to 5000 / 10000 / 2000: without the guard, honest families are linked
(+5 to +7 honest ring ids, foreign application recall .920 -> .887); with it, nothing changes.

## Results (means; d = 4 default datasets, f = 3 foreign)

Total / app recall / ring P / ring R / honest ring ids; for probes, then the probe rings' app recall / ring recall.

| scenario | base | pair (ids only) | pairU s24 | pairU s48 | core2U | pairU b1.6 r | **chosen** |
| --- | --- | --- | --- | --- | --- | --- | --- |
| d gen, hard, hard+otherfam | identical | identical | identical | identical | identical | identical | **identical** |
| d tiers (honest) | 90.7 / 60.2 | 90.4 / 66.8 | 90.5 / 65.0 | 90.4 / 66.8 | 90.7 / 60.2 | 90.7 / 60.2 | **90.7 / 60.2** |
| f gen, hard | identical | identical | identical | identical | identical | 91.6 / +2 honest ids (hard) | **identical** |
| f hard+otherfam | 82.0 / 59.3 | same | same | same | same | 81.9 / 61.3 | **82.0 / 59.3** |
| f tiers (honest) | 79.9 / .920 / 60.7 | 79.6 / 67.0 | 78.0 / .887 / 67.0 | 78.0 / 66.7 | 79.9 / 60.7 | 79.9 / 60.7 | **79.9 / .920 / 60.7** |
| d probe tight | 70.2 / .03 / .00 | 77.7 / .03 / 1.00 | 92.0 / 1.00 / 1.00 | 92.0 | 92.0 | 91.4 | **92.0 / 1.00 / 1.00** |
| d probe jitter 15% | 70.3 / .03 / .00 | 77.8 | 92.0 | 90.9 | 90.9 | 92.0 | **92.0 / 1.00 / 1.00** |
| d probe wide 25% | 70.3 / .03 / .00 | 75.8 | 83.6 | 83.6 | 74.8 | 91.5 / .97 / 1.00 | **83.6 / .57 / .72** |
| d probe mixed | 69.5 / .11 / .00 | 76.6 | 91.3 | 86.2 | 84.2 | 91.8 | **91.3 / .98 / .95** |
| d probe two cells | 74.2 / .05 / .00 | 80.6 | 89.3 | 91.1 | 74.2 | 90.2 | **89.3 / .85 / .85** |
| d probe slow (120 h) | 70.2 / .03 / .00 | 77.0 | 82.5 | 80.8 | 74.1 | 82.0 | **82.5 / .52 / .67** |
| d probe free amounts | 70.2 / .03 / .00 | 70.2 | 70.2 | 70.2 | 70.2 | 70.2 | **70.2 / .03 / .00** |
| f probe tight | 67.9 / .17 / .00 | 77.1 | 85.9 | 85.2 | 85.8 | 85.8 | **85.9 / 1.00 / 1.00** |
| f probe jitter 15% | 66.8 / .07 / .00 | 76.1 | 85.9 | 84.6 | 84.6 | 85.8 | **85.9 / 1.00 / 1.00** |
| f probe wide 25% | 66.8 / .07 / .00 | 73.7 | 79.7 | 79.6 | 71.4 | 85.5 / .98 / 1.00 | **79.7 / .63 / .73** |
| f probe mixed | 65.7 / .12 / .00 | 74.7 | 85.4 | 82.4 | 79.4 | 85.6 | **85.4 / .98 / .97** |
| f probe two cells | 69.9 / .12 / .00 | 77.9 | 83.8 | 84.8 | 70.4 | 84.6 | **83.8 / .90 / .87** |
| f probe slow (120 h) | 66.6 / .04 / .00 | 75.0 | 78.2 | 76.3 | 70.0 | 77.4 | **78.2 / .54 / .67** |
| f probe free amounts | 66.2 / .01 / .00 | 66.2 | 66.2 | 66.2 | 66.2 | 66.2 / +3 honest ids | **66.2 / .01 / .00** |

Why the chosen rule:
* Scoring the linked cells as one group (U) is what recovers the applications (probe app recall .03 -> 1.00); ring
  ids alone fix ring recall but not the 50-point application metric.
* 24 h beats 48 h: fewer honest links and better on most probes; 48 h only helps the two-cell probe.
* Requiring 3+ linked cells (core2) fails rings of two cells and slow rings, for no honest benefit once the rarity
  guard is in.
* A 1.6 band recovers the +-25% probe but links 2-3 honest families per foreign dataset. We keep 1.35 and accept that
  rings varying their amounts by more than about +-15% are only partly recovered.

## Before / after on the existing data

In all 28 honest-control runs (7 datasets x gen, hard, hard+otherfam, tiers) every fraud score and ring id is
byte-identical to base: our generated rings contain no household cells, so the step finds nothing to link. Organiser
checker on `testcases/`: 98.1 before and after. The chosen variant reproduces the committed detector exactly on all
77 runs of the experiment.

## Limitations (evasion that still works)

* Cells that ask for unrelated amounts (probe "free") are not recovered at all: with the fields we have, nothing else
  ties them together.
* Amount spread above about +-15% (probe "wide": ring recall .72) and cells started more than a day apart (probe
  "slow": .67) are only partly recovered.
* One honest family was linked to a probe ring cell in one foreign run (honest ring ids +1 in "f probe tight").
* The probes were written by us, after choosing which signals to use, so they show which coordination the rule can
  find, not how often real rings coordinate this way.
