# 8. Results and Evaluation

This section first explains the three numbers in the official score very slowly, with our real test set as the
example. Then it walks through every important result and says what it means, and what it does **not** mean.

## 8.1 The official metric, explained

`score = 50 × recall at 2% FPR + 25 × ring precision + 25 × ring recall`

Half the points are for **ranking applications** well; the other half for **grouping rings** well.

### Number 1: recall at 2% FPR (worth 50 points)

Imagine the lender can afford to check only the riskiest applications by hand. It agrees to bother 2% of its honest
customers (a **false positive rate**, FPR, of 2%). The question is: with that budget, what share of the real ring
members would it catch?

How it is computed (`recall_at_fpr` in `tools/bfb_checker.py`):

1. Take the scores of all **honest** applications and sort them from highest to lowest.
2. Count off 2% of them. The score at that position is the **threshold**. (Exactly: with N honest rows, the threshold
   is the score at position ⌊0.02 × N⌋ in the sorted list, counting from 0.)
3. Recall = the share of **ring** applications whose score is **strictly above** the threshold.

![Recall at 2% FPR on our submitted test set. The threshold is set by the honest applications alone; any honest application scored high pushes it up.](figures/fig_metric.svg){width=100%}

On our test set [NEW IN THIS GUIDE]{.tag .new}: there are 4,713 honest applications, so the threshold is the score at
position ⌊0.02 × 4,713⌋ = 94, which is **0.0393**. Of the 287 ring applications, **251** score above it, so recall
= 251 / 287 = **0.875**.

::: {.box .key}
[Key idea]{.boxtitle}

Only the **order** of scores matters for this number, not their size. A ring member scoring 0.05 counts as caught if
fewer than 2% of honest people score above 0.05. And every honest look-alike that scores high pushes the threshold up
for everyone. That is why so much of our work went into honest discounts.
:::

### Number 2: ring precision (worth 25 points)

Of the ring ids **we** output, what share match a true ring? A predicted ring **matches** a true ring when their
Jaccard similarity is at least 0.5 (section 4.6). On our test set we output **39** ring ids, and **30** of them match
a true ring: precision = 30 / 39 = **0.769**. The 9 that do not match are all fragments of `id_pack_mules` rings
(next section).

### Number 3: ring recall (worth 25 points)

Of the **true** rings, what share are matched by one of our ring ids? On our test set **30 of 40** true rings are
matched: ring recall = **0.750**.

### Putting it together

| Part | Value | × weight | Points |
| --- | --- | --- | --- |
| Recall at 2% FPR | 0.875 | × 50 | 43.7 |
| Ring precision | 0.769 | × 25 | 19.2 |
| Ring recall | 0.750 | × 25 | 18.8 |
| **Total** | | | **81.7** |

### Why the organisers' baseline scores only 17.9

The baseline (`tools/baseline_run.py`) links any applications sharing a device, SIM or account, gives every group of
3 or more a ring id, and scores each application (group size − 1) / 10, capped at 1. Its breakdown on our test set
[NEW IN THIS GUIDE]{.tag .new}:

| Part | Value | Why |
| --- | --- | --- |
| Recall at 2% FPR | **0.000** | 299 honest applications score the maximum 1.0 (280 of them are web applications, i.e. village-centre terminal users in groups of 11 or more). That is more than 2% of honest rows, so the threshold is 1.0 and no ring member can be above it. |
| Ring precision | 0.093 | It outputs 291 ring ids (every family, every centre terminal), only 27 match |
| Ring recall | 0.625 | It finds the rings that share something, 25 of 40 |

This is the clearest possible demonstration of section 1.3: **a detector that ignores honest sharing is useless**,
even if it finds most rings.

## 8.2 Our submitted test set, family by family

Command: `python tools/bfb_checker.py --problem PS-02 --repo . --run` (re-run 15 Dec: 81.7, deterministic, 0.2 s).

