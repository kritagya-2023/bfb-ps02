# 9. Limitations and Challenges

Every detector misses something. What matters is knowing **what** it misses, **why**, and whether that was a choice.
This section collects every known limit from the task write-ups, the memo and the held-out tests.

## 9.1 What we miss, and why

### The four big misses (also in the memo and deck)

| Miss | Where it shows | Why it happens | Was it a choice? |
| --- | --- | --- | --- |
| **Local recruiters** applying for villagers of one district from their own phone | `kyc_rental_agent`: recall 0.10–0.17, ring recall 0 | Unrelated people of one district on one phone, each with their own SIM and account, is *exactly* what the Task 11 rule `local_shared_phone` treats as an honest local helper or a household with a married-in member | **Yes.** Task 11 traded this risk for ~58 fewer honest ring ids per dataset. The busy-district guard (Task 12) only helps when 3+ such phones are active in one district at once |
| **Slow, account-only rings** (payouts rotated over several mule accounts for weeks) | `id_pack_mules`: ranked (0.99) but ring recall 0; `device_rotation`: ring recall 0.13 | Union-find makes one group per account or phone. Task 6 only merges fragments active within 7 days of each other | **Partly.** Task 11 tried linking phones busy in the same week: it gained a little and flagged ~100 honest people on a stress test |
| **Rings that share nothing, if never imagined** | LOFO `sleeper_branch`: 0.00 | Only the soft branch-and-pin stage finds them, and we wrote it because we designed the family | No. It is a limit of what can be learned from the other families |
| **Rings working from public terminals** | Task 13 stress test: application recall 0.53 (default), 0.32 (foreign) for those rings | Hub identifiers (busy, steadily used values) link nothing, so a ring's link through a terminal is dropped too | **Yes.** It protects villagers at service centres from being glued to rings (stress totals 30–67 → 85–99) |

### Smaller limits

