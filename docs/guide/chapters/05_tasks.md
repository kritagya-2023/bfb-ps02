# 5. Tasks and Changes

This is the story of how the detector was built, one task at a time. For every task you get the same five parts:

* **Problem**: what was wrong or missing;
* **Change**: what we changed in the code;
* **Why this way**: the alternatives and the reasoning;
* **Result**: what happened to the numbers;
* **Trade-off and lesson**: what it cost, and what we learned.

All numbers come from the task's write-up in `eval/experiments/` unless stated otherwise. "d" means our default
honest population and "f" the foreign one (section 7); "→" means "before → after".

## 5.0 The whole story on one page

| Step | Date | One-line summary | Rule(s) added | Main effect |
| --- | --- | --- | --- | --- |
| v0 | 13 Dec | First draft: generator, detector, evaluator | 17 rules + 5 soft rules | 97.6 on our own data |
| Task 1 | 13 Dec | Test harness, organisers' baseline, `--entry` flag | none | We can now compare versions |
| Task 2 | 13 Dec | 7-day window for fuzzy person matches; a merge rule rejected | none (window) | Fixed bug B3 |
| Task 3 | 14 Dec | A deliberately different "foreign" data profile | none | Exposed overfitting: 63–68 on foreign data |
| Task 4 | 14 Dec | Several people on one SIM | `sim_multi_people`, `family_sim` | Foreign 63–68 → 71–77 |
| Task 5 | 14 Dec | Strangers on one phone (phone rotation) | `strangers_on_phone` | Foreign → 77–80 |
| Task 6 | 14 Dec | Merge flagged fragments of one ring | (ring ids only) | Foreign → 91–94 |
| Task 7 | 14 Dec | Families applying together from one phone | `family_burst` | 75 honest ring ids → 0 under stress |
| Task 8 | 14 Dec | Rings hiding as household cells | (re-scoring step) | Probe ring recall 0 → 1.00 |
| Task 9 | 14 Dec | household_cells family and the evaluation suite | none | Found a name-format bug |
| Task 10 | 14 Dec | Read surnames in any name order | (name orientation) | Foreign household data +8 to +12 |
| Task 11 | 14 Dec | Phones shared within one district | `local_shared_phone` | ~58 honest ring ids → ~0 on probes |
| Task 12 | 14 Dec | Busy-district guard, surname-initial fix | (pre-pass) | Recovered most of Task 11's rotation loss |
| Task 13 | 14 Dec | Hub identifiers and long-silent links | (linking change) | Stress tests 30–67 → 90–99 |
| Task 14 | 14 Dec | Names in either order; **freeze** | (matching change) | The core attack: ring recall 0.20 → 1.00 |
| Submission | 14–15 Dec | LOFO test, 3 post-freeze families, ring view, memo, deck | none (frozen) | Honest held-out numbers; test set 81.7 |

![Average score on the plain generated datasets after each task (4 default datasets and 3 foreign datasets). Most of the gain on foreign data came from Tasks 4–6. Later tasks mostly protected honest people in stress tests, which these plain datasets do not contain, so their effect does not show here.](figures/fig_progress.svg){width=95%}

::: {.box .warn}
[Be careful when reading the chart]{.boxtitle}

The flat line after Task 6 does **not** mean Tasks 7–14 did nothing. They fixed problems that only appear when the
data contains honest households, local helpers, public terminals or reordered names. Those problems were measured
with probes and stress tests (described under each task), where the gains were often 8–60 points.
:::

<div class="task">

### v0: the first draft (commit `a9e83ac`, 13 Dec)

**What it contained.** The first version, marked "unreviewed", already had the full skeleton of the system: the
generator with the five default attack families (`payout_mule`, `device_farm`, `daisy_chain`, `identity_reuse`,
`sleeper_branch`) and an honest population with look-alikes; the detector with entity resolution, union-find, the
soft branch-and-pin stage and 17 scoring rules; the evaluator; and a copy of the organisers' checker. `PLAN.md` set
out the strategy (section 2.4).

