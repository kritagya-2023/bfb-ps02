# 3. System Architecture

This section follows one file of applications through the detector, step by step. Everything here happens inside
one function, `detect(rows)` in `detector/core.py`, which `run.py` calls.

## 3.1 The outside: what `run.py` does

`run.py` is only 40 lines. It:

1. reads the input CSV into a list of rows (each row is a Python dictionary of the 11 columns);
2. calls `detect(rows)`, which returns, for every row, a score, a ring id and a reasons string;
3. writes `scores.csv` with `application_id, fraud_score, ring_id`;
4. if `--explain reasons.csv` is given, also writes the plain-language reasons for every row.

It reads nothing else (no network, no model files), uses only the Python standard library, and has no randomness,
so it gives the same answer every time. These are rules of the hackathon.

## 3.2 The inside: the pipeline

![The detector's pipeline. Steps 0–4 build groups, step 5 scores them, steps 6–8 repair groups that steps 0–4 got wrong, and step 9 writes the final numbers. The task numbers show when each part was added.](figures/fig_pipeline.svg){width=100%}

### Step 0. Clean the identifiers

Device ids, SIM hashes and account hashes are trimmed and lower-cased, so `ABC123 ` and `abc123` count as the same
value.

### Step 1. Turn names the right way round (Task 10)

Indian names are written in different orders: "Ramesh Kumar", "Kumar Ramesh" (surname first), "K. Ramesh" (surname
initial first), "R. Kumar" (first-name initial). One name alone cannot tell you which word is the surname. But the
whole file can: a word that is usually written last is probably a surname. `orient_names()` counts, for every word,
how often it is written first and how often last, and turns a name round if its first word looks more like a
surname than its last word. The result is used by the "family" and "strangers" rules, which need to know surnames.

### Step 2. Decide who is the same person (entity resolution)

`resolve_people()` gives every application a **person id**. Two applications get the same person id when their
dates of birth match (or are one day apart, or have day and month swapped) **and** their names match after
allowing for spelling variants, initials and word order. A loose ("fuzzy") match only counts if the two applications
were made within 7 days of each other. Section 4.1 explains exactly how.

This is the step that catches "one person, many phones": five applications from five phones become **one person**.

### Step 3. Decide what links applications (Task 13)

Applications are linked when they share a **device**, a **SIM**, a **payout account**, or a **person id**. Three
exceptions stop one shared value from gluing unrelated people together:

* **Blank values link nothing.**
* **Hub values link nothing.** A hub is a device, SIM or account used by 5 or more different people, spread so
  evenly over time that fewer than half of them appear in its busiest week. That is what a public terminal or a
  placeholder value ("0000") looks like. Rings work in bursts; hubs are used steadily.
* **Long silence breaks a link.** If a device, SIM or account is not seen for more than 21 days, its next use starts
  a fresh link. A phone handed to a relative a month later does not join the relative to a ring.

The person id always links, so a repeat borrower stays one group however far apart they apply.

### Step 4. Build groups with union-find

All the links from step 3 are fed into **union-find** (section 4.2), a fast way to find "connected groups": if A
shares a phone with B, and B shares an account with C, then A, B and C end up in one group, even though A and C share
nothing directly. These are called **hard groups** (or components), because they are held together by hard evidence:
exact shared identifiers.

Most applications end up alone in a group of size 1. In our test set there are 3,579 single applications and 488
groups of two or more [NEW IN THIS GUIDE]{.tag .new}.

### Step 5. Score every group

For every hard group with at least 2 applications:

1. A **busy-district check** runs first (Task 12): is this group one of three or more "phones used by local
   strangers" active in the same district at the same time? If so, it will not get the local-helper discount.
2. `group_features()` checks about 20 yes/no questions about the group ("are several different people paid into
   one account?", "do they all share one surname and pin?"). Each answer that is "yes" is called a **feature**.
3. Each feature has a **weight**: positive weights are evidence of a ring, negative weights are honest explanations.
   The weights are added to a starting value of −4.0. The total is called the **logit**.
4. The logit is squashed into a score between 0 and 1 by the **sigmoid** function (section 4.3). A logit of 0 gives
   0.5.
5. Every application in the group gets the group's score. If the score is **0.5 or more**, the group gets a
   **ring id** starting with `G` (for example `G00850`).
6. The reasons are the plain-language sentences of the positive features, strongest first.

A single application (group of size 1) is not scored here; it keeps a score of 0 unless step 6 finds it.

### Step 6. Soft groups: rings that share nothing (from v0)

Some rings share no identifier at all. Our `sleeper_branch` family is like that: different phones, SIMs and
accounts, but all accounts at **one bank branch**, all applicants in **one pin code**, asking for near-maximum
amounts. Step 4 cannot find them. So every application that does not already have a ring id is grouped again by
(bank branch code, pin code). A soft group with at least 4 different people is scored with 5 separate **soft rules**
(near-maximum amounts, birth years in one year, regular spacing, one channel). If an application scores higher here
than in step 5, it takes the higher score; at 0.5 or more it gets a ring id starting with `S`.

### Step 7. Merge fragments of one ring (Task 6)

Union-find can split one ring into pieces. Example: a mule ring paying into 3 different accounts, with no other
shared value, becomes 3 separate groups. If two flagged groups (score ≥ 0.5 each) were active in the same week, are
linked by the same kind of identifier, and have a similar shape (size, time span, rhythm, amount level, channel mix),
they get one shared ring id starting with `M`. **This step changes only ring ids, never scores.**

### Step 8. Link household-sized cells (Task 8)

A clever ring can split into small "cells" that each look like an honest household (3–4 people, one phone, one
surname). Step 5 discounts each cell as a family. This step looks at those discounted cells: if several of them
started within a day of each other and **all** of their members asked for nearly the same uncommon amount, they are
scored again as one group. If that combined group scores 0.5 or more, they get a ring id starting with `H`.

### Step 9. Write the final score

The final score for each application is

`fraud_score = min(1, round(score × 0.99 + 0.001 × min(amount, 50000) / 50000, 6))`

The small extra term is a **tie-breaker**: it adds at most 0.001, a bit more for larger amounts. Without it,
hundreds of applications would have exactly the same score, and the 2%-FPR threshold (section 8) would be decided by
ties. Because of the × 0.99, a group that scored exactly 0.5 shows as 0.495 in the output, even though it got a ring
id.

## 3.3 Ring id prefixes at a glance

| Prefix | Made in | Meaning |
| --- | --- | --- |
| `G` | Step 5 | A hard group (shared identifiers or person) scored ≥ 0.5 |
| `S` | Step 6 | A soft group (same branch and pin, nothing shared) scored ≥ 0.5 |
| `M` | Step 7 | Several flagged hard groups merged into one ring |
| `H` | Step 8 | Several household-like cells linked into one ring |

The number after the letter is just the row number of the group's first application. It has no other meaning.

## 3.4 Around the detector

| Tool | Command | What it gives you |
| --- | --- | --- |
| Generator | `python gen/generate.py --out DIR --seed 11` | `applications.csv`, `labels.csv` (the answers) and `families.csv` (which family each ring is) |
| Evaluator | `python eval/evaluate.py --data DIR` | The official score plus a per-family table |
| Suite | `python eval/run_suite.py` | The evaluator on 14 standard datasets, for one or more detector versions |
| Held-out test | `python eval/lofo.py --weights` | The leave-one-family-out table (about 1 minute) |
| Organisers' checker | `python tools/bfb_checker.py --problem PS-02 --repo . --run` | Exactly what the organisers run: layout, test-case validation, two runs, score |
| Ring view | `python tools/ring_view.py --input FILE --out ring_view.html` | One offline web page, one screen per flagged ring |

::: {.box .key}
[Key idea]{.boxtitle}

The detector has two halves. **Steps 0–4 decide who belongs together** (people and groups). **Step 5 decides how
suspicious each group is** (features, weights, score). Steps 6–8 fix the cases where grouping alone gets it wrong:
rings that share nothing, rings split into pieces, and rings dressed up as households.
:::
