# Task 3 results: v0 on the `foreign` generator profile

Reproduce (Python 3.9+):

```bash
for s in 101 202 303; do python gen/generate.py --out /tmp/f$s --seed $s --profile foreign --style $((s%3+1)); done
python eval/evaluate.py --data /tmp/f101                              # v0
python eval/evaluate.py --data /tmp/f101 --entry tools/baseline_run.py  # organisers' baseline
```

## Overall (official metric, out of 100)

| Data | Baseline | v0 | v0 on default profile (Task 2) |
| --- | --- | --- | --- |
| foreign seed 101 | 17.4 | **68.4** | 97.6 (seed 7) |
| foreign seed 202 | 17.5 | **62.9** | 98.2 (seed 11) |
| foreign seed 303 | 19.5 | **68.0** | 98.4 (seed 23) |

v0 parts on foreign data: recall at 2% FPR 0.89-0.98, ring precision 0.35-0.46, ring recall 0.40-0.48.

## Per family (v0, seeds 101 / 202 / 303)

| Family | recall@2%FPR | ring recall |
| --- | --- | --- |
| big_ring | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| org_sample_style | 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 |
| mule_slow | 1.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 |
| sim_recycler | 1.00 / 1.00 / 1.00 | 0.00 / 0.00 / 0.00 |
| device_rotation | 0.87 / 0.22 / 0.32 | 0.00 / 0.00 / 0.40 |

## Diagnosis (verified by inspecting v0's clusters)

* **No honest clusters were flagged** on any foreign seed (0 of 26-29 clusters). The new honest traps (concentrated
  branches, second-hand phones, people with two accounts, SIM churn) did not cause false rings.
* **mule_slow:** each mule account is detected, but the 3-4 accounts of one ring share nothing, so v0 reports 13-16
  fragments per 5 rings; each fragment covers less than half the ring (Jaccard < 0.5), so ring recall is 0. This is
  bug B2 in a stronger form; Task 2 showed the obvious merge rule does not generalise.
* **sim_recycler:** v0 has no feature for "several people share one SIM", only for accounts and phones, so these
  groups score just under 0.5 and get no ring id (their scores are still above the honest threshold, hence recall 1.0).
* **device_rotation:** each phone's group is 2-4 people spread over a week, with no burst; it looks like an honest
  shared or second-hand phone, so scores are low and the ring is split across phones.

## What this does and does not show

* It shows v0's ~98 on the default profile was mostly fit to our own generator: under different but plausible
  assumptions it scores 63-68.
* It does not show what other teams will generate. This profile was written by the same tool that wrote v0, so some
  blind spots are shared. The baseline comparison (17-20) is consistent across both profiles.