**Result.** It passed the official checker with **97.6** on our own 5,000-row test set, in under a second.

**Lesson.** `PLAN.md` says it plainly: "That number shows the entry runs. It does not show the entry will win."
The test set was made by the same generator the detector was designed around. Everything after this was about
finding out where it would break on data we had not made.
</div>

<div class="task">

### Task 1: a test harness (commit `2259046`)

**Problem.** No tests, and no way to compare two versions of the detector.

**Change.**

* `tests/test_entity_resolution.py` and `tests/test_run_contract.py`: unit tests for person matching, and a
  "contract" test that `run.py` produces the right output format, deterministically.
* `tests/fixtures/tiny_applications.csv`: the 3 rings from the organisers' public sample, plus 7 honest rows (a
  family sharing a phone, a repeat borrower, a phone upgrade, a one-off applicant).
* `tools/baseline_run.py`: the organisers' starter baseline, copied unchanged, so we can always compare against it.
* `eval/evaluate.py --entry`: score *any* `run.py`, so "before" and "after" can be measured side by side.

**Why this way.** Known bugs were written as tests marked "expected failure", so they stay visible until fixed
(`tests/README.md`). Bug **B1** is still one of them today (a small spelling-rule order issue; see section 9).

**Lesson.** Every later task depended on this: without a baseline and regression tests, you cannot tell whether a
change helped.
</div>

<div class="task">

### Task 2: fuzzy matches must be close in time; a merge rule rejected (commit `3e6d0df`)

**Problem 1 (bug B3).** Person matching merged "Shabana Nayak, 1992-02-18" with "Sabina Nayak, 1992-02-17", 27 days
apart. Their name skeletons are identical (`sbn`) and the dates of birth are one day apart, but they are almost
certainly two people.

**Change 1.** A fuzzy match (spelling variant, initial, or date of birth off by one day) now links two applications
only when they were made within **7 days** of each other (`FUZZY_WINDOW_DAYS = 7`). An exact match still links at
any distance, so repeat borrowers stay one person.

**Problem 2 (bug B2).** A payout-mule ring paying into **two** accounts was reported as two separate rings.

**Change 2 (rejected).** The proposed fix: merge two flagged clusters that overlap in time and share a bank branch
code. The team accepted the B3 fix "subject to regression testing" but asked for this merge rule to be tested for
false merges first.

**Result.** We re-ran that experiment for this guide at the Task 2 commit, on dataset d7 [NEW IN THIS GUIDE]{.tag .new}:

| Variant | Data as generated | Branch codes squeezed into 25 branches |
| --- | --- | --- |
| No merge | 97.6 | 97.6 |
| Overlap + same branch (proposed) | **99.4** (3 merges, all correct) | **78.4** (38 merges, 35 wrong; ring recall 0.975 → 0.325) |
| Overlap only | 70.6 | 70.6 |
| Overlap + branch + same top reason | 99.4 | 94.2 (11 merges, 8 wrong) |

**Trade-off and lesson.** The proposed rule looked perfect on our data, only because our generator gave almost every
account a different branch. In real life, many villagers bank at the same rural branch. **A rule that only works
because of a quirk of your own generator is worse than no rule.** It was rejected. B2 was solved properly in Task 6.
</div>

<div class="task">

### Task 3: a "foreign" data profile to test generalisation (commit `439ea68`)

**Problem.** All our data came from one generator, written alongside the detector. How would we do on data written
by someone else?

**Change.** A second generator profile, `--profile foreign`, built on deliberately different assumptions: a small pool
of 40 bank branches shared by many people, second-hand phones, people with two bank accounts, SIM churn, continuous
loan amounts, initial-first ("K. Ramesh") and surname-first names, and five new attack families (`mule_slow`,
`device_rotation`, `sim_recycler`, `org_sample_style`, `big_ring`). The team decided to put this into the one existing
generator rather than a separate one. The AI disclosure was also added to the documents.

**Result.**

