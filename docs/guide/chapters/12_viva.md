# 12. Presentation and Viva Preparation

::: {.box .infer}
[About this section]{.boxtitle}

The pitch wording, the demo plan, the role split and every question below are **our suggestions and predictions**,
not real judge questions. The answers are built only from facts in this guide, with the section to read for more.
:::

## 12.1 The 30-second pitch

> Instant-loan apps in small-town India face fraud rings: one person applying from many phones, or many people paid
> into one mule account. The hard part is that honest families, village service centres and couples share phones and
> accounts too. We built a detector that works out who is the same person, links applications that share a phone, SIM
> or account, and scores each group with about 20 written rules, half of which protect honest sharing. It runs in 0.3
> seconds per 5,000 applications with no libraries, explains every ring on one screen, and we tested it on 14 attack
> families, including three designed after we froze it, with an honest list of what it misses.

## 12.2 The 2-minute version (follows the deck)

| Slide | Say this | Back-up section |
| --- | --- | --- |
| 1. Title | team, problem, three numbers: 0.3 s per 5,000; 14 attack families; 2 held-out tests | 2.3 |
| 2. The problem | rings leave shared identifiers and tight timing; honest look-alikes share too (GSMA phone ownership, 5.67 lakh CSCs, joint accounts); only 11 fields allowed by RBI and Google Play rules | 1 |
| 3. How it works | four steps: same person? → link → score → explain. Rules that raise and rules that lower the score. Three real groups: a mule ring 99%, a family <1%, a CSC terminal 0.1% | 3, 6, 11 |
| 4. Ring view | one sentence, reasons, who shares what, next step; readable in 30 seconds | 11.1 |
| 5. Results | 98.1–99.7 on our population, 90.6–94.2 on a deliberately different one, 81.7 vs baseline 17.9 on our test set; LOFO and post-freeze results with misses | 8 |
| 6. What we miss | local recruiters, slow account-only rings, rings nobody imagined, rings at public terminals; and what is next | 9 |

## 12.3 A live demo plan (about 3 minutes)

The rules ask for a 3–5 minute demo video that shows the prototype working end to end on our own data, with
evaluation numbers (submission audit). A plan:

1. **Show the input** (20 s): open `testcases/applications.csv`; point at the 11 columns.
2. **Run the detector** (20 s): `python run.py --input testcases/applications.csv --output scores.csv --explain reasons.csv`.
   Point out that it finishes in well under a second.
3. **Run the official checker** (40 s): `python tools/bfb_checker.py --problem PS-02 --repo . --run`. Point at
   "deterministic", the 81.7, and say the organisers' baseline gets 17.9 on the same data.
4. **Open the ring view** (60 s): build it with the labels, open `ring_view.html`, show ring `G00850` (Example A) and
   read the sentence and the reasons aloud. Then show one honest case from `reasons.csv` (Example C, the Nayak family,
   0.008).
5. **Show the per-family table** (40 s): `python eval/evaluate.py --data <folder made by the testcases command>` and
   explain the two misses in one sentence each.

::: {.box .warn}
[Be careful]{.boxtitle}

Practise the demo on a clean machine first: run the checker in a fresh Python 3.11 virtual environment. Never run
anything that writes into `testcases/`, `report/` or `detector/` during a demo.
:::

## 12.4 One way to split the explanation among three people

A suggestion only; any split works as long as everyone can answer the basic questions in 12.5.

| Person | Owns | Must master sections |
| --- | --- | --- |
| Speaker 1 | the problem, data and generator, assumptions and sources | 1, 7 |
| Speaker 2 | the detector: entity resolution, union-find, rules, scoring, the task history | 3, 4, 5, 6 |
| Speaker 3 | results, held-out tests, limitations, ring view and demo | 8, 9, 11 |

## 12.5 Likely questions and model answers

### About the problem and approach

::: {.qa}
**Q1. What exactly does your system output?**

For each application, a fraud score from 0 to 1 and a ring id (empty if we do not think it is in a ring). All members
of one predicted ring share the same ring id. (1.5)
:::

::: {.qa}
**Q2. Why not just flag every phone or account shared by several people?**

Because honest people share constantly: families on one phone, village service centres, joint accounts. The
organisers' baseline does exactly that and scores 17.9 on our test set, with recall zero, because 299 honest
service-centre users get the maximum score. (8.1)
:::

::: {.qa}
**Q3. Why rules instead of a machine-learning model?**

We had no real labelled data, only our own synthetic data, so a model would learn our generator's habits. Rules with
readable weights generalise in ways we can reason about, are explainable to analysts and judges, and can each be
tested alone. We used logistic regression only in the held-out test, to refit the weights without one family.
(2.4, 6.7)
:::

::: {.qa}
**Q4. Where did the weights come from?**

The 17 original weights were set by hand in the first version and never changed. Each later rule's weight was chosen
by an experiment, usually a sweep of 3–4 values, measured on fraud and honest data. (6.7)
:::

