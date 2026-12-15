# 4. Technical Concepts

This section teaches every important idea used in the project. Each one starts with the plain idea, then shows how
our code uses it. You can read the parts in any order.

## 4.1 Entity resolution: "are these two applications the same person?"

**Entity resolution** means deciding when two records describe the same real-world thing (here, the same person),
even when they are written differently. It is the heart of "one person, many phones".

### The written rule

From the memo (section 2) and `ER_RULES` in the code:

> Two applications are the same person when **(1)** the dates of birth match, differ by one day, or have day and
> month swapped, **and (2)** the names match, in either word order. An **exact** match always links. A **fuzzy**
> match links only when the two applications were made **within 7 days** of each other.

### Building block 1: cleaning a name into two words

`name_tokens()` lower-cases the name, splits it on spaces and dots, replaces common aliases (`md`, `mohd`,
`mohammad`, `muhammad` → `mohammed`; `laxmi` → `lakshmi`) and drops titles (`smt`, `shri`, `sri`, `mr`, `mrs`, `ms`,
`dr`, `kumari`). It keeps only the **first** and **last** words. So "Smt. Laxmi Devi" becomes (`lakshmi`, `devi`), and
"Ramesh Kumar Yadav" becomes (`ramesh`, `yadav`).

### Building block 2: the phonetic skeleton

Indian names are spelt in many ways in English letters. `skeleton()` turns a word into a rough "sound skeleton" so
spelling variants collapse together:

1. replace letter pairs that sound alike: `ph→f`, `sh→s`, `kh→k`, `gh→g`, `th→t`, `dh→d`, `bh→b`, `ch→c`, `w→v`,
   `z→j`, `q→k`, `x→ks`, `ee→i`, `oo→u`, `y→i`, `ow→au`;
2. squeeze doubled letters (`ll→l`);
3. drop a final `a` from words longer than 3 letters;
4. keep the first letter, and drop all vowels after it.

Real outputs (run on the frozen code):

| Word | Skeleton | Word | Skeleton | Same? |
| --- | --- | --- | --- | --- |
| Choudhury | `cdr` | Chaudhary | `cdr` | yes |
| Lakshmi | `lksm` | Laxmi | `lksm` | yes |
| Pradeep | `prdp` | Pardeep | `prdp` | yes |
| Hussain | `hsn` | Husain | `hsn` | yes |
| Jyoti | `jt` | Jyothi | `jt` | yes |
| Shabana | `sbn` | Sabina | `sbn` | yes (a different name! see Task 2) |
| Choudhury | `cdr` | Chowdhury | `cvdr` | no, but one edit apart, so still a match |

### Building block 3: when do two words match?

`tok_match(a, b)` says two name words match if any of these is true:

* one of them is empty (a one-word name);
* one of them is a single letter (an initial) and it equals the other's first letter (`a` matches `arjun`);
* their skeletons are equal;
* their skeletons are **one edit apart** (one letter added, removed or changed: `cvdr` vs `cdr`);
* the raw words are one edit apart (`arju` vs `arjun`).

"One edit apart" is a tiny version of **edit distance** (Levenshtein distance): the number of single-letter changes
needed to turn one word into another. Our `edit1()` only checks whether that number is 0 or 1, which is much faster
than computing it in full.

### Building block 4: names in either order (Task 14)

`same_person(p, q)` says two (first, last) pairs match if first matches first and last matches last, **or** if
they match after turning one name round. So "Yadav Ramesh" and "Y. Ramesh" both match "Ramesh Yadav".

### Building block 5: blocking by date of birth

Comparing every application with every other one would mean 5,000 × 5,000 / 2 ≈ 12.5 million comparisons. Instead
we use **blocking**: only compare applications whose dates of birth could match. For each date of birth, `dob_keys()`
makes a small set of keys: the date itself, the day before, the day after, and the day/month swap (if the day is 12
or less). For example 1994-03-04 gives 1994-03-03, 1994-03-04, 1994-03-05 and 1994-04-03. Only applications that
share a key are compared. This is a standard trick in entity resolution: a cheap filter first, an expensive check
only on the few candidates left.

### Building block 6: exact versus fuzzy, and the 7-day window (Task 2)

* **Exact match**: same normalised first and last name and the same date of birth. Always linked, however far apart
  in time (a repeat borrower).
* **Fuzzy match**: anything looser (spelling variant, initial, date of birth one day off). Linked only if the two
  applications were made **within 7 days** (`FUZZY_WINDOW_DAYS = 7`).