| Data | Organisers' baseline | v0 |
| --- | --- | --- |
| foreign seed 101 | 17.4 | **68.4** |
| foreign seed 202 | 17.5 | **62.9** |
| foreign seed 303 | 19.5 | **68.0** |
| (default seed 7, for comparison) | | 97.6 |

Diagnosis (from inspecting the clusters): no honest cluster was flagged, so the honest traps worked. The losses
came from three families: `mule_slow` (each of its 3–4 accounts became a separate fragment, ring recall 0),
`sim_recycler` (no rule for "several people on one SIM", so scores sat just under 0.5) and `device_rotation`
(several phones, each used by 2–4 people over a week, looks like honest phone sharing).

**Lesson.** Our ~98 was mostly fitted to our own generator. A 30-point drop on plausible but different data was the
single most important finding of the project. It set the agenda for Tasks 4–6.
</div>

<div class="task">

### Task 4: several people on one SIM (commit `0177277`)

**Problem.** `sim_recycler` rings (2 SIMs reused by 6–10 identities, each on a new phone) were invisible: there was a
rule for shared phones and shared accounts, but not for shared SIMs.

**Change.** Two rules, copies of the existing phone rules for SIMs:

* `sim_multi_people` (+1.0): several different people applied with one SIM;
* `family_sim` (−1.8): ...but they share a surname and a pin and applied more than 3 days apart (a family sharing a
  number).

No public-terminal discount for SIMs: a public web terminal has no shared SIM.

**Result.** Foreign 68.4 → **77.0**, 62.9 → **71.4**, 68.0 → **75.4**; `sim_recycler` ring recall 0.00 → **1.00**
on all three seeds. Default data unchanged; no honest application gained a ring id.

**Trade-off.** Neither profile had honest people sharing a SIM, so a probe added some (households, recycled numbers).
No false rings, but honest shared-SIM pairs moved up the ranking, and the 2%-FPR threshold rose from 0.039 to 0.047.

**Follow-up: a consolidated check after Task 4** (commit `a5e9656`, no code changes) listed the remaining weaknesses
in order of points at stake: phone rotation, `mule_slow` fragmentation, households applying together in a burst
getting ring ids, a ring-id/score inconsistency at exactly 0.5, and rings pretending to be households. Tasks 5–8
worked through this list.
</div>

<div class="task">

### Task 5: strangers on one phone (commit `6ffe4c5`)

**Problem.** `device_rotation` rings (a pool of 3–5 phones shared at random by unrelated people over a week) scored
low: each phone looked like an honest shared phone.

**Change.** `strangers_on_phone` (+1.5): on one phone (not a web terminal), 2 or more different people with 2 or more
different surnames applied within 3 days.

**Why this way.** Chosen by experiment, not by guessing. Tried: 2 or 3 people; a 3-day or 7-day window; weights 1.5,
2.5, 3.5.

* Weights 2.5 and 3.5 created new honest false positives. Rejected.
* Requiring 3 people helped less.
* The 7-day window created 6 new honest flags when 300 honest rows were injected; the 3-day window none.

So: **2 people, 3 days, weight 1.5**. A robustness check injected 50 or 150 honest stranger pairs into every dataset;
the rule still helped and added no honest flag.

**Result.** Foreign 77.0 → 77.6, 71.4 → **76.5**, 75.4 → **79.7**. `device_rotation` recall at 2% FPR 0.87 / 0.22 /
0.32 → **0.94 / 0.90 / 0.85**. Its ring recall did not change: the ring's phones still share nothing with each other,
so it stays split into one piece per phone.

**Trade-off.** Two honest strangers on one phone now score up to 0.329 instead of 0.100: still well below 0.5, but
higher in the ranking, which pushes the recall threshold up in data with many such pairs.
</div>

<div class="task">

### Task 6: merge flagged fragments of one ring (commit `3931820`)

**Problem.** Bug B2 in its strong form: `mule_slow` rings pay into 3–4 accounts at different branches. Union-find
gives one group per account. Every member is caught, but each piece covers less than half the ring (Jaccard < 0.5),
so **ring recall was 0**.

