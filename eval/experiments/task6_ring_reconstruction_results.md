# Task 6: ring reconstruction (approach B, flagged fragments only)

Reproduce with `eval/experiments/task6_ring_reconstruction_compare.py` (the commands to rebuild the seven datasets
and the pre-Task-6 baseline are in its docstring). Baseline = detector at commit 6ffe4c5 (end of Task 5).

## What changed

`detect()` now collects every hard union-find component that scores s >= 0.5 ("flagged fragment"). After the soft
pass, `merge_flagged_fragments()` gives one ring id (`M` + first row) to flagged fragments that belong together:

| condition | value |
| --- | --- |
| both fragments active for at most | 168 h |
| activity windows overlap, as share of the shorter one | >= 0.6 |
| share a kind of linking identifier (account / device / SIM shared by 2+ people) | at least one |
| size ratio, span ratio | 0.5 to 2 |
| mean gap between applications (floored at 60 s) ratio | 0.4 to 2.5 |
| median amount ratio | 0.33 to 3 |
| difference in share of web applications | <= 0.5 |

Pairs that pass are joined by union-find, so a chain A~B, B~C puts all three in one ring. Fragments below 0.5 are
never considered, and scores and reasons are not touched: only the ring id of rows that already had one changes.
These conditions are exactly the B_t50 rule of the approach comparison (Task 6 analysis), minus the score uplift that
the experiment also applied; that uplift changed no score there either, because every fragment is already >= 0.5.

## Results: 14 scenarios

"+hard" = 420 hard honest rows injected (60 stranger pairs on a phone within a week, 40 second-hand phones 3 to 10
days apart, 25 family triples on one phone within 2 days, 30 households sharing a SIM within a week).

| data | total before | total after | app recall (both) | ring P before → after | ring R before → after | merges | wrong | all-honest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| d7 | 97.6 | 98.1 | 1.000 | 0.929 → 0.974 | 0.975 → 0.950 | 3 | 1 | 0 |
| d7 +hard | 88.9 | 88.8 | 1.000 | 0.582 → 0.603 | 0.975 → 0.950 | 4 | 1 | 1 |
| d11 | 98.2 | 98.9 | 0.995 | 0.938 → 0.968 | 1.000 → 1.000 | 1 | 0 | 0 |
| d11 +hard | 87.9 | 89.2 | 0.995 | 0.526 → 0.577 | 1.000 → 1.000 | 5 | 0 | 4 |
| d23 | 98.4 | 98.4 | 1.000 | 0.938 → 0.938 | 1.000 → 1.000 | 0 | 0 | 0 |
| d23 +hard | 88.2 | 88.2 | 1.000 | 0.526 → 0.526 | 1.000 → 1.000 | 0 | 0 | 0 |
| d42 | 97.7 | 98.4 | 1.000 | 0.909 → 0.938 | 1.000 → 1.000 | 1 | 0 | 0 |
| d42 +hard | 87.9 | 89.7 | 1.000 | 0.517 → 0.588 | 1.000 → 1.000 | 5 | 0 | 4 |
| f101 | 77.6 | 91.4 | 0.988 | 0.528 → 0.920 | 0.600 → 0.760 | 4 | 1 | 0 |
| f101 +hard | 71.3 | 80.6 | 0.971 | 0.311 → 0.523 | 0.600 → 0.760 | 7 | 1 | 3 |
| f202 | 76.5 | 90.6 | 0.986 | 0.487 → 0.852 | 0.600 → 0.800 | 7 | 0 | 0 |
| f202 +hard | 66.4 | 76.2 | 0.879 | 0.297 → 0.489 | 0.600 → 0.800 | 11 | 0 | 4 |
| f303 | 79.7 | 93.8 | 0.975 | 0.556 → 0.923 | 0.680 → 0.880 | 7 | 0 | 0 |
| f303 +hard | 72.7 | 82.0 | 0.951 | 0.328 → 0.500 | 0.680 → 0.880 | 9 | 0 | 2 |