| Family | Rings | Members | Recall at 2% FPR | Ring recall | Designed after the freeze? |
| --- | --- | --- | --- | --- | --- |
| payout_mule | 5 | 42 | 1.00 | 1.00 | no |
| device_farm | 5 | 33 | 1.00 | 1.00 | no |
| daisy_chain | 5 | 34 | 1.00 | 1.00 | no |
| identity_reuse | 5 | 27 | 1.00 | 1.00 | no |
| sleeper_branch | 5 | 38 | 1.00 | 1.00 | no |
| sim_swap_takeover | 5 | 28 | 1.00 | 1.00 | **yes** |
| id_pack_mules | 5 | 45 | 1.00 | **0.00** | **yes** |
| kyc_rental_agent | 5 | 40 | **0.10** | **0.00** | **yes** |

What each line means:

* **The five original families are perfect.** Not surprising: we wrote a rule for each of them.
* **sim_swap_takeover is caught with no rule written for it**: unrelated people on the crew's phones and mule
  accounts trigger the generic rules.
* **id_pack_mules: every member is ranked high, but no ring is rebuilt.** Each mule account becomes its own small
  group (scoring exactly 0.5, shown as 0.495). The fragments are active over 2–4 weeks, longer than the 7-day
  merge window of Task 6, so they stay separate. Each fragment holds about a third of its ring (Jaccard about 0.33),
  so none matches; these fragments are the 9 unmatched ring ids that cost ring precision.
* **kyc_rental_agent is missed.** Its rings score about 0.018: they look exactly like an honest local helper's phone,
  which Task 11 deliberately discounts (worked example in section 11.5).

::: {.box .infer}
[Found while writing this guide]{.boxtitle}