| Limit | Detail | Source |
| --- | --- | --- |
| A reused identity is only suspicious once seen being abused | LOFO `identity_reuse`: members ranked high, 0 of 64 rings formed, because honest people also have two accounts | LOFO write-up |
| Household cells with unrelated amounts | not recovered at all; ±25% amount spread or cells more than a day apart only partly (ring recall ~0.7) | Task 8 |
| Two rings of the same family in the same week | can be merged into one ring id (4 of 64 merges in Task 6's evaluation) | Task 6 |
| Date-of-birth typos spread over 3 weeks | only partly reunited (ring recall 0.50–0.55); widening the 7-day fuzzy window would bring back bug B3 | Task 14 |
| Name coincidences | an initial matches any surname with that letter ("P. Fatima" + "Ravi Patel" look like family); "R. Pankaj" and "Pankaj Rajbongshi" with the same DOB merged as one person | Tasks 10, 14 |
| Name orientation needs the file | in a small file, or one where most names are surname-first, names can be turned the wrong way | Task 10 |
| Rings copying a household | a ring whose members share one surname and pin and spread out over more than 3 days gets the family discount | consolidated check after Task 4 |
| A placeholder used only inside one week | still links its users (it is not spread out, so it does not look like a hub) | Task 13 |
| A ring that leaves an identifier silent 3+ weeks | is split at that gap; parts are still scored but may not reach Jaccard 0.5 | Task 13 |
| "District" = first 3 pin digits | an assumption: the postal sorting district, which varies in size; the generator has only 42 prefixes | Tasks 11–12 |
| Bug B1 | `skeleton()` turns `w→v` before `ow→au`, so "Chowdhury" becomes `cvdr` instead of `cdr`. Low impact: the one-edit fallback still matches it to Choudhury. Kept as an "expected failure" test | `tests/README.md` |

### Limits of the whole approach

* **Batch only.** The detector scores a whole file. A lender scoring applications one by one as they arrive would
  rescore only the affected group; that incremental mode is not built.
* **Time grows faster than linearly** with file size (23.4 s for 100,000 rows), mainly in person matching.
* **Hand-set weights.** Readable and testable, but not learned from real outcomes.
* **No real data.** All shares of honest behaviour are our estimates. A lender's own data would replace them first.
* **Limited fields by law.** No contacts, location, IP or device fingerprints beyond the given id (RBI Digital
  Lending Directions 2025, Google Play policy). Some patterns (rotation ring vs busy honest phones; local recruiter vs
  local helper) cannot be separated with these fields.
* **Same authors for generator and detector.** Our tests can share our blind spots. The foreign profile, the fresh
  seeds and the post-freeze families were our attempts to reduce this, and each one is disclosed.

## 9.2 The trade-offs we chose

Almost every task moved a dial between "catch more fraud" and "protect more honest people". This table shows the dial
for each decision.

| Decision | What we gained | What it cost |
| --- | --- | --- |
| Fuzzy person matches only within 7 days (Task 2) | different people with similar names and birthdays are not merged | identity reuse with DOB typos spread over weeks is partly missed |
| `strangers_on_phone` kept at weight 1.5 (Task 5) | no new honest false positives | rotation rings are ranked higher but still not grouped |
| Merge only flagged fragments within one week (Task 6) | no honest crowd glued to a ring; scores untouched | slow rings stay split |
| `family_burst` household discount (Task 7) | honest households applying together: 75 → 0 ring ids under stress | rings split into household cells hide (then partly recovered by Task 8) |
| Narrow amount band + rarity guard for cells (Task 8) | honest families are never linked | cells with spread or unrelated amounts escape |
| `local_shared_phone` (Task 11) | married-in households and local helpers no longer flagged (~58 → ~0 honest ring ids) | local recruiters and one-district rotation rings can hide |
| Busy-district guard at 2 (Task 12) | one-district rotation recall back from 0.33 to 0.74 | 17 honest ring ids return when honest helper phones are packed densely |
| Hubs link nothing; 21-day link gap (Task 13) | placeholder and terminal glue fixed (30–67 → 85–99) | rings working from public terminals partly lost |
| Names in either order (Task 14) | the core "one person, many phones" attack caught (ring recall 0.20 → 1.00) | rare honest name collisions |
| Freeze the detector after Task 14 | every later number is an honest held-out number | known misses stay unfixed in the submission |
| A harder submitted test set | a better, more honest test set that catches other detectors | our own visible score fell from 98.1 to 81.7 |

::: {.box .why}
[Why we usually chose to protect honest people]{.boxtitle}

1. **The metric punishes honest false positives twice**: a high-scoring honest family raises the 2%-FPR threshold
   (hurting recall for every ring), and a wrongly flagged group lowers ring precision.
2. **Real data will be full of honest sharing** (families, CSCs, second-hand phones), while any one fraud pattern is
   rarer. A rule that misfires on a common honest pattern costs more than missing one rare fraud pattern.
3. **A refused honest borrower is a real harm**, and the judges score whether a non-expert would trust the ring view.

[INFERRED]{.tag .inferred} This is our reading of why the task decisions consistently went this way; reasons 1 and 2
are stated in `PLAN.md` and the Task 11 write-up, reason 3 is ours.
:::

## 9.3 Challenges we faced while building

| Challenge | How it showed up | What we did |
| --- | --- | --- |
| Our own data flattered us | 98 on our generator, 63–68 on the foreign one (Task 3) | built a second honest population, tested every change on both |
| Running out of truly unseen data | after tuning on the foreign profile from Task 5, it was no longer held out (final review) | fresh seeds as a holdout; LOFO; families designed after the freeze |
| Metrics that improve for the wrong reason | Task 6's honest-only merges raised ring precision without being more right | inspected *what* changed, and published the corrected numbers |
| Discounts that open doors | each honest rule (Tasks 7, 11) created a new evasion | measured the evasion cost every time, then added a counter-measure where one existed (Tasks 8, 12) |
| Patterns the fields cannot separate | rotation rings vs busy honest phones; local recruiters vs helpers | chose a side on purpose and wrote it down |
| Probes written by the same people | probes test the cases we thought of | used "otherfam" families not used to design a rule; disclosed this in every write-up |
| Time | v0 and Tasks 1–2 on 13 Dec, Tasks 3–14 and submission work on 14 Dec | one task at a time with approval gates, so nothing unreviewed was merged |

## 9.4 What we would do next

From the deck's "what is next" slide and the memo's "what we left out":

1. **A narrow fix for local recruiters**, tested against honest local helpers first (the team decided any such
   change comes to the team before it is made).
2. **Merge slow fragments** that share a payout pattern over weeks (for `id_pack_mules` and `device_rotation`).
3. **Score each application as it arrives**, rescoring only its group (incremental mode).
4. Replace our estimated honest-behaviour shares with a lender's real base rates, and learn the weights from real
   outcomes if labelled data becomes available.