**Change.** After scoring, `merge_flagged_fragments()` gives one ring id (prefix `M`) to flagged groups (score ≥ 0.5
each) that belong together. All of these must hold:

| Condition | Value |
| --- | --- |
| Each fragment active for at most | 7 days (168 h) |
| Their activity windows overlap by at least | 60% of the shorter one |
| They are linked by the same kind of identifier (account, device or SIM shared by 2+ people) | at least one in common |
| Size ratio and time-span ratio | between 0.5 and 2 |
| Ratio of the average gap between applications | between 0.4 and 2.5 |
| Ratio of median amounts | between 0.33 and 3 |
| Difference in share of web applications | at most 0.5 |

**Scores never change. Only ring ids of rows that already had one change.**

**Why this way.** The team asked for at least two approaches to be compared experimentally before any code. Approach
B, restricted to already-flagged fragments, was chosen, with all scores left untouched. The "shape fingerprint"
(size, span, rhythm, amount, channel) is what stops the Task 2 failure: sharing a week and a branch is not enough.

**Result (as generated).** Foreign 77.6 → **91.4**, 76.5 → **90.6**, 79.7 → **93.8**. `mule_slow` ring recall 0 →
0.80 / 1.00 / 1.00. Default +0 to +0.7.

Of 64 merges over 14 runs: 42 joined pieces of one true ring; 4 wrongly joined two true rings of the same family in
the same week; 18 joined only honest groups; none mixed honest rows into a fraud ring.

::: {.box .learn}
[What we learned: an honest correction]{.boxtitle}

At first, the runs with injected hard honest rows seemed to gain a lot too. Looking closer, 18 merges joined pairs of
honest groups that were **already wrongly flagged**. Two false rings became one false ring, which raised ring
precision without the detector being any more right. The write-up corrected this: the real gain with hard honest
rows is about −0.3 to +0.3 (default) and +7.7 to +8.6 (foreign). **A metric can improve for the wrong reason;
always check what changed, not only the number.**
:::

**Trade-off.** Two rings of the same family active in the same week can be merged by mistake (ring recall on d7 fell
0.975 → 0.950). Slow rings spread over more than 7 days are still split (this comes back in the post-freeze test).
</div>

<div class="task">

### Task 7: honest families applying together from one phone (commit `e6384b5`)

**Problem.** An honest family of 3 (one surname, one pin, one phone, their own SIMs and accounts) applying within two
days scored **exactly** on the cut-off:

`base −4.0 + burst_people 3.0 + device_multi_people 1.0 = 0.0  →  sigmoid(0) = 0.5  →  ring id`

The family discount `family_device` only applied when the applications were more than 72 hours apart. Across the 14
runs of Task 6, 171 of the 179 honest groups near the cut-off were exactly this pattern.

**Change.** `family_burst` (−1.8): a burst on a shared phone by 2–4 people (the code allows at most
`FAMILY_MAX_PEOPLE = 4`) with one surname and one pin, **no shared SIM**, no shared account, each person applying
once.

**Why this way.** Five candidates were compared:

| Candidate | Idea | Why not chosen |
| --- | --- | --- |
| A_strict | give a ring id only when the score is *above* 0.5 | scores stay at 0.495, families still sit above the threshold; under mimicry loses every `sim_recycler` ring |
| B0 | drop the "> 72 h" condition from the family rules | also discounts rings sharing a SIM (`sim_recycler` ring recall 1.00 → 0.00 under mimicry) |
| B6 | new rule for phone **or** SIM | same problem, ring recall → 0.40 |
| **B7 (chosen)** | new rule, phone only, not when a SIM is shared | fixes families, keeps `sim_recycler` at 1.00 |
| B8 | as B7, households of at most 3 | misses honest families of 4 |

Weights 1.0 and 1.5 were too weak; 1.8 (the same as `family_device`) was as good as 3.0 on honest data and better
under mimicry.