Our 39 predicted rings contain **28 honest applications**, and all 28 belong to the 5 `sim_swap_takeover` rings. They
are the victims' own earlier, honest applications: same name, date of birth and SIM as the hijacked application, so
entity resolution correctly says "same person" and joins them to the ring group. Each such ring is exactly half
victims' history and half crew, so Jaccard = 0.5 and the ring still counts as matched. For an analyst this is
arguably useful (the victim's history is on screen), but under the labels these are honest rows with a ring id.
:::

## 8.3 The 14 generated datasets (the suite)

Command: `python eval/run_suite.py` (re-run 15 Dec; every number matches `report/results.md`).

| Dataset | What it is | Total | Recall | Ring P | Ring R |
| --- | --- | --- | --- | --- | --- |
| d7, d11, d23, d42 | default population, 5 default families | 98.1 / 99.7 / 98.4 / 99.2 | 0.995–1.000 | 0.938–1.000 | 0.950–1.000 |
| f101, f202, f303 | foreign population, 5 foreign families | 91.4 / 90.6 / 94.2 | 0.982–0.988 | 0.852–0.923 | 0.760–0.880 |
| hd7–hd42 | default + household cells | 97.9 / 96.7 / 94.4 / 94.4 | 0.930–1.000 | 0.944–1.000 | 0.889–0.944 |
| hf101–hf303 | foreign + household cells | 87.4 / 89.0 / 92.0 | 0.976–0.985 | 0.793–0.929 | 0.733–0.800 |

Per family, pooled over every dataset that contains it:

| Family | Rings | Recall at 2% FPR | Ring recall | Reading |
| --- | --- | --- | --- | --- |
| payout_mule | 52 | 0.99 | 1.00 | solid |
| device_farm | 52 | 1.00 | 0.96 | solid |
| daisy_chain | 52 | 1.00 | 0.98 | solid |
| identity_reuse | 52 | 1.00 | 0.98 | solid |
| sleeper_branch | 52 | 1.00 | 1.00 | solid (but see 8.6) |
| mule_slow | 30 | 1.00 | 0.87 | fixed by Task 6 |
| device_rotation | 30 | 0.89 | **0.13** | ranked, but split per phone |
| sim_recycler | 30 | 1.00 | 0.97 | fixed by Task 4 |
| org_sample_style | 30 | 1.00 | 1.00 | solid |
| big_ring | 30 | 1.00 | 1.00 | solid |
| household_cells | 41 | 0.93 | 0.63 | partly (Task 8) |

::: {.box .warn}
[Be careful]{.boxtitle}

These numbers are **not held out**. We tuned on these exact datasets for 14 tasks. They show that the detector does
what it was designed to do, not that it will do the same on new data. Sections 8.4–8.7 are the fairer tests.
:::

## 8.4 Fresh seeds: did we overfit to our datasets?

**Overfitting** means fitting the accidents of the data you tuned on, so that new data from the same source scores
lower. The final review (13 Dec, file `final_review_findings.md` in the project files) generated 17 datasets the
detector had never seen: 5 fresh seeds per profile, two different ring shares and one 20,000-row file.

| Population | Tuned seeds, final review | Tuned seeds, our re-run (15 Dec) | Fresh seeds (final review) |
| --- | --- | --- | --- |
| Default | 98.1–99.7 (mean 98.9) | 98.1–99.7 | 97.3–100.0, **mean 98.8** |
| Foreign | 91.4–94.2 (mean 92.0) | 90.6–94.2 | 89.2–93.6, **mean 90.6** |
| Foreign + household cells | 87.5–92.0 (mean 89.5) | 87.4–92.0 | 84.7–92.3, **mean 88.0** |

**Meaning:** no overfitting on the default population; mild overfitting (about 1.5 points) on the foreign one, which
we tuned on from Task 5 onwards. The review also checked every predicted ring on the fresh foreign data that matched
no true ring: all 47 were fragments of real rings (33 `device_rotation`, 9 `sim_recycler`, 5 `mule_slow`), none was
an honest group.

::: {.box .infer}
[Two small differences]{.boxtitle}

The review ran before Task 14. Task 14 changed one tuned dataset (hf101 87.5 → 87.4) and one fresh dataset (f501
91.0 → 90.2), according to its write-up. The review's foreign range starts at 91.4, but our re-run and
`report/results.md` give 90.6 for f202; we could not trace why. Neither difference changes the conclusion.
:::

## 8.5 Stress tests: what breaks the detector outright?

Task 13 built scenarios that imitate messy real data. Totals before and after Task 13:

| Stress scenario | Default | Foreign |
| --- | --- | --- |
| every web application has one placeholder SIM | 59.9 → **98.9** | 30.1 → **91.6** |
| every web application has one placeholder device | 60.5 → **95.9** | 29.7 → **92.0** |
| 5% of rows have a placeholder account | 65.4 → **98.4** | 40.2 → **91.6** |
| one member per ring applies once from a public terminal | 62.5 → **94.9** | 49.8 → **90.8** |
| a ring member's family reuses their phone weeks later | 97.1 → 97.4 | 83.5 → **90.4** |
| a ring operating from public terminals | 87.2 → 89.4 | 36.9 → **85.4** |

**Meaning:** before Task 13, one placeholder value could cut our score by 30–60 points. That is the kind of failure
that real, messy data causes, and it is now handled.

## 8.6 Held-out test 1: leave one family out (LOFO)

### Why this test exists

The brief asks: "train on all but one attack family, test on the last one". This tests a key question: **would we
catch a kind of fraud we never imagined?**

### The honesty problem, and our solution

Our detector does not "train": we set its weights by hand while looking at all five default families. Just running it
on one family would not be a held-out test, and we do not report it as one. Instead, `eval/lofo.py`:

1. keeps everything in the detector except the weights (entity resolution, grouping, every rule's definition, the
   later stages);
2. **refits the weights** by logistic regression (section 4.8) on training data from which the held-out family is
   completely absent (8 datasets: seeds 6001–6004 default, 6101–6104 foreign);
3. tests on 8 different datasets (seeds 7001–7004, 7101–7104), with 64 rings per family in total.

A stricter variant, **lofo-strict**, also switches off the rules that we wrote because of that family (for
`sleeper_branch`, the whole soft stage).

### Results (re-run 15 Dec, identical to `eval/experiments/lofo_results.md`)

Each cell: recall at 2% FPR / rings matched out of 64.

| Held-out family | Frozen detector (not held out) | Fitted on all 5 (in-sample) | **LOFO** | **LOFO strict** |
| --- | --- | --- | --- | --- |
| payout_mule | 1.00 / 64 | 1.00 / 64 | **0.99 / 61** | **0.99 / 61** |
| device_farm | 1.00 / 60 | 1.00 / 63 | **1.00 / 49** | **1.00 / 49** |
| daisy_chain | 1.00 / 63 | 1.00 / 63 | **1.00 / 63** | **1.00 / 63** |
| identity_reuse | 1.00 / 64 | 1.00 / 64 | **1.00 / 0** | **0.88 / 0** |
| sleeper_branch | 1.00 / 64 | 1.00 / 64 | **0.00 / 0** | **0.00 / 0** |

### What it means, family by family

* **payout_mule and daisy_chain generalise.** Generic signals (bursts, rapid applications, scattered pins, high
  amounts, accounts shared by strangers) catch them even without their own rules. `daisy_chain` is caught even with
  the `chain` rule switched off.
* **device_farm loses small rings (49 of 64).** Without this family in training, the weight on "several people on one
  phone" falls from 3.2 to 0.04, because honest families share phones. Members still rank high; 11 of the 15 lost
  rings have only 4–5 members and stay below 0.5.
* **identity_reuse: members ranked high, but no ring formed (0 of 64).** Without it in training, "one person, several
  bank accounts" is learned as *normal* (honest people have a Jan Dhan and a salary account), so `person_multi_kit`
  gets weight −1.5 instead of +3.3. **An identity being reused is only suspicious once you have seen it being abused.**
* **sleeper_branch: missed completely (0.00).** It shares no identifier; only the soft stage finds it, and the soft
  stage exists only because we designed this family. **A ring type nobody imagined that shares nothing is our
  clearest blind spot.**

::: {.box .warn}
[Be careful: what still leaks]{.boxtitle}

Even LOFO cannot remove everything we learned: entity resolution, union-find grouping, the honest look-alike rules
and the generic rules were all written with every family in view. So the LOFO numbers are an **upper bound** on what
a team that never imagined the family would catch. The write-up also discloses one change made after the first run
(a weaker penalty and adding the foreign population to training), decided without looking at held-out results.
:::

## 8.7 Held-out test 2: families designed after the freeze

The cleanest held-out test is a family that **did not exist** when the detector was frozen. Three families were
written on 14 Dec, after commit `73a9190`, each based on a public Indian fraud report. No detector change and no
re-rolled seeds followed.

On 8 unseen datasets (`python eval/run_suite.py --suite postfreeze`, re-run 15 Dec):

| Family | Rings | Recall at 2% FPR | Ring recall | Why |
| --- | --- | --- | --- | --- |
| sim_swap_takeover | 52 | 1.00 | 1.00 | strangers on one phone + accounts shared by strangers: caught by generic rules |
| id_pack_mules | 52 | 0.99 | **0.00** | ranked high, but each mule account is a separate fragment over 2–4 weeks, beyond the 7-day merge window |
| kyc_rental_agent | 52 | **0.17** | **0.00** | exactly what the Task 11 local-helper discount treats as honest |

Totals: 81.9–85.1 on the default population, 73.3–80.2 on the foreign one (89.6 and 91.6 on the same foreign seeds
without the new families).

**Meaning:** one of three unseen families is caught; one is ranked but not grouped; one is missed because of a
trade-off we chose on purpose. The disclosure in the write-up matters: the same team (with the same AI assistant)
designed both, so we knew the rules while designing the families; we based them on public reports, not on our code.

## 8.8 Speed (latency)

Batch scoring of a whole file, one process, Python 3.11 (`report/results.md`):

| Applications | Time | Peak memory |
| --- | --- | --- |
| 5,000 | 0.3 s | 25 MB |
| 20,000 | 1.6 s | 65 MB |
| 50,000 | 8.2 s | 146 MB |
| 100,000 | 23.4 s | 279 MB |

**Stated latency budget:** at most 5 seconds for 5,000 applications and 60 seconds for 100,000, on one CPU core with
no network. The organisers allow 20 minutes. Time grows faster than linearly, mainly in person matching inside a
date-of-birth block (about 80% of the time, memo section 4).

## 8.9 What the results mean, all together

![Three levels of evidence. The further from our own data, the lower and more honest the number.](figures/fig_evidence.svg){width=100%}

::: {.box .key}
[The honest summary]{.boxtitle}

* On the families we designed for, the detector is **very strong** (98–99 default, 90–94 foreign).
* Against a **different honest population**, it loses 5–8 points, mostly because rotation rings stay split.
* Against **families it never saw**, it catches what shares devices, accounts or timing in ways the generic rules
  see, ranks slow account rings without rebuilding them, and **misses** local recruiters and rings that share
  nothing.
* It never needed to flag honest look-alikes to get these numbers: honest families, joint accounts and village
  centres stay near 0.
:::
