# Task 13: hub identifiers and long-silent links

**Baseline:** commit 04488ba (Task 12).

**Reproduce:**

    git show 04488ba:detector/core.py > /tmp/core_task12.py
    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task13_hub_identifiers_experiment.py --baseline /tmp/core_task12.py --work /tmp/suite
    python eval/experiments/task12_busy_district_experiment.py --baseline /tmp/core_task12.py --work /tmp/suite

**How to read the tables:**

* Numbers are means over the 4 default (d) and 3 foreign (f) datasets.
* "Hon ids" is the number of honest applications given a ring id.
* In the second experiment, `task11` is just a label inside the Task 12 script. With `--baseline` set to the Task 12
  core it runs that core, so it is the Task 12 baseline here.

## 1. The weakness

Tasks 7–12 improved scores that were already 88–99. This task asked a different question: what breaks the detector
outright on data we did not generate? About 60% of screening uses data we never see (PLAN.md).

Until now, union-find linked any two applications that shared a device, SIM or account value, whatever that value
was. Two common real-data patterns break this:

* **A value shared by many unrelated people:**
  * a cyber-cafe or Common Service Centre terminal;
  * a placeholder such as "0000" or "NA";
  * a web channel that records no real SIM.
* **A value reused weeks later by someone else:** a second-hand phone, or a ring member's family using the same phone
  or account weeks later.

One such value glues a ring to every honest person who touched it. The merged group is then either flagged as a
whole, which gives hundreds of honest ring ids and pushes the 2%-FPR threshold up, or the ring fails Jaccard ≥ 0.5.

Stress results for Task 12, compared with its plain-data scores (98.9 default, 91.9 foreign):

| scenario | d total | f total | d hon ids | f hon ids |
| --- | --- | --- | --- | --- |
| every web application has one placeholder SIM | 59.9 | 30.1 | 772 | 844 |
| every web application has one placeholder device id | 60.5 | 29.7 | 772 | 759 |
| 5% of rows have a placeholder account | 65.4 | 40.2 | 544 | 532 |
| 5% of rows have a placeholder device | 67.6 | 43.9 | 318 | 304 |
| one member per ring applies once from a public terminal | 62.5 | 49.8 | 194 | 220 |
| one member per ring shares a phone with 2 relatives, 20–60 days apart | 97.1 | 83.5 | 51 | 30 |
| one member per ring shares an account with a spouse, 20–60 days apart | 98.4 | 82.7 | 32 | 24 |

These were by far the largest losses we found. No earlier stress test dropped below 84.

## 2. What separates hubs from ring identifiers (verified on 11 generated datasets)

We looked at every device, SIM and account value used by 5 or more different people. For each value we took the
share of those people seen in its busiest 7 days:

| kind of value | busiest-week share |
| --- | --- |
| ring values (334) | 0.57 – 1.00 |
| honest values, all public terminals (194) | 0.15 – 0.43 |

Rings come in bursts; public and placeholder values are used steadily.

We also measured the largest gap between consecutive applications that share an identifier inside a ring. It is
12.2 days (daisy_chain); every other family is at 8.1 days or less.

## 3. The change (`detector/core.py`)

**`hub_identifiers`.** A device, SIM or account value is a hub when both hold:

* it is used by `HUB_MIN_PEOPLE = 5` or more different people;
* fewer than `HUB_MAX_SHARE = 0.5` of them appear in its busiest `HUB_WINDOW_DAYS = 7` days.

A hub links nothing. Blank values link nothing either.

**`link_keys`.** A device, SIM or account value starts a new link after `LINK_GAP_DAYS = 21` days of silence. The
resolved person always links, so a repeat borrower stays one group.

**Unchanged:** every rule weight, every scoring feature, the soft groups and all later steps (Tasks 6, 8 and 12).

## 4. Results

### Evaluation suite (14 datasets)

| dataset | Task 12 | after |
| --- | --- | --- |
| d7, d11, d23, d42, f101, hd7–hd42 (9 datasets) | — | identical |
| f202 | 90.3 | 90.6 |
| f303 | 93.8 | 94.2 |
| hf101 | 87.3 | 87.5 |
| hf202 | 88.2 | 89.0 |
| hf303 | 91.2 | 92.0 |