Why: two loose resemblances weeks apart are more often two different people. The bug that taught us this (B3):
"Shabana Nayak, born 1992-02-18" and "Sabina Nayak, born 1992-02-17", 27 days apart, were being merged into one
person.

### Putting it together: a real example from our test set

Ring R2 (a `device_farm` ring) contains these applications, all from one phone on 28 Sep 2026:

| Time | Name | Date of birth | Person? |
| --- | --- | --- | --- |
| 07:40 | Arjun P | 1994-03-03 | person 1 |
| 08:03 | A. Paswan | 1994-03-04 | person 1: `arjun`~`a` (initial), `p`~`paswan` (initial), DOB one day off, 23 minutes apart |
| 09:34 | Dhruba Ghosh | 1998-06-21 | person 2 (a different date of birth, never compared) |
| 11:14 | Arju P | 1994-03-04 | person 1: `arju`~`arjun` (one edit), DOB one day off, same morning |

So the detector sees **2 people**, one of whom applied 3 times with 3 different SIMs and bank accounts. That is
exactly the "one person, many phones" pattern, and the rule `person_multi_kit` fires (section 11).

::: {.box .warn}
[Be careful]{.boxtitle}

Fuzzy matching is a trade-off. Looser matching catches more disguised identities but also merges more unrelated
people who happen to share a birthday and a similar name. Every widening of the rule (Task 14's word order, for
example) was tested on honest data to see how many accidental merges it caused.
:::

## 4.2 Graphs and union-find: "who is connected to whom?"

A **graph** is a set of dots (called **nodes**) joined by lines (called **edges**). In our project each application
is a node, and two applications get an edge when they share a device, SIM, payout account or person id.

A **connected component** is a set of nodes where you can walk from any node to any other along edges. That is
exactly our notion of a group: if A shares a phone with B and B shares an account with C, then A, B and C are one
component, even though A and C share nothing directly.

![Six applications. A, B and C are joined through a shared phone and a shared account; D and E share a SIM; F shares nothing. Union-find turns this into three groups.](figures/fig_unionfind.svg){width=96%}

**Union-find** (also called disjoint-set union) is the classic data structure for finding connected components
quickly. It keeps one list, `parent`, where every node points to another node in its group; the node that points to
itself is the group's **root** (its representative).

* `find(i)`: follow the parent pointers from `i` until you reach a root. While walking, our code makes each node
  point to its grandparent (`p[i] = p[p[i]]`). This "path halving" keeps the chains short, so later finds are fast.
* `union(a, b)`: find the roots of `a` and `b`; if they differ, point the larger root at the smaller one. Now the two
  groups are one.

How `detect()` uses it: it walks through every (application, key) pair, where a key is something like "device
`d_78953f`" or "person 17". The first time a key is seen, it remembers that application. Every later application
with the same key is `union`ed with the remembered one. At the end, all applications with the same root form one
group. This takes roughly one pass over the data, which is why the detector handles 5,000 rows in 0.2 seconds.

::: {.box .why}
[Why union-find and not something fancier?]{.boxtitle}

It is simple, very fast, needs no libraries, and gives exactly the "linked through any chain" behaviour we want for
rings like `daisy_chain`, where each identifier is shared by only two neighbours in a chain. Its weakness is the same
property: **one shared value glues everything it touches**. That is why Task 13 had to stop hub values from linking,
and why Tasks 6 and 8 had to *re-join* rings that union-find split.
:::

The same union-find idea appears three more times in the code: inside `resolve_people()` (joining matching names),
in `merge_flagged_fragments()` (Task 6) and in `link_household_cells()` (Task 8).

## 4.3 Features, weights, logit and sigmoid: turning evidence into a score

### Features

A **feature** is a measurable fact about a group. Almost all of ours are yes/no flags stored as 1 or 0: "several
different people are paid into the same account" is 1 or 0. One (`acct_extra_people`) is a count from 0 to 4, and
`person_many_accts` is a count from 0 to 3.

### Weights and the logit

Each feature has a **weight**: how much evidence it gives. Positive weights push towards "ring", negative weights
push towards "honest". We add them up, starting from a **base** of −4.0:

`logit = −4.0 + (sum of weight × feature value)`

A logit is also called the **log-odds**. You do not need the formula, only the intuition: every +1 multiplies the
odds of "ring" by about 2.7, and every −1 divides them by about 2.7.

### The sigmoid

