# Consolidated evaluation after Task 4 (commit 0177277)

Datasets: default profile seeds 7, 11, 23, 42 and foreign profile seeds 101, 202, 303 (commands in
`foreign_profile_results.md`). Numbers are actual output of `run.py` scored with the organisers' metric.

## Overall

| Data | Score | recall@2%FPR | Ring P | Ring R | Honest ≥0.5 | Honest with ring id | Honest 98th pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| default 7 | 97.6 | 1.000 | 0.929 | 0.975 | 0 | 0 | 0.032 |
| default 11 | 98.2 | 0.995 | 0.938 | 1.000 | 0 | 3 | 0.039 |
| default 23 | 98.4 | 1.000 | 0.938 | 1.000 | 0 | 0 | 0.039 |
| default 42 | 97.7 | 1.000 | 0.909 | 1.000 | 3 | 3 | 0.039 |
| foreign 101 | 77.0 | 0.977 | 0.528 | 0.600 | 0 | 0 | 0.048 |
| foreign 202 | 71.4 | 0.885 | 0.487 | 0.600 | 1 | 1 | 0.099 |
| foreign 303 | 75.4 | 0.890 | 0.556 | 0.680 | 0 | 0 | 0.099 |

## Per family (recall@2%FPR / ring recall)

| Family | Seeds | Result |
| --- | --- | --- |
| daisy_chain, device_farm, sleeper_branch | default ×4 | 1.00 / 1.00 everywhere |
| identity_reuse | default ×4 | 1.00 / 0.88-1.00 |
| payout_mule | default ×4 | 0.98-1.00 / 1.00 |
| big_ring, org_sample_style, sim_recycler | foreign ×3 | 1.00 / 1.00 everywhere |
| mule_slow | foreign ×3 | 1.00 / **0.00** (fragmented, bug B2) |
| device_rotation | foreign ×3 | **0.87 / 0.22 / 0.32** and ring recall 0.00 / 0.00 / 0.40 |

## Honest false positives seen in the data

* default 11 and 42: two families (Pawar, Choudhury) of 3 people on one phone who applied **within 3 days** got a
  ring id. The family discount only applies when applications are more than 72 hours apart.
* foreign 202: one honest person with two accounts whose phone was second-hand got a ring id (score 0.545).
* What fills the top 2% of honest scores (sets the recall threshold): on default data mostly "amounts unusually
  high" (76-77 of ~97); on foreign data **second-hand / shared phones (87-90 of ~94)**.

## family_sim in mixed components (scenario tests with `detect()`)

| Scenario | Score | Ring id |
| --- | --- | --- |
| A household of 2 on one SIM, 36 days apart | 0.018 | no |
| B household of 2 + stranger reusing the number 2 months later | 0.099 | no (discount lost, still low) |
| C household of 3 on one SIM within 2 days | **0.683** | **yes (false positive)** |
| D household of 2 on one SIM, same day | 0.099 | no |
| E ring of 4 posing as a household (same surname and pin, one SIM, spread over 9 days) | **0.019** | **no (missed)** |
| F household on one SIM where one member's phone was second-hand from a stranger | 0.229 | no (discount lost) |

* The household discount is decided for the whole group: one stranger anywhere in the group removes it (B, F).
  That errs towards flagging, but did not create false rings here.
* The 72-hour condition makes bursty households look like rings (C), the same weakness as for shared phones.
* A ring that copies a household's surname and pin and spreads out over more than 3 days is discounted (E): a
  deliberate trade-off that a fraudster could exploit.

## Weaknesses and regressions

No regressions: every number above equals the Task 4 report. Open weaknesses, roughly by points at stake:

1. device_rotation recall and ring recall (foreign).
2. mule_slow fragmentation (B2): ring recall 0 on foreign.
3. Bursty households (phone or SIM, ≥3 people within 72 h) get a ring id: 6 honest rows on default data.
4. A ring id can be given to rows whose reported score is just under 0.5 (0.495): the ring decision uses the raw
   group score, the reported score is scaled by 0.99 plus a tie-breaker.
5. Household mimicry (E) is not detected.
6. Test-helper caveat: in `tests/test_sim_feature.py` every row shares one IFSC and the background amounts are
   equal, which can trigger the soft-group and high-amount rules; the four tests still check what they claim, but
   scenario E above had to be re-run with distinct IFSCs to show the real result.
