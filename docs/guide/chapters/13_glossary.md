# 13. Glossary and Quick Revision

## 13.1 Glossary

| Term | Meaning |
| --- | --- |
| **Ablation** | switching off one part of a change to see what that part alone does |
| **Application** | one loan request: one row of `applications.csv` |
| **Attack family** | one style of fraud ring (e.g. `payout_mule`); each ring is one random instance of a family |
| **Baseline** | (1) the organisers' starter detector (`tools/baseline_run.py`), scoring 17.9 on our test set; (2) in a task write-up, the detector version before the change |
| **Blocking** | only comparing records that share a cheap key (for us, a possible date of birth) instead of all pairs |
| **Burst** | many applications in a short time; rings act in bursts |
| **Busy district** | Task 12: a district with 3+ "local stranger phones" active at the same time; they lose the local-helper discount |
| **Checker** | `tools/bfb_checker.py`, the organisers' script that validates and scores an entry exactly as they will |
| **Component / hard group** | applications connected through shared devices, SIMs, accounts or persons (found by union-find) |
| **CSC** | Common Service Centre: a government-backed village kiosk where an operator helps people apply online |
| **Default profile / population** | our first honest population and its 5 attack families (`d7`, `d11`, ...) |
| **Deterministic** | the same input always gives the same output |
| **District** | in our code, the first 3 digits of a pin code |
| **Edit distance** | number of single-letter changes between two words; we only check "0 or 1" (`edit1`) |
| **Entity resolution** | deciding which records belong to the same real person |
| **Evasion** | a ring changing its behaviour to avoid a rule (e.g. pretending to be households) |
| **False positive** | an honest application flagged as fraud |
| **Feature** | a yes/no (or small count) fact about a group, e.g. "several people share one account" |
| **Foreign profile / population** | our second, deliberately different honest population and 5 families (`f101`, ...) |
| **FPR** | false positive rate: share of honest applications flagged |
| **Fragment** | a piece of one ring that union-find separated from the rest |
| **Freeze** | the moment (commit `73a9190`) after which the detector was never changed |
| **Fuzzy match** | a person match that allows spelling variants, initials or a DOB one day off; only within 7 days |
| **Generator** | `gen/generate.py`: makes synthetic applications and labels |
| **Hash** | a scrambled version of a value; equal values give equal hashes, but the original cannot be read |
| **Held-out** | kept away while designing, used once to test |
| **Honest look-alike** | an honest applicant who shares things like a ring member (family phone, CSC, joint account) |
| **Hub identifier** | Task 13: a device/SIM/account used by 5+ people, under half of them in its busiest week; it links nothing |
| **IFSC** | Indian bank branch code, e.g. SBIN0711580 |
| **Jaccard similarity** | overlap ÷ union of two sets; a predicted ring matches a true ring at ≥ 0.5 |
| **Label** | the true answer: which ring (if any) an application belongs to (`labels.csv`) |
| **L2 prior / penalty** | a gentle pull of fitted weights towards zero, against overfitting |
| **LOFO** | leave-one-family-out: refit weights without one family, test on it |
| **Logistic regression** | a model that fits weights for a weighted sum + sigmoid |
| **Logit** | the weighted sum before the sigmoid (log-odds); 0 means a score of 0.5 |
| **Median** | the middle value of a sorted list (our code takes the upper middle for even counts) |
| **Mule account** | a bank account that collects loan money for a ring |
| **Overfitting** | fitting accidents of the tuning data, so new data scores lower |
| **Percentile** | the value below which a given share of a list falls; `amt_q90` is the 90th percentile of amounts |
| **Person id** | the id entity resolution gives to all applications of one person |
| **Pin code** | 6-digit Indian postal code |
| **Precision / recall** | share of flagged that are real / share of real that are flagged |
| **Probe** | a small hand-made scenario injected into a dataset to test one behaviour |
| **Recall at 2% FPR** | share of ring members scored above the threshold that only 2% of honest applications exceed |
| **Regression test** | re-running old tests to make sure a change broke nothing |
| **Ring** | a group of applications made in coordination to defraud the lender |
| **Ring id** | the label we give to a predicted ring (`G`, `S`, `M` or `H` + a number) |
| **Ring precision / ring recall** | share of our ring ids that match a true ring / share of true rings we match |
| **Ring view** | `tools/ring_view.py`: one screen per flagged ring for an analyst |
| **Seed** | the number that fixes a random generator, so the same seed gives the same data |
| **Sigmoid** | `1 / (1 + e^(−x))`: turns any logit into a score between 0 and 1 |
| **Skeleton** | our phonetic simplification of a name word (`Choudhury` → `cdr`) |
| **Sliding window** | checking every stretch of a given length in time-sorted data |
| **Soft group** | applications with no shared identifier grouped by (bank branch, pin code) |
| **Stress test** | a scenario designed to break the detector (e.g. a placeholder SIM on every web application) |
| **Suite** | the 14 standard generated datasets scored by `eval/run_suite.py` |
| **Tie-breaker** | the tiny amount-based term added to scores so equal scores are rare |
| **Union-find** | a data structure that finds connected groups quickly (`find`, `union`) |
| **Weight** | how much a rule adds to (or subtracts from) the logit |

## 13.2 Numbers to remember