The logit can be any number. To turn it into a score between 0 and 1 we use the **sigmoid** function,
`sigmoid(x) = 1 / (1 + e^(−x))`. It has a smooth S shape:

![The sigmoid squashes any logit into a score between 0 and 1. A logit of 0 is exactly 0.5, our ring-id cut-off. The numbered dots are real groups from our test set; dot 4 is the cut-off itself.](figures/fig_sigmoid.svg){width=100%}

| Logit | Score | Example from our test set |
| --- | --- | --- |
| −4.8 | 0.008 | An honest family of three sharing one phone, days apart |
| −4.0 | 0.018 | The base value: a group with no evidence either way |
| −3.2 | 0.039 | A group whose only feature is high amounts |
| 0.0 | 0.500 | The cut-off: a ring id is given from here up |
| 5.9 | 0.997 | A device farm ring (R2) |
| 7.7 | 1.000 (0.99955) | A payout-mule ring (R17) |

This combination (weighted sum, then sigmoid) is exactly the shape of **logistic regression**, a standard
statistical model. The difference is that our weights were set by hand, with reasoning and experiments, not fitted
by a computer. Section 4.8 explains the fitted version we used for the held-out test.

::: {.box .key}
[Key idea]{.boxtitle}

Because the score is a sum, every flagged ring can be explained: you can list which features fired and how much each
one added. That is where the plain-language reasons in the ring view come from.
:::

## 4.4 Time windows: "how close together in time?"

Timing is one of the strongest signals: rings act in bursts, honest people do not coordinate. The code uses several
**time windows**:

| Where | Window | Meaning |
| --- | --- | --- |
| `burst_people` | the group's whole span ≤ 72 hours | 3+ different people within 3 days |
| `rapid_fire` | any 3 consecutive applications within 2 hours | different people minutes apart |
| `person_burst` | any 3 applications of one person within 24 hours | one person applying again and again |
| `strangers_on_phone` | a sliding 3-day window on each phone | 2+ people with 2+ surnames on one phone |
| `family_device`, `family_sim` | span > 72 hours | a family sharing a phone, spread out in time |
| `csc_terminal` | span > 14 days, ≥ 70% web | a public terminal used over weeks |
| Fuzzy person match | ≤ 7 days | loose name matches must be close in time |
| Hub check | busiest 7 days | is a value used in a burst or steadily? |
| Link gap | > 21 days silent | a value silent this long starts a fresh link |
| Fragment merge | both fragments ≤ 7 days long, overlapping ≥ 60% | Task 6 |
| Household-cell link | first applications ≤ 24 hours apart | Task 8 |

A **sliding window** checks every stretch of the given length, not just fixed calendar days. For example, "any 3
applications within 2 hours" looks at applications 1–3, then 2–4, then 3–5, and so on, after sorting them by time.

## 4.5 Percentiles: thresholds that adapt to the file

A **percentile** says where a value sits in a sorted list. The 90th percentile of loan amounts is the amount that
90% of applications are below. The rule `high_amount` fires when the median amount of a group is at or above the
90th percentile **of this file** (`amt_q90`). In our test set that is ₹25,000 [NEW IN THIS GUIDE]{.tag .new}.

Why relative and not a fixed ₹25,000? Because another team's data might use a different amount scale. "High for this
file" travels better than "high in rupees" (this is design idea 1, structure over surface).

The **median** is the middle value of a sorted list (the 50th percentile). It ignores a few extreme values, which
makes it more robust than the average.

## 4.6 Jaccard similarity: "how well do two groups overlap?"

The **Jaccard similarity** of two sets is the size of their overlap divided by the size of their union:

`Jaccard(A, B) = |A ∩ B| / |A ∪ B|`

It is 1 when the sets are identical and 0 when they share nothing. The official metric says a predicted ring
**matches** a true ring when their Jaccard similarity is **at least 0.5**.

![Three different predictions for the same true ring of 6 members, and whether each one counts as a match.](figures/fig_jaccard.svg){width=96%}

This rule explains several of our results: a ring split into three equal pieces gives three predicted rings with
Jaccard about 0.33 each, so **none** of them counts, even though every member was caught. Our Task 6 fragment merge
exists because of this.

## 4.7 Precision, recall and false positive rate

These three words appear everywhere in fraud detection:

* **Recall** (also called sensitivity): of all the real frauds, what share did we catch? Missing frauds lowers recall.
* **Precision**: of everything we flagged, what share was really fraud? Flagging honest people lowers precision.
* **False positive rate (FPR)**: of all the honest cases, what share did we wrongly flag?