* device_rotation application recall: 0.88 → 0.90.
* Every other family scores the same.

### Stress scenarios (new)

| scenario | d: Task 12 → after | f: Task 12 → after | hon ids d / f, after |
| --- | --- | --- | --- |
| placeholder SIM on web | 59.9 → **98.9** | 30.1 → **91.6** | 0 / 0.3 |
| placeholder device on web | 60.5 → **95.9** | 29.7 → **92.0** | 0 / 0.3 |
| placeholder account, 5% | 65.4 → **98.4** | 40.2 → **91.6** | 0 / 0.3 |
| placeholder device, 5% | 67.6 → **98.0** | 43.9 → **91.8** | 0 / 0.3 |
| ring member once at a public terminal | 62.5 → **94.9** | 49.8 → **90.8** | 0 / 0.3 |
| ring member's family phone, weeks apart | 97.1 → **97.4** | 83.5 → **90.4** | 12.8 / 7.0 |
| ring member's joint account, weeks apart | 98.4 → **98.9** | 82.7 → **89.5** | 10.8 / 6.0 |
| ring operating from public terminals | 87.2 → **89.4** | 36.9 → **85.4** | 0 / 0 |

### Earlier probes (Tasks 7–12)

No probe regresses: agents, cells, otherfam, shared3, hard, all-rings-local, the evasion probes and the household
data all score the same or better. Two probes improve:

* f household-gen: 88.9 → 89.5, with honest ids 2.7 → 0.
* hf all-rings-local: 87.8 → 88.5.

### Ablation (`nohub`, `nogap`, `gap14` in the experiment output)

* **Hub detection alone** fixes the placeholder and public-terminal scenarios.
* **Gap splitting alone** fixes the family-phone and joint-account glue.
* **Neither part harms what the other fixes.**

### Unit tests (`tests/test_hub_identifiers.py`)

These four tests fail on Task 12 and pass now:

* a public terminal does not glue a ring to 12 villagers;
* a placeholder SIM does not glue a ring to 30 strangers;
* a phone reused by family five and eight weeks later does not join the ring;
* blank device ids link nothing.

A device farm (7 people on one handset in a day) is still one ring on both versions, which guards against the rule
going too far.

## 5. Choices and rejected variants

* **`LINK_GAP_DAYS` = 21 rather than 14.** A gap of 14 is better on the glue stresses (f family phone 91.6 vs 90.4,
  f joint account 91.2 vs 89.5). But it leaves only 1.8 days of margin over the slowest generated ring link
  (12.2 days, daisy_chain). A gap of 10 already lowers the default datasets (98.9 → 98.6). We chose the larger safety
  margin for unseen slow rings.
* **Span-only hub rule (≥ 5 people over ≥ 21 days): rejected.** One honest relative weeks later turned a device-farm
  phone into a "hub", which cut the ring's link (d family glue 97.1 → 89.6).
* **Linking a hub only inside fixed 3-day buckets: rejected.** Each bucket of a busy placeholder is a burst of
  strangers. f placeholder SIM stayed at 29.4, and plain data dropped (d 98.9 → 91.6).
* **Re-linking bursts inside a hub: rejected.** This joins a hub's rows that fall in a burst at least 10× the hub's
  usual rate. It recovers rings operating from public terminals (d subset recall 0.53 → 0.93). But coincidental bursts
  of honest villagers then become rings: d plain 98.9 → 98.2, f plain 92.0 → 90.7.

## 6. Limitations

**Verified on our probes:**

* **A ring working entirely from public terminals is only partly caught.** Its link through the terminal is dropped
  with the hub. Application recall for those families is 0.53 on d and 0.32 on f, against 0.65 / 0.21 for Task 12,
  where the whole terminal was flagged with them.
* **Some honest relatives are still joined.** In the glue stresses, relatives who reuse a ring member's phone or
  account within 21 days are still joined to the ring (honest ids 6–13).

**Assumptions:**

* Ring identifiers are used in bursts, with at least half of the people on a busy value inside one week.
* A ring does not leave one of its identifiers silent for more than 3 weeks and then reuse it. A slower ring would
  be split at that gap; the parts are still scored, but they may not reach Jaccard 0.5.
* Placeholder values are only recognised as hubs when they are spread over time. A placeholder used only inside one
  week would still link its users.