In all 14 runs: every fraud score is identical to the baseline; honest rows with a ring id are unchanged (0 to 3
as generated, 75 to 78 with hard honest rows); no row gained or lost a ring id. The ring-level numbers equal the
B_t50 row of the approach comparison in every run.

Merge composition over all 14 runs (64 merges): 42 join fragments of one true ring; 4 join two true rings of the
same family running in the same week ("wrong": d7 R13+R38 daisy_chain, f101 R11+R16 mule_slow, each in both
variants); 18 join only honest fragments; 0 mix honest rows into a fraud ring. Ring recall falls on d7 (0.975 →
0.950) because the smaller ring of the wrong merge no longer reaches Jaccard 0.5.

Family-level ring recall on the foreign profile: mule_slow 0 → 0.80 / 1.00 / 1.00 (f101/f202/f303);
device_rotation unchanged (0 / 0 / 0.40).

## Correction: part of the hard-honest gain is an artefact

The 18 all-honest merges join false-positive family clusters (the injected family triples, already wrongly flagged
before Task 6). Joining two false clusters leaves one false cluster instead of two, which raises ring precision
without the detector being any more right. The "wrong merges" count in the approach comparison only counted merges
that mixed labels, so it did not show this. With the all-honest merges undone:

| +hard | before | after (reported) | after, honest merges undone |
| --- | --- | --- | --- |
| d7 | 88.9 | 88.8 | 88.6 |
| d11 | 87.9 | 89.2 | 88.1 |
| d23 | 88.2 | 88.2 | 88.2 |
| d42 | 87.9 | 89.7 | 88.2 |
| f101 | 71.3 | 80.6 | 79.0 |
| f202 | 66.4 | 76.2 | 75.0 |
| f303 | 72.7 | 82.0 | 81.3 |

So the real gain with hard honest rows is about -0.3 to +0.3 on the default profile and +7.7 to +8.6 on the foreign
profile; the as-generated runs have no all-honest merges, so their gains (+0 to +0.7 default, +13.8 to +14.1 foreign)
are unaffected.

## Score / ring-id threshold inconsistency

A ring id is given when the raw group score s >= 0.5, but the reported score is s × 0.99 + tie-breaker, so a row can
carry a ring id with a reported score just under 0.5. Rows with a ring id and reported score < 0.5:

| | d7 | d11 | d23 | d42 | f101 | f202 | f303 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| as generated, before / after | 0 / 0 | 3 / 3 | 0 / 0 | 0 / 0 | 0 / 0 | 6 / 6 | 0 / 0 |
| +hard, before / after | 75 / 75 | 75 / 75 | 75 / 75 | 72 / 72 | 75 / 75 | 75 / 75 | 69 / 69 |

Not worsened: identical in every run (by construction, since the merge only relabels rows that already had a ring
id). Finding for a later task: in d11 +hard all 75 such rows are the honest family triples, all at logit exactly 0
(base -4 + burst_people 3 + device_multi_people 1), reported as 0.495.

## Organiser checker (committed testcases = d7)

Before 97.6 (recall 1.000, ring P 0.929, ring R 0.975); after 98.1 (1.000, 0.974, 0.950). PASSED, deterministic,
0.2 s.

## Limitations

* Rings of the same family active in the same week can be merged (4 of 64 merges).
* Honest false-positive clusters active in the same week are merged with each other (18 of 64); harmless for
  application scores, but it flatters ring precision on the hard-honest runs (see above).
* Fragments that are weak (< 0.5) or spread over more than 7 days are never merged, so slow rings and phone rotation
  (device_rotation ring recall 0 to 0.40) are still fragmented.
* All thresholds were chosen on our own synthetic data; the foreign profile is a different generator but written by
  us, so it is evidence of robustness to our own changed assumptions, not of real-world performance.
