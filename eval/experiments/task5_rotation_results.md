# Task 5 results: phone-rotation detection (`strangers_on_phone`)

## Experiment first (no code change; `task5_rotation_experiment.py`, `task5_rotation_injection.py`)

Candidate rule: on one phone (not a web terminal), at least *k* different people with at least *k* different
surnames applied within *window* days. Tried k ∈ {2, 3}, window ∈ {3, 7} days, weight ∈ {1.5, 2.5, 3.5}, on all 7
datasets plus honest-only probes.

* Weights 2.5 and 3.5 create new honest false positives on foreign data (2-40 rows) and in the probes. Rejected.
* k = 3 helps less (phone-rotation recall 0.63-0.87).
* k = 2 at weight 1.5 gives the gain without new false positives. 3 days and 7 days give almost equal scores; with
  300 injected honest rows the 7-day window created 6 new honest flags on default seed 23 and the 3-day window none,
  so **k = 2, 3 days, weight 1.5** was chosen.

Robustness check: injecting 50 or 150 honest pairs of strangers sharing a phone within a week into every dataset,
the chosen rule still beats no rule on all foreign seeds (e.g. foreign 101: 69.7 → 77.2 with 150 pairs) and adds no
honest flag.

## Before (a5e9656) vs after

| Data | Score | recall@2%FPR | Ring P | Ring R | Honest ≥0.5 | Honest 98th pct |
| --- | --- | --- | --- | --- | --- | --- |
| default 7 / 11 / 23 / 42 | unchanged | unchanged | unchanged | unchanged | unchanged | unchanged |
| foreign 101 | 77.0 → **77.6** | 0.977 → 0.988 | 0.528 | 0.600 | 0 → 0 | 0.048 → 0.099 |
| foreign 202 | 71.4 → **76.5** | 0.885 → 0.986 | 0.487 | 0.600 | 1 → 1 | 0.099 → 0.099 |
| foreign 303 | 75.4 → **79.7** | 0.890 → 0.975 | 0.556 | 0.680 | 0 → 0 | 0.099 → 0.099 |

Only per-family change: device_rotation recall@2%FPR 0.87 / 0.22 / 0.32 → **0.94 / 0.90 / 0.85**. Its ring recall
is unchanged (0 / 0 / 0.40): the ring's phones share nothing, so it is still reported as one fragment per phone.

## False-positive probes (honest-only copies with injected phone sharing)

| | before | after |
| --- | --- | --- |
| 120 pairs of strangers on one phone within 2-7 days / same day: flagged | 0 | 0 |
| highest score among those pairs | 0.100 | 0.329 |
| 20 triples of strangers on one phone within 5 days: flagged | 54 / 60 | 60 / 60 |
| 98th-percentile honest score (d7 probe / f101 probe) | 0.099 / 0.099 | 0.329 / 0.181 |

Three strangers on one phone within days were already flagged by the burst rule before this task; the new rule
moves the remaining 6. Pairs stay well under 0.5 but rise in the ranking, so in data with many such honest pairs
the recall threshold rises.