### About entity resolution

::: {.qa}
**Q5. What is your entity-resolution rule?**

Two applications are the same person when the dates of birth match (or are one day apart, or have day and month
swapped) and the names match in either order, allowing phonetic spelling variants, one-letter differences and
initials. An exact match always links; a fuzzy match only within 7 days. Devices, SIMs and accounts must be identical
after trimming and lower-casing. (4.1)
:::

::: {.qa}
**Q6. Why the 7-day window?**

Bug B3: "Shabana Nayak" and "Sabina Nayak", born a day apart, 27 days apart, were merged. Two loose resemblances weeks
apart are more often two people. The cost: DOB typos spread over 3 weeks are only partly reunited. (5, Task 2)
:::

::: {.qa}
**Q7. How do you handle "Yadav Ramesh" versus "Ramesh Yadav"?**

Since Task 14, names match in either order, still requiring a date-of-birth key and the 7-day fuzzy window. On the
core attack probe, ring recall went from 0.20 to 1.00. (5, Task 14)
:::

::: {.qa}
**Q8. Isn't comparing every pair of applications slow?**

We use blocking: only applications whose dates of birth could match are compared (the DOB, ±1 day, day-month swap).
Union-find then groups in about one pass. 5,000 rows take 0.2–0.3 s. (4.1, 4.2)
:::

### About scoring

::: {.qa}
**Q9. Walk us through how one group gets its score.**

Start at −4.0, add the weight of every rule that fires, then apply the sigmoid. Example: the R17 mule ring gets
+2.6 (shared account) +3.2 (extra people) +3.0 (burst) +1.5 (rapid fire) +0.8 (high amount) +0.6 (scattered pins) =
+7.7, so 0.99955. A ring id is given at 0.5, which means a logit of 0. (6.1, 11.1)
:::

::: {.qa}
**Q10. Why is the base −4?**

So that no single piece of evidence makes a ring. A shared account alone gives 0.198. A group needs several kinds of
evidence together. (6.1)
:::

::: {.qa}
**Q11. How do you find rings that share no identifier at all?**

A second "soft" stage groups the remaining applications by bank branch and pin code and scores groups of 4+ people on
near-maximum amounts, birth years in one year, regular spacing and one channel. We are open that this exists because
we designed such a family; in the held-out test it would be missed. (6.3, 8.6)
:::

::: {.qa}
**Q12. What is a hub identifier?**

A device, SIM or account used by 5+ people, fewer than half of them in its busiest week: a public terminal or a
placeholder. It links nothing. Rings use identifiers in bursts (busiest-week share 0.57–1.00 in our data); honest hubs
steadily (0.15–0.43). Without this, one placeholder SIM cut our foreign score to 30. (5, Task 13)
:::

### About results and metrics

::: {.qa}
**Q13. Explain recall at 2% FPR in simple words.**

Sort honest applications by score; the score that only 2% of honest people beat is the threshold; recall is the share
of ring members above it. It measures how many frauds you catch if you can only bother 2% of honest customers. On our
test set the threshold is 0.039 and 251 of 287 ring members are above it. (8.1)
:::

::: {.qa}
**Q14. Your score on your own test set is only 81.7. Why so low, when you report 98–99 elsewhere?**

On purpose. We added three families designed after freezing the detector, from public Indian fraud reports, and two
of them beat us. Our old test set scored 98.1. A test set that only contains what we catch is not a useful test,
and test-case quality is judged. (7.6, 8.7)
:::

::: {.qa}
**Q15. Is 98–99 overfitted?**

On the default population, no: 17 fresh datasets gave a mean of 98.8. On the foreign population, mildly: fresh seeds
are about 1.5 points lower than the tuned ones. And those families are not held out, because we wrote rules for them;
that is why we also report LOFO and post-freeze results. (8.3, 8.4)
:::

::: {.qa}
**Q16. How did you do the leave-one-family-out test if your detector does not train?**

We kept everything except the weights, and refitted the weights by logistic regression on data where the held-out
family is completely absent; a strict variant also switched off that family's own rules. Training and test seeds are
different. We call the result an upper bound, because the rule definitions were still written with all families in
view. (8.6)
:::

::: {.qa}
**Q17. What did LOFO show?**

payout_mule and daisy_chain generalise (61 and 63 of 64 rings); device_farm loses small rings (49 of 64);
identity_reuse is ranked high but forms no ring, because one person with two accounts is normal for honest people;
sleeper_branch is missed completely. (8.6)
:::

::: {.qa}
**Q18. How fast is it?**

0.3 s for 5,000 applications, 23.4 s for 100,000, on one core. Our stated budget is 5 s per 5,000 and 60 s per
100,000; the limit is 20 minutes. (8.8)
:::

### About limitations and honesty

::: {.qa}
**Q19. What does your detector miss?**

