# Task 10: names written surname-first or initial-first

Reproduce: `eval/run_suite.py --entry before=<checkout of f295cb9>/run.py --entry after=run.py` and
`eval/experiments/task10_name_formats_experiment.py` (commands in its docstring).

## Root cause

The household rules (`joint_account`, `family_device`, `family_sim`, `family_burst`) and the stranger rule
(`strangers_on_phone`) took a name's **last word** as the surname. The foreign profile writes 20% of names
initial-first with the surname as the initial ("C. Ajay" for Ajay Choudhury) and 10% surname-first ("Reddy Deepa").
A family "Manoj Choudhury, Sangeeta Choudhury, C. Ajay" therefore looked like three surnames (choudhury, ajay):
the household discount did not apply and the stranger rule fired instead. The same names also appear in real Indian
data, and so does the opposite convention "R. Kumar" (first-name initial), so a fixed rule per name cannot work.

## Fix

* `orient_names(rows)`: decides which way round each name is by using the whole file. For every word it counts how
  often it is written first and how often last in two-word names; a name is turned round when its first word is more
  "surname-like" than its last word (an initial is neutral). "Reddy Deepa" -> (deepa, reddy), "C. Ajay" -> (ajay, c),
  "R. Kumar" stays (r, kumar). Names written "First Last" come out exactly as before.
* `surname_set(names)`: counts distinct surnames, letting an initial join a full surname with the same first letter
  ("C." joins "Choudhury").
* Only the household and stranger rules use these. Person resolution is unchanged.

## Variants compared (means; d = 4 default datasets, f = 3 foreign)

Total / app recall / ring P / ring R / honest ring ids [| household_cells or probe rings: app recall / ring recall].
Probes are rebuilt so that family members really share a surname in whatever format the head's name uses (the
Task 7-8 probes copied the last word of the head's name, which on the foreign profile is often a given name, so they
were not real families there).

| scenario | before (Task 9) | **after** | noinit (no initial joining) | people (also person resolution) |
| --- | --- | --- | --- | --- |
| d: gen, hard, otherfam, mimic, cells, household | identical | **identical** | identical | identical |
| f gen | 91.9 / .983 / .898 / .813 / 0.3 | **91.9 / .981 / .898 / .813 / 0.3** | 91.9 / .983 | 91.9 / .981 |
| f household datasets | 79.1 / .975 / .468 / .744 / 60.3 \| .97 / .60 | **89.0 / .980 / .834 / .767 / 2.7 \| .98 / .73** | 79.9 / 45.0 \| .53 | 88.9 / 3.3 \| .73 |
| f + hard honest | 87.5 / .981 / .724 / .813 / 20.3 | **91.7 / .977 / .898 / .813 / 0.3** | 91.7 | 91.7 |
| f + untuned families | 70.5 / .795 / .442 / .787 / 96.0 | **82.6 / .977 / .534 / .813 / 57.3** | 82.6 | 82.6 |
| f mimicry probe | 86.7 / .862 / .958 / .787 | **87.7 / .907 / .907 / .787** | 87.3 | 87.7 |
| f household-cell probe | 63.3 / .638 / .437 / .819 / 124.7 \| .35 / .83 | **86.4 / .975 / .638 / .867 / 57.3 \| 1.00 / 1.00** | 86.0 | 86.3 |

* Without letting an initial join a full surname ("noinit"), most of the gain on the household datasets is lost
  (45 honest ring ids instead of 2.7), because 20% of foreign family members carry only the surname initial.
* Using orientation for person resolution as well ("people") adds nothing and is slightly worse (3.3 honest ring ids);
  it would also change which applications count as one person, so it was left out.

## Evaluation suite, before -> after (official metric)

| data | before | after |
| --- | --- | --- |
| d7, d11, d23, d42, hd7, hd11, hd23, hd42 | | identical totals (hd42: 4 rows of one device_farm ring move by 0.01) |
| f101 | 91.4 | 91.4 |
| f202 | 90.6 | **90.3** (app recall .986 -> .980) |
| f303 | 93.8 | 93.8 |
| hf101 | 80.2 | 88.3 (ring P .511 -> .800) |
| hf202 | 77.6 | 87.6 (ring P .424 -> .806) |
| hf303 | 79.4 | 91.2 (ring P .471 -> .897) |

household_cells ring recall pooled over 41 rings: 0.61 -> 0.66. All other families unchanged.

On the plain foreign datasets 118-139 honest rows per file get lower scores (honest families on one phone are now
recognised) and no honest row goes up.

## Cost and limitations

* Coincidences now count as families: in f202 and f303 two applicants of one device_rotation ring are "P. Fatima"
  and "Ravi Patel" (P joins Patel), or "Deepak Ali" and "Ali Anita" (one surname once oriented). Their scores drop
  (0.18 -> 0.05, 0.33 -> 0.10), which costs f202 0.3 points. An initial matches any surname with that letter, so this
  happens more often than an exact surname match.
* Orientation needs the file to show how a word is normally used; a surname that only ever appears first is read as a
  given name. In a file of a few names, or one where most names are surname-first, it can turn names the wrong way.
* A ring can still pass as a household by giving its members one surname or one initial; that was already possible
  with one surname (Task 7) and is limited by the household rule's other conditions.
