# Task 4 results: "several people share one SIM" feature

Change: `detector/core.py` gains `sim_multi_people` (+1.0, the SIM counterpart of `device_multi_people`) and
`family_sim` (-1.8, the counterpart of `family_device`). No CSC discount for SIMs. Nothing else changed.

## Before vs after (official metric)

| Data | Score | Ring precision | Ring recall | recall@2%FPR | Honest scored ≥0.5 | Honest 98th-pct score |
| --- | --- | --- | --- | --- | --- | --- |
| default seed 7 | 97.6 → 97.6 | 0.929 → 0.929 | 0.975 → 0.975 | 1.000 → 1.000 | 0 → 0 | 0.032 → 0.032 |
| default seed 11 | 98.2 → 98.2 | 0.938 → 0.938 | 1.000 → 1.000 | 0.995 → 0.995 | 0 → 0 | 0.039 → 0.039 |
| default seed 23 | 98.4 → 98.4 | 0.938 → 0.938 | 1.000 → 1.000 | 1.000 → 1.000 | 0 → 0 | 0.039 → 0.039 |
| default seed 42 | 97.7 → 97.7 | 0.909 → 0.909 | 1.000 → 1.000 | 1.000 → 1.000 | 3 → 3 | 0.039 → 0.039 |
| foreign seed 101 | **68.4 → 77.0** | 0.385 → 0.528 | 0.400 → 0.600 | 0.977 → 0.977 | 0 → 0 | 0.048 → 0.048 |
| foreign seed 202 | **62.9 → 71.4** | 0.345 → 0.487 | 0.400 → 0.600 | 0.885 → 0.885 | 1 → 1 | 0.099 → 0.099 |
| foreign seed 303 | **68.0 → 75.4** | 0.462 → 0.556 | 0.480 → 0.680 | 0.890 → 0.890 | 0 → 0 | 0.099 → 0.099 |

Only one per-family number changed anywhere: `sim_recycler` ring recall 0.00 → 1.00 on all three foreign seeds.
No honest application gained a high score or a ring id on any of the seven datasets.

## False-positive probe (honest shared SIMs)

Neither generator profile contains honest people sharing a SIM, so the table above cannot show that risk. The probe
takes the 4,724 honest rows of default seed 7, picks applicants who share nothing with anyone, and makes them share a
SIM: 50 households weeks apart, 51 unrelated "recycled numbers" weeks apart, 30 households on the same day.

| | before | after |
| --- | --- | --- |
| honest rows scored ≥ 0.5 / given a ring id | 0 / 0 | 0 / 0 |
| highest score among injected rows | 0.040 | 0.100 |
| rows scoring > 0.05 | 4 | 42 |
| 98th-percentile honest score (the recall threshold) | 0.039 | 0.047 |

So: no false rings, but shared-SIM honest pairs move up the ranking and raise the 2% FPR threshold slightly. A ring
scoring between 0.039 and 0.047 would now be missed; none of our rings score in that range.