Four things: local recruiters applying for villagers of one district (a trade-off we chose to protect local helpers),
slow rings rotating payouts over several mule accounts for weeks (ranked but not grouped), rings that share nothing
if nobody imagined them, and rings working from public terminals (the price of protecting service-centre users).
(9.1)
:::

::: {.qa}
**Q20. Why didn't you fix the local-recruiter miss?**

The detector was frozen first, so that the post-freeze test stays honest. Also, with our fields a recruiter's phone
looks exactly like an honest helper's phone; any fix risks flagging honest helpers again, which Task 11 removed (about
58 honest ring ids per dataset on our probes). A narrow fix is our first next step, tested against honest helpers.
(9.1, 9.4, 11.5)
:::

::: {.qa}
**Q21. Couldn't a fraudster simply learn your rules and avoid them?**

Partly, yes, and we measured it: copying household features (Task 7), splitting into household cells (Task 8), giving
all members one-district addresses (Tasks 11–12). Each evasion has a cost for the ring (fewer loans per phone, a
consistent address story, coordinated amounts), and for the cells and busy-district cases we added counter-measures.
We list the evasions that still work. (5, 9.2)
:::

::: {.qa}
**Q22. How do you know your generator is realistic?**

We do not claim it is. Every assumption is labelled Sourced, Informed or Ours in `report/assumptions.md`, with public
sources (RBI, GSMA, PIB, news reports). Because honest-behaviour rates have no public source, we test on two honest
populations with different assumptions and report both. (7.7)
:::

::: {.qa}
**Q23. The same team wrote the generator and the detector. Isn't that circular?**

Yes, that is a real risk, and we disclose it. We reduced it three ways: a foreign profile built on different
assumptions, families designed after the freeze from public reports with no detector changes afterwards, and a LOFO
test with refitted weights. (8, 9.1)
:::

### About the ring view and practical use

::: {.qa}
**Q24. What does the analyst see?**

One offline page with one screen per flagged ring: a sentence (how many people, how fast, what they share), the risk
score, the reasons in plain language, a picture of who shares which phone, SIM or account, and a suggested next step
such as "hold the payouts to this account". (11.1)
:::

::: {.qa}
**Q25. How would a lender use this in production?**

Today it scores a whole file in batch. In production it would score each application as it arrives and rescore only
its group; that incremental mode is not built. Flagged rings would go to an analyst through the ring view; low scores
pass through. (9.1, 9.4)
:::

::: {.qa}
**Q26. What about privacy and regulation?**

We use only fields a compliant lending app may collect; SIMs and accounts arrive hashed; no contacts, location or
photos (RBI Digital Lending Directions 2025, Google Play policy). All our data is synthetic; no real person's data is
used. (1.4, 7.1)
:::

::: {.qa}
**Q27. How did you use AI?**

Claude Code (Anthropic, Claude Opus 5.5) wrote the code, tests, experiments and documents under our direction. We set a
propose–implement–test–explain–report process, approved or changed every proposal, made the key design decisions
(listed in the README), and re-ran the tests ourselves. (2.5, 5.1)
:::

## 12.6 Harder follow-ups

| Question | Short honest answer |
| --- | --- |
| "Show me a case where you flag an honest person." | In our test set, 28 honest applications have a ring id: all are SIM-swap victims' own earlier applications, joined to the ring because they are the same person with the same SIM (8.2). In stress probes, densely packed honest helper phones can bring back 17 honest ring ids (Task 12). |
| "Why does `csc_terminal` exist if it never fires?" | It was the v0 way to protect public terminals. Since Task 13, steady public terminals are hubs and never form a group, so it rarely gets the chance [INFERRED]{.tag .inferred}. It still protects a terminal with fewer than 5 users or one used in a burst. |
| "Why 2.5 for `local_shared_phone`?" | Sweep of 1.5/2.0/2.5/3.0: 1.5 too weak, 2.0 left a few honest groups, 2.5 and 3.0 equal, smaller kept (6.7). |
| "What would you change with one more week?" | The three next steps in 9.4, each tested first on honest probes. |
| "Why did ring recall on d7 go *down* in Task 6?" | Two daisy-chain rings running in the same week were merged by mistake; the smaller one no longer reached Jaccard 0.5 (Task 6). |
| "Why is a score of 0.495 given a ring id?" | The ring decision uses the raw group score (≥ 0.5); the written score is × 0.99 plus a tie-breaker. A group exactly at 0.5 shows as 0.495 (3.2, step 9). |

## 12.7 Do's and don'ts

| Do | Don't |
| --- | --- |
| Lead with the honest look-alike problem; it is what makes our approach different | Claim the generator is realistic |
| Quote numbers with their dataset ("98.1 on d7", "81.7 on our test set") | Quote 98–99 as if it were held out |
| Say "we chose this trade-off" and give the numbers | Hide a miss or call it a bug if it was a choice |
| Point to the file or section where the evidence is | Guess a number; say "it is in results.md, let me show you" |
| Explain one rule fully with real numbers (Example A) | List all 21 rules |