**Result.** With 420 hard honest rows injected: d7 88.8 → **98.1**, d11 89.2 → **99.7**, f202 76.2 → **90.6**;
honest applications with a ring id 75 → **0** in every run. Ring recall unchanged in all 14 runs. It also removed
all the "ring id but score 0.495" rows found in Task 6.

**Trade-off (measured, not guessed).** The team asked for the fraud-evasion cost to be measured alongside. Two
evasion probes:

* **Mimicry** (each ring's members take one surname and pin): almost no loss.
* **Household cells** (a ring split into 3-person "families", one phone each): this is the real cost. Before, 40% of
  these rings got a correct ring id; after, none did.

**Lesson.** Every discount for honest behaviour is a door a fraudster can walk through. You must measure how wide
the door is. This finding became Task 8.
</div>

<div class="task">

### Task 8: rings hiding as several households (commit `9c85402`)

**Problem.** After Task 7, a ring could split into "cells" that each look like a household. With the untuned honest
families also present, these cells' application recall fell to 0.03 (default) and 0.01–0.17 (foreign).

**Which signals separate ring cells from honest families?** Measured on about 2,100 pairs of honest household cells
and 30 pairs of same-ring cells:

| Pair condition | Honest pairs | Same-ring pairs |
| --- | --- | --- |
| first applications within 48 h | 93–111 | 30 |
| ... and all amounts of both cells within a ×1.35 band | 25–38 | 30 |
| ... and the same 3-digit pin prefix | 0–5 | 0–2 |

Timing alone links far too many honest families. **Amount agreement across every member of both cells** is the
strongest signal: an honest family's amounts are independent, but a ring often asks for the same amount.

**Change.** `link_household_cells()`: two discounted household cells are linked when their first applications are
**within 24 hours**, all their amounts fall in one **×1.35 band**, their channel mix matches, and the band is
**uncommon** in this file (a "rarity guard": (share of all applications in that band) ^ (members − 1) ≤ 0.001).
Linked cells are scored again as one group with the ordinary rules, and get a ring id (`H`) only if that group
scores ≥ 0.5.

**Why this way.** Ring ids alone fixed ring recall but not the 50-point application metric; re-scoring fixed both
(probe application recall 0.03 → 1.00). 24 h beat 48 h. The rarity guard matters when most people ask for the same
few amounts (product tiers): without it, honest families were linked.

**Result.** On probes, rings with matching amounts recovered fully (application recall and ring recall 1.00). On all
existing datasets nothing changed at all (byte-identical), because they contained no household cells.

**Trade-off.** Cells asking for unrelated amounts are not recovered at all; with ±25% amount spread or cells starting
more than a day apart, recovery is only partial (ring recall about 0.7).
</div>

<div class="task">

### Task 9: household cells become a generator family; the evaluation suite (commit `f295cb9`)

**Change.** The generator gained an opt-in family `household_cells` (2–4 cells of 3–4 people, varying how well the
cells coordinate their amounts and start times) plus honest look-alike families (0.8% of honest groups). Default
outputs are byte-identical when the family is not requested. `eval/run_suite.py` was added: it builds the 14
standard datasets and scores several detector versions side by side, per family.

**Result.** On the `household_cells` family, pooled over 41 rings (application recall / ring recall):

| Detector | household_cells | What happened |
| --- | --- | --- |
| Task 6 | 0.92 / 0.68 | finds rings, but also flags every honest look-alike family |
| Task 7 | 0.87 / 0.20 | honest families safe, most rings lost |
| Task 8 | 0.93 / 0.61 | rings mostly back, honest families still safe |

**Finding.** On foreign household datasets, 32–88 honest rows per file got a ring id. The cause: the detector took
the last word of a name as the surname, but the foreign profile writes names like "C. Ajay" (for Ajay Choudhury) and
"Reddy Deepa". One family looked like three surnames, so the family discount did not apply and the stranger rule did.
</div>

<div class="task">

### Task 10: read surnames correctly in any name format (commit `159ed7b`)

**Change.** `orient_names()` turns each name the right way round using the whole file (section 4.9), and
`surname_set()` lets an initial join a full surname ("C." joins "Choudhury"). Only the household and stranger rules
use this; person matching is unchanged.

**Why this way.** A fixed rule per name cannot work, because both "K. Ramesh" (surname initial) and "R. Kumar"
(first-name initial) are common in India. Two variants were rejected: without initial-joining most of the gain was
lost (45 honest ring ids instead of 2.7); using orientation for person matching too added nothing.

**Result.** hf101 80.2 → **88.3**, hf202 77.6 → **87.6**, hf303 79.4 → **91.2** (ring precision about 0.45 → 0.80–0.90).
On plain foreign datasets 118–139 honest rows per file got lower scores and none went up.

**Trade-off.** Coincidences now count as families: "P. Fatima" and "Ravi Patel" (P joins Patel) on one rotation
phone look related, which cost f202 0.3 points (90.6 → 90.3).
</div>

<div class="task">

### Task 11: phones shared by people from one district (commit `7d21f8b`)

**Problem.** Task 11 was open-ended: "find the most valuable next improvement". The analysis found two areas with
room left: `device_rotation` on foreign data, and **honest shared phones in probes**, where 57–59 honest applications
per dataset still got a ring id. Real data will contain many honest shared phones, so the second was judged the
bigger risk.

**Rejected first.**

* *Linking phones used by strangers in the same week* (to catch rotation): +0.7 to +3.3 on foreign data, but on an honest
  stress probe (40 phones each used by 3 unrelated people in a week) it lost 3–8 points and added about 100 honest
  ring ids. With our fields, a rotation ring looks the same as honest shared phones that are busy in the same week.
* *Relaxing the Task 6 merge*: gains of 0.2–1.5, but it removes a deliberate false-merge guard.

**Change.** `local_shared_phone` (−2.5). It fires only when **all** of these hold: `strangers_on_phone` fired; 3 or
more people; every pin code starts with the same 3 digits (one postal district); each person applied once; no shared
account; no shared SIM. This describes a household with a married-in member, or a neighbour or shopkeeper helping
local people apply. A rotation ring recruits from wherever it can, so its people are usually from scattered
districts.

**Why weight 2.5?** Swept 1.5, 2.0, 2.5, 3.0: 1.5 was too weak, 2.0 left a few honest groups flagged, 2.5 and 3.0 were
equal, so the smaller was kept.

**Result.** Honest ring ids on the married-in-family probe 59 → **0** (default) and 57 → **0.3** (foreign); on a
new local-agent probe 18.5 → 1.5. Suite: 12 of 14 datasets identical.

**Trade-off (stated in the write-up).** A rotation ring that knows this rule can give all its members addresses in
one district. Simulated: foreign total 91.9 → 87.7, rotation application recall 0.88 → **0.33**. Judged acceptable
against ~58 honest ring ids per dataset, "but it is a real trade-off". The team asked for this to be investigated
before approving more.

**Side finding.** A surname-initial bug: "Y." did not join "Yadav" because the initial was compared with the
surname's skeleton (`idv`), not its first letter. Left for a separate task to keep this one to one rule.
</div>

<div class="task">

### Task 12: busy-district guard and the surname-initial fix (commit `04488ba`)

**Problem.** Task 11's discount let one-district rotation rings hide.

**Change.**

1. **Busy-district guard** (`busy_districts()`, `BUSY_DISTRICT_PHONES = 2`): a "local stranger phone" does **not** get
   the Task 11 discount while 2 or more *other* such phones in the same district are active over overlapping days.
   One helper's phone in a district is normal; three at once looks like a ring rotating phones.
2. **Surname-initial fix**: an initial now joins a surname that starts with the same written letter ("Y." joins
   Yadav, also Wani, Zaidi, Qureshi, Phukan).

**Why this way.** The team asked for the trade-off to be reviewed first, then chose this guard over alternatives:

| Alternative | Rotation-local app recall | Honest ids on dense helpers | Verdict |
| --- | --- | --- | --- |
| Household-only discount | 0.88 (full) | 18.5 / 17.7 (Task 11's fix lost) | rejected |
| Tighter time windows (2 or 3 days) | 0.43–0.55 | 5–11 | same trade-off curve |
| Link busy phones into one ring | no ring-recall gain | 65 | rejected |
| **Guard, threshold 2 (chosen)** | **0.74** | **17** | chosen |

A threshold of 1 added little and brought back honest flags; 3 lost most of the gain.

**Result.** All 14 suite datasets identical to Task 11. One-district rotation: total 87.7 → **90.6**, rotation app
recall 0.33 → **0.74** (0.88 before Task 11).

**Trade-off.** If honest helper phones are packed densely (about 10 per district per month in the same weeks), 17 of
the 28 pre-Task-11 honest ring ids come back. Every guard setting traded these two at about the same rate.
</div>

<div class="task">

### Task 13: hub identifiers and long-silent links (commit `90218b8`)

**Problem.** This task asked a different question: what breaks the detector **outright** on data we did not
generate? Answer: union-find linked any shared value. One value used by many unrelated people (a cyber-cafe terminal,
a placeholder like "0000", a web channel with no real SIM) glued a ring to hundreds of honest people.

| Stress scenario (Task 12 detector) | Default total | Foreign total |
| --- | --- | --- |
| every web application has one placeholder SIM | 59.9 | 30.1 |
| 5% of rows have a placeholder account | 65.4 | 40.2 |
| one member per ring applies once from a public terminal | 62.5 | 49.8 |

These were by far the largest losses found in the whole project.

**What separates a hub from a ring identifier?** For every value used by 5+ people, the share of those people seen
in its busiest 7 days: ring values **0.57–1.00**; honest public-terminal values **0.15–0.43**. Rings come in bursts;
public values are used steadily.

![Rings use a shared value in a burst; public terminals and placeholders are used steadily. The busiest-week share separates them.](figures/fig_hub.svg){width=95%}

**Change.**

* `hub_identifiers()`: a value used by **5+ people** with **less than half** of them in its busiest **7 days** is a
  hub, and links nothing. Blank values link nothing.
* `link_keys()`: a device, SIM or account silent for more than **21 days** starts a new link. The person id always
  links.

**Why 21 days and not 14?** 14 was slightly better on the stress tests, but the slowest link inside any generated
ring is 12.2 days (`daisy_chain`), leaving only 1.8 days of margin. 21 was chosen for safety on unseen slow rings.
Rejected: a span-only hub rule (turned a device-farm phone into a "hub"), fixed 3-day buckets, re-linking bursts
inside a hub (made coincidental honest bursts into rings).

**Result.** Placeholder SIM on web: 59.9 → **98.9** (default), 30.1 → **91.6** (foreign). All stress scenarios back
to 85–99. Suite: 9 of 14 identical, 5 foreign datasets +0.2 to +0.8. No earlier probe got worse. An ablation showed
the hub rule fixes the placeholder scenarios and the 21-day gap fixes the family-phone glue, independently.

**Trade-off.** A ring working *entirely* from public terminals loses its link through the terminal: application
recall for those rings is 0.53 (default) and 0.32 (foreign).
</div>

<div class="task">

### Final review, then Task 14: names in either order, and the freeze (commit `73a9190`)

**The final review** (team project notes, before Task 14) checked whether to keep engineering. Findings:

* **Input format robustness**: 13 of 15 format changes (time zones, upper case, extra columns, shuffled rows...)
  changed no score at all; none crashed.
* **Overfitting to our seeds**: on 17 fresh datasets the default population scored the same (mean 98.8); the foreign
  one about 1.5 points lower than on the seeds we tuned on (mean 90.6). Mild overfitting on foreign data.
* **A blind spot in the core attack**: one identity applying from many phones as "Ramesh Yadav", "Yadav Ramesh",
  "Ramesh Kumar Yadav", "Y. Ramesh" was split into several people, because person matching compared names in the
  order written. Ring recall 0.20 (within 3 days) and 0.00 (over 21 days).

**Change (Task 14).** `same_person()` also accepts a match with one name turned round. The date-of-birth key and the
7-day fuzzy window are still required.

**Result.** The attack probe: ring recall 0.20 → **1.00** (3 days), 0.00 → **0.70** (21 days). Suite: 13 of 14
identical, hf101 −0.1. Fresh holdout: 16 of 17 identical. One honest collision appeared: "R. Pankaj" and "Pankaj
Rajbongshi", same date of birth, 7 days apart, now count as one person (f501 91.0 → 90.2). The write-up notes that a
human analyst would probably merge them too.

**The freeze.** The team approved this change and then **froze the detector** at this commit. From here on, nothing
in `detector/core.py` changed. This matters for honesty: everything tested afterwards is a fair test of a fixed
detector.
</div>

<div class="task">

### Submission preparation (commits `a5834e8` to `291f1fc`, 14–15 Dec)

No detector changes. Five pieces of work:

1. **Leave-one-family-out test** (`eval/lofo.py`, commit `a5834e8`). The team required the held-out family to be
   genuinely excluded from tuning. Our weights are hand-set, so the honest version refits the weights by logistic
   regression without the held-out family. Results and meaning in section 8.6.
2. **Three attack families designed after the freeze** (commit `e2d55d0`), each from a publicly reported Indian fraud
   pattern: `id_pack_mules`, `kyc_rental_agent`, `sim_swap_takeover`. They became part of our submitted test set,
   which made our own score drop from 98.1 to **81.7** on purpose (section 8.7). The team decided to finish the
   deliverables before exploring a fix for the missed local-recruiter rings, with any detector change brought to the
   team first.
3. **Analyst ring view** (`tools/ring_view.py`, commit `5cf2f88`): one offline HTML page, one screen per ring.
4. **Memo, results and assumptions** (commit `efa1676`): `report/memo.pdf` built from three Markdown files; every
   generator assumption tied to a public source or marked as our own.
5. **Deck** (commits `b19bd6f`, `223177e`, `291f1fc`) and the README team name and Team ID (`4ab1e6c`).
</div>

## 5.1 Decisions the team made

From the README's list of team decisions:

| When | Decision |
| --- | --- |
| Task 2 | Accept the B3 fix only "subject to regression testing"; test the B2 merge rule for false merges first, then reject it |
| Task 3 | Put new data scenarios into the single existing generator |
| Task 6 | Compare at least two reconstruction approaches before any code; choose approach B, flagged fragments only, scores unchanged |
| Task 7 | Fix honest-family false positives with the fraud-evasion cost measured before and after |
| Task 8 | Link household cells through coordination signals, checked against untuned honest families |
| Tasks 9–10 | Make household cells a generator family; fix the name-format problem on both profiles |
| Task 11 | Let Claude choose the next improvement, on condition of before/after results and no significant regressions |
| Task 12 | Investigate Task 11's trade-off first; choose the busy-district guard; add the surname-initial fix |
| Task 13 | Find and fix the most important remaining weakness, against stress tests |
| Task 14 | Approve the name-order fix, then freeze the detector |
| Submission | Held-out family genuinely excluded in LOFO; 2–3 realistic new families for the test set; finish deliverables before exploring the local-recruiter fix |

## 5.2 The big lessons

::: {.box .learn}
[What the whole task history taught us]{.boxtitle}

1. **Your own data flatters you.** 98 on our generator, 63–68 on a different one (Task 3), 81.7 once we added
   families designed after the freeze.
2. **Every honest discount is a door for fraud** (Tasks 7, 11). Measure the evasion cost every time.
3. **Every fraud rule can hurt honest people** (Tasks 4, 5, 13). Test it on honest probes, especially ones not used
   to design it.
4. **One shared value can glue everything** (Task 13). Graph methods need protection against hubs.
5. **Some patterns cannot be separated with the fields we have** (rotation rings vs honest busy phones, Task 11; local
   recruiters vs local helpers, post-freeze). Then you choose a trade-off on purpose and write it down.
6. **A number can improve for the wrong reason** (Task 6's honest merges). Look at *what* changed.
:::