There is always a trade-off: flag more and recall goes up but precision goes down. Section 8 shows exactly how the
official metric combines them.

## 4.8 Logistic regression and the L2 prior (used only in the held-out test)

**Logistic regression** is the machine-learning version of our scoring: the computer chooses the weights that make
the sigmoid scores match the known labels as well as possible (it minimises the **log-loss**, a measure of how wrong
the predicted probabilities are).

**An L2 prior** (or L2 penalty, or "ridge") gently pulls every weight towards zero unless the data really supports
it. In `eval/lofo.py` each rule weight has a Gaussian prior with standard deviation 2. Without it, a weight could grow
huge just to fit a few training rows perfectly. This is a standard defence against **overfitting** (learning
accidents of the training data instead of the real pattern).

We used logistic regression only to answer one question honestly: "if we had not known about family X when setting
the weights, what would the weights have been, and what would we miss?" (section 8.6).

## 4.9 Counting statistics to orient names (Task 10)

To decide whether "Reddy" is a surname, `orient_names()` counts, over the whole file, how often each word's skeleton
is written first and how often last (counting only names whose first and last words are both full words, not initials). Then:

`surname-likeness(word) = (times last + 1) / (times first + times last + 2)`

The "+1" and "+2" are **Laplace smoothing**: they stop a word seen only once from getting an extreme value of 0 or
1, and give a word never seen a neutral 0.5. An initial is also given 0.5. A name is turned round when its first word
is more surname-like than its last word. Real results:

| Written | Read as (first, last) |
| --- | --- |
| Reddy Deepa | (deepa, reddy) |
| C. Ajay | (ajay, c) |
| R. Kumar | (r, kumar), unchanged |
| Ramesh Kumar | (ramesh, kumar), unchanged |

## 4.10 Determinism and tie-breaking

**Deterministic** means "same input, same output, every time". The organisers run our entry twice and require
identical files. Our code has no randomness, and wherever order could matter it sorts first (`sorted(...)`). The
generator is random, but uses a fixed **seed**: the same `--seed` always makes the same file.

The **tie-breaker** in step 9 of the pipeline (section 3.2) gives slightly different scores to otherwise equal
applications, using the amount, so the 2%-FPR threshold is not decided by a big block of exactly equal scores.

## 4.11 Data structures used

| Structure | Where | Why |
| --- | --- | --- |
| List of dictionaries | the rows | simple and readable: `row['device_id']` |
| `dict` and `defaultdict(list/set)` | grouping by device, SIM, account, person, district | fast lookup by key |
| `set` | counting *distinct* people, surnames, pins | duplicates removed automatically |
| Union-find (`UF` class, a `parent` list) | groups, people, fragments, cells | near-constant-time joining |
| Sorted lists + `bisect` (binary search) | the share of all amounts inside a band (Task 8) | answers "how many amounts between ₹x and ₹y?" in a few steps instead of scanning 5,000 rows |

## 4.12 How we ran experiments

The same experimental vocabulary is used in every task write-up:

| Term | Meaning |
| --- | --- |
| **Baseline** | The detector before the change (a named commit), so every result is "before → after" |
| **Dataset / seed** | A generated file; `d7` is the default population with seed 7, `f101` the foreign population with seed 101, `hd7` adds household cells |
| **Suite** | The 14 standard datasets: d7, d11, d23, d42, f101, f202, f303 and their household versions |
| **Probe** | A small hand-made scenario injected into a dataset, e.g. "add 40 honest families of 3 applying together" |
| **Stress test** | A probe meant to break the detector, e.g. "every web application gets the same placeholder SIM" |
| **Hard honest rows** | 420 honest rows injected to look suspicious (stranger pairs, second-hand phones, families) |
| **otherfam** | Honest families that were *not* used to design a rule, to test it fairly |
| **Weight sweep** | Trying several weights (e.g. 1.5, 2.0, 2.5, 3.0) and comparing |
| **Ablation** | Switching off one part of a change to see what that part alone contributes |
| **Held-out** | Data or families kept away while designing, then used once to test |

::: {.box .learn}
[What we learned about experiments]{.boxtitle}

A change can look perfect on the data it was designed on and fail elsewhere. Task 2's merge rule raised d7 from 97.6
to 99.4, but dropped it to 78.4 as soon as bank branches were concentrated. From then on, every change was tested on
the foreign population, on honest probes, and against rejected alternatives before it was accepted.
:::