| Number | What it is |
| --- | --- |
| **11** | input columns per application |
| **5,000** | applications in a test file; 287 ring rows (5.7%) and 40 rings in ours |
| **14** | attack families in our generator (5 default, 5 foreign, household cells, 3 post-freeze) |
| **14** | numbered tasks; the detector was frozen at the end of Task 14 (commit `73a9190`) |
| **50 / 25 / 25** | weights of recall at 2% FPR / ring precision / ring recall in the score |
| **2%** | the false-positive budget in the main metric |
| **0.5** | Jaccard needed for a ring match; also the score needed for a ring id |
| **−4.0** | base logit of a hard group (soft groups: −5.5) |
| **21 + 5** | hard rules + soft rules |
| **7 days** | fuzzy person-match window; also the fragment-merge span and the hub's "busiest week" |
| **3 days** | the stranger window and the burst span (72 h) |
| **21 days** | silence after which a shared identifier starts a new link |
| **5 people / 0.5** | the hub test: 5+ people, under half in the busiest week |
| **81.7** | our score on our submitted test set (0.875 / 0.769 / 0.750) |
| **17.9** | the organisers' baseline on the same test set |
| **98.1–99.7** | our score on the default datasets |
| **90.6–94.2** | our score on the foreign datasets |
| **63–68** | v0 on the foreign datasets (Task 3): the overfitting wake-up call |
| **61, 49, 63, 0, 0 of 64** | LOFO rings matched for payout_mule, device_farm, daisy_chain, identity_reuse, sleeper_branch |
| **52 / 0 / 0 of 52** | post-freeze rings matched: sim_swap_takeover / id_pack_mules / kyc_rental_agent |
| **0.3 s / 23.4 s** | time for 5,000 / 100,000 applications |
| **117** | tests (1 expected failure: bug B1) |

## 13.3 The pipeline in ten lines

1. Clean identifiers (trim, lower case).
2. Turn names the right way round using the whole file.
3. Give each application a person id (DOB key + name match; fuzzy only within 7 days).
4. Build link keys: device, SIM, account, person; hubs and blanks link nothing; 21-day silence starts a new link.
5. Union-find into hard groups.
6. Mark busy districts.
7. Score each group: −4.0 + Σ weights → sigmoid; ring id `G` at ≥ 0.5.
8. Soft groups by (branch, pin) for applications without a ring id; ring id `S` at ≥ 0.5.
9. Merge flagged fragments of one ring (`M`); link household cells and re-score (`H`).
10. Final score = score × 0.99 + amount tie-breaker.

## 13.4 The fourteen tasks in fourteen lines

::: {.keep}
| Task | One line |
| --- | --- |
| 1 | Tests, the organisers' baseline, and before/after comparison |
| 2 | Fuzzy person matches only within 7 days (bug B3); a branch-based merge rejected |
| 3 | A foreign data profile: v0 drops from ~98 to 63–68 |
| 4 | Several people on one SIM (`sim_multi_people`, `family_sim`) |
| 5 | Strangers on one phone (`strangers_on_phone`, +1.5) |
| 6 | One ring id for flagged fragments active together with the same shape |
| 7 | Households applying together from one phone (`family_burst`, −1.8) |
| 8 | Link household-sized cells that start together and ask for the same uncommon amount |
| 9 | household_cells generator family and the evaluation suite |
| 10 | Read surnames in surname-first and initial-first names |
| 11 | Phones shared by people of one district (`local_shared_phone`, −2.5) |
| 12 | Busy-district guard; "Y." joins "Yadav" |
| 13 | Hub identifiers link nothing; 21-day silence breaks links |
| 14 | Names match in either order; detector frozen |
:::

## 13.5 Self-test

Try to answer without looking, then check the section in brackets.

1. Why does the organisers' baseline get a recall of exactly zero on our test set? (8.1)
2. A group has one shared account used by 2 people with one surname and one pin. Which two rules fire, and what is
   the score? (6.2, 6.5)
3. What is the difference between a hard group and a soft group? (3.2)
4. Why does a ring split into three equal fragments get no credit for ring recall? (4.6)
5. Which task made the biggest difference on foreign data, and how? (5, Task 6)
6. What did Task 7 fix, and what door did it open? (5, Task 7)
7. How does the detector tell a public terminal from a ring's shared phone? (5, Task 13)
8. Name two families that were designed after the freeze and explain how each one beats us. (8.7)
9. What does "upper bound" mean in the LOFO write-up? (8.6)
10. Why is a group with logit exactly 0 written as 0.495 but still given a ring id? (3.2)

::: {.box .check}
[Short answers]{.boxtitle}

1: 299 honest service-centre users score 1.0, so the 2% threshold is 1.0 and nothing is above it.
2: `acct_multi_people` (+2.6) and `joint_account` (−2.4): −4.0 + 2.6 − 2.4 = −3.8, score 0.022.
3: hard = linked by a shared identifier or person; soft = sharing nothing but branch and pin.
4: each fragment has Jaccard about 0.33 with the true ring, below 0.5.
5: Task 6 (fragment merge): foreign 77–80 → 91–94, mule_slow ring recall 0 → 0.80–1.00.
6: honest households applying together got ring ids (score exactly 0.5); it opened the "household cells" evasion,
   partly closed by Task 8.
7: busiest-week share: rings ≥ 0.57, public terminals ≤ 0.43; hubs (5+ people, < 0.5) link nothing.
8: id_pack_mules (slow account rotation, fragments over weeks) and kyc_rental_agent (looks like an honest local
   helper's phone).
9: rule definitions were still written with all families in view, so a team that never imagined the family would do
   at best this well.
10: the ring decision uses the raw score (0.5 ≥ 0.5); the written score is × 0.99 plus a tiny tie-breaker.
:::
