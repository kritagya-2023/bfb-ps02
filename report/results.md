# Results per attack family

The detector is frozen at commit `73a9190`. Every number below comes from that detector, and every table can be
rerun with the command shown.

Two metrics are used throughout:

* **Recall at 2% FPR**: the share of a family's applications scored above the threshold that lets 2% of honest applications through.
* **Ring recall**: the share of a family's rings matched by one of our ring ids at Jaccard ≥ 0.5.

## 1. Our submitted test set (`testcases/`, 5,000 rows, 40 rings)

Command: `python tools/bfb_checker.py --problem PS-02 --repo . --run`.

Overall score: **81.7 / 100** (recall at 2% FPR 0.875, ring precision 0.769, ring recall 0.750). The organisers' baseline scores 17.9.

| Family | Rings | Members | Recall at 2% FPR | Ring recall | Held out from detector design? |
| --- | --- | --- | --- | --- | --- |
| payout_mule | 5 | 42 | 1.00 | 1.00 | no |
| device_farm | 5 | 33 | 1.00 | 1.00 | no |
| daisy_chain | 5 | 34 | 1.00 | 1.00 | no |
| identity_reuse | 5 | 27 | 1.00 | 1.00 | no |
| sleeper_branch | 5 | 38 | 1.00 | 1.00 | no |
| sim_swap_takeover | 5 | 28 | 1.00 | 1.00 | **yes** (designed after the freeze) |
| id_pack_mules | 5 | 45 | 1.00 | **0.00** | **yes** |
| kyc_rental_agent | 5 | 40 | **0.10** | **0.00** | **yes** |

## 2. Families the detector was built on: 14 generated datasets

Command: `python eval/run_suite.py`.

The datasets cover the default and foreign honest populations, with and without household cells. Results are pooled over the datasets that contain each family.

| Family | Rings | Recall at 2% FPR | Ring recall |
| --- | --- | --- | --- |
| payout_mule | 52 | 0.99 | 1.00 |
| device_farm | 52 | 1.00 | 0.96 |
| daisy_chain | 52 | 1.00 | 0.98 |
| identity_reuse | 52 | 1.00 | 0.98 |
| sleeper_branch | 52 | 1.00 | 1.00 |
| mule_slow | 30 | 1.00 | 0.87 |
| device_rotation | 30 | 0.89 | **0.13** |
| sim_recycler | 30 | 1.00 | 0.97 |
| org_sample_style | 30 | 1.00 | 1.00 |
| big_ring | 30 | 1.00 | 1.00 |
| household_cells | 41 | 0.93 | 0.63 |

Overall scores by honest population:

| Honest population | Score range |
| --- | --- |
| Default | 98.1-99.7 |
| Default with household cells | 94.4-97.9 |
| Foreign | 90.6-94.2 |
| Foreign with household cells | 87.4-92.0 |

On fresh seeds of the same families (final review, 13 Dec):

| Population | Mean score |
| --- | --- |
| Default | 98.8 |
| Foreign | 90.6 |
| Household | 88.0 |

## 3. Held-out family test 1: leave one family out (`eval/lofo.py`)

The method and its limits are in `eval/experiments/lofo_results.md`. In short:

* The detector's code is kept and its weights are refitted on data without the held-out family.
* The **strict** variant also switches off the rules written for that family.
* There are 8 unseen test sets with 64 rings per family.

| Held-out family | Frozen detector (not held out) | Held out | Held out, strict |
| --- | --- | --- | --- |
| payout_mule | 1.00 / 64 of 64 | 0.99 / 61 of 64 | 0.99 / 61 of 64 |
| device_farm | 1.00 / 60 of 64 | 1.00 / 49 of 64 | 1.00 / 49 of 64 |
| daisy_chain | 1.00 / 63 of 64 | 1.00 / 63 of 64 | 1.00 / 63 of 64 |
| identity_reuse | 1.00 / 64 of 64 | 1.00 / **0 of 64** | 0.88 / **0 of 64** |
| sleeper_branch | 1.00 / 64 of 64 | **0.00 / 0 of 64** | **0.00 / 0 of 64** |

Each cell shows recall at 2% FPR, then rings matched.

## 4. Held-out family test 2: families designed after the freeze (`eval/run_suite.py --suite postfreeze`)

There are 8 datasets: 4 with the default honest population and 4 with the foreign one. The three new families are added to each profile's own families.

| Family | Rings | Recall at 2% FPR | Ring recall |
| --- | --- | --- | --- |
| sim_swap_takeover | 52 | 1.00 | 1.00 |
| id_pack_mules | 52 | 0.99 | **0.00** |
| kyc_rental_agent | 52 | **0.17** | **0.00** |

Overall scores on these datasets:

| Population | Score range | Same seeds without the new families |
| --- | --- | --- |
| Default | 81.9-85.1 | — |
| Foreign | 73.3-80.2 | 89.6 / 91.6 |

## 5. What we miss, in one place

| Miss | Seen in | Cause |
| --- | --- | --- |
| Rings that share nothing but attributes, if never imagined | LOFO sleeper_branch | Only our hand-written soft stage (same branch and pin, near-maximum amounts) finds them. |
| A local recruiter applying for villagers | kyc_rental_agent | Our Task 11 discount treats unrelated neighbours on one phone, each with their own SIM and account, as an honest local helper. |
| Rings linked only by slowly rotated payout accounts | id_pack_mules, device_rotation | Ranked high, but split into one group per account or phone. Fragments active more than 7 days apart are not merged. |
| A reused identity, if never seen being abused | LOFO identity_reuse | One person with several accounts is common among honest borrowers. |
| Rings working from public terminals | Task 13 stress tests | Hub identifiers are ignored for linking. Subset ring recall is 0.53 (default) and 0.32 (foreign). |

## 6. Latency

Batch scoring of a whole file, one process, Python 3.11 on a 4-core container. Peak memory is the process's maximum resident size.

| Applications | Time | Peak memory |
| --- | --- | --- |
| 5,000 | 0.3 s | 25 MB |
| 20,000 | 1.6 s | 65 MB |
| 50,000 | 8.2 s | 146 MB |
| 100,000 | 23.4 s | 279 MB |

**Stated latency budget:** at most 5 seconds for a 5,000-application file and at most 60 seconds for 100,000, on one
CPU core with no network. This is far inside the organisers' 20-minute limit.

Time grows faster than linearly, mainly in person matching within a date-of-birth block. A lender scoring
applications one at a time would rescore the affected group, not the whole file. That incremental mode is not
built.
