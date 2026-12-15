# 6. Fraud Detection Logic

This section is the reference for **how a score is computed**: every rule, its weight, exactly when it fires, and the
thresholds around it. Section 4.3 explained the maths (weighted sum, then sigmoid); here we fill in the numbers.

## 6.1 The scoring formula

For every hard group of 2 or more applications:

```
logit = −4.0  +  Σ (weight of rule × value of rule)
score = sigmoid(logit) = 1 / (1 + e^(−logit))
ring id given  ⇔  score ≥ 0.5  ⇔  logit ≥ 0
```

So a group needs **at least +4.0 of net evidence** to become a ring. Every application in the group gets the same
score.

::: {.box .key}
[Key idea]{.boxtitle}

The base of −4.0 means "assume honest until shown otherwise". One piece of evidence is never enough: a shared bank
account (+2.6) alone gives a logit of −1.4 and a score of 0.198, well below 0.5. A ring needs several kinds of evidence
together, for example a shared account **and** a burst **and** strangers from scattered pin codes.
:::

## 6.2 All hard-group rules

The table lists every rule in `SCORE_RULES`, in the order of the code. "People" always means *different persons
after entity resolution*, not applications. "Fired in test set" counts how many of the 488 groups (of 2+
applications) in our submitted test set trigger the rule, split as honest groups / ring groups / mixed groups
[NEW IN THIS GUIDE]{.tag .new}. Mixed groups are the 5 SIM-swap rings that include their victims' own earlier honest
application (section 8.2).

| Rule | Weight | Fires when... | Added in | Fired in test set (honest / ring / mixed) |
| --- | --- | --- | --- | --- |
| `base` | −4.0 | always | v0 | all |
| **Bank account rules** | | | | |
| `acct_multi_people` | +2.6 | one payout account is used by 2 or more people | v0 | 3 / 28 / 5 |
| `acct_extra_people` | +0.8 each | counts people beyond 2 on the busiest account, up to 4 (so up to +3.2) | v0 | 0 / 14 / 5 |
| `acct_multi_ifsc` | +3.0 | one account number appears with 2 or more different branch codes | v0 | 0 / 5 / 0 |
| `joint_account` | −2.4 | the busiest account has exactly 2 people, and the group has one surname and one pin | v0 | 3 / 0 / 0 |
| **Timing rules** | | | | |
| `burst_people` | +3.0 | 3 or more people, and the whole group spans 72 hours or less | v0 | 0 / 10 / 0 |
| `rapid_fire` | +1.5 | 2+ people, 3+ applications, and some 3 consecutive applications within 2 hours | v0 | 0 / 10 / 0 |
| **Phone rules** | | | | |
| `device_multi_people` | +1.0 | one device is used by 2 or more people | v0 | 79 / 17 / 5 |
| `family_device` | −1.8 | a shared device, one surname, one pin, and the group spans more than 72 hours | v0 | 65 / 0 / 0 |
| `csc_terminal` | −3.0 | a shared device, 70%+ web applications, spanning more than 14 days | v0 | 0 / 0 / 0 |
| `family_burst` | −1.8 | a burst (`burst_people`) on a shared phone, at most 4 people, one surname, one pin, no shared SIM, no shared account, each person once | Task 7 | 0 / 0 / 0 |
| `strangers_on_phone` | +1.5 | on one phone (less than 70% web), 2+ people with 2+ surnames within any 3 days | Task 5 | 0 / 17 / 5 |
| `local_shared_phone` | −2.5 | `strangers_on_phone`, 3+ people, all pins in one 3-digit district, each person once, no shared account, no shared SIM, and the district is not "busy" | Task 11 (guard: Task 12) | 0 / **7** / 0 |
| **SIM rules** | | | | |
| `sim_multi_people` | +1.0 | one SIM is used by 2 or more people | Task 4 | 0 / 5 / 0 |
| `family_sim` | −1.8 | a shared SIM, one surname, one pin, spanning more than 72 hours | Task 4 | 0 / 0 / 0 |
| **Person rules** | | | | |
| `person_multi_kit` | +2.6 | one person used 3+ bank accounts, or 2+ accounts and 2+ devices | v0 | 3 / 8 / 5 |
| `person_many_accts` | +1.0 each | accounts beyond 2 for the busiest person, up to 3 | v0 | 0 / 8 / 0 |
| `person_burst` | +1.5 | one person applied 3 times within 24 hours | v0 | 0 / 6 / 0 |
| `name_variants` | +1.2 | the group is one person, written in 3+ different spellings | v0 | 0 / 3 / 0 |
| **Shape rules** | | | | |
| `chain` | +2.0 | 4+ applications and 4+ people, every shared value used exactly twice, and at least (applications − 1) shared values | v0 | 0 / 5 / 0 |
| `high_amount` | +0.8 | the group's median amount is at or above this file's 90th percentile of amounts | v0 | 49 / 20 / 3 |
| `scattered_pins` | +0.6 | 3+ people living in at least max(3, 0.6 × people) different 3-digit districts | v0 | 0 / 23 / 5 |

A few things this table shows:

* Several honest rules fire 0 times in our test set. That is expected: `family_burst` needs honest households applying
  together, which only appear when the `household_cells` family is requested (section 7); `csc_terminal` no longer
  fires because, since Task 13, real public terminals are recognised as **hubs** and never form a group in the first
  place [INFERRED]{.tag .inferred} (in our test set all 17 hubs are web terminals; see section 11.4).
* `local_shared_phone` fired on **7 ring groups** and no honest group in this test set. Those are the
  `kyc_rental_agent` rings, which our detector misses because of a deliberate trade-off (section 9).
* `family_device` (65 honest groups) and `high_amount` (49 honest groups) are the rules honest people trigger most.

## 6.3 Soft-group rules (rings that share nothing)

Soft groups are formed from applications **without a ring id** after step 5, grouped by (branch code, pin code), and
scored only if they contain **4 or more different people**.

| Rule | Weight | Fires when... |
| --- | --- | --- |
| `soft_base` | −5.5 | always |
| `soft_people` | +0.55 each | per different person, counted up to 10 (so up to +5.5) |
| `soft_high_amount` | +2.0 | median amount at or above the file's 90th percentile |
| `soft_same_channel` | +0.5 | every application used the same channel |
| `soft_dob_year` | +1.2 | 60% or more of them were born in the same year |
| `soft_regular` | +1.0 | at least 3 gaps between applications, and the gaps are regular (standard deviation / mean < 0.6) |

The soft base (−5.5) is stricter than the hard base (−4.0), because sharing a branch and a pin is weak evidence on its
own: a whole village banks at one branch. A soft group becomes a ring only when it is large **and** looks
coordinated. For example, 4 people with every soft flag: −5.5 + 2.2 + 2.0 + 0.5 + 1.2 + 1.0 = **+1.4** → 0.80. Without
high amounts, it takes 6 or more people.

::: {.box .warn}
[Be careful]{.boxtitle}

The soft rules were written because **we** designed the `sleeper_branch` family. The held-out test (section 8.6)
shows that without this foresight such rings are missed completely. Be ready to say this to judges.
:::

## 6.4 Every threshold and constant in one table

| Constant | Value | Used for | Added in |
| --- | --- | --- | --- |
| Ring-id cut-off | score ≥ 0.5 (logit ≥ 0) | hard groups, soft groups, merged cells | v0 |
| `FUZZY_WINDOW_DAYS` | 7 days | fuzzy person matches must be this close in time | Task 2 |
| `STRANGER_WINDOW_DAYS` | 3 days | window for `strangers_on_phone` | Task 5 |
| Burst / family span | 72 hours | `burst_people`; family rules need more than this | v0 |
| Rapid fire | 3 applications in 2 hours | `rapid_fire` | v0 |
| Web share for terminals | 70% | `csc_terminal`, and phones excluded from `strangers_on_phone` | v0 / Task 5 |
| `FAMILY_MAX_PEOPLE` | 4 | largest household for `family_burst` | Task 7 |
| `BUSY_DISTRICT_PHONES` | 2 | other local stranger phones active at once that cancel the Task 11 discount | Task 12 |
| District | first 3 digits of the pin code | `local_shared_phone`, `scattered_pins`, busy districts | v0 / Task 11 |
| `amt_q90` | 90th percentile of amounts in the file (₹25,000 in our test set) | `high_amount`, `soft_high_amount` | v0 |
| Soft group size | 4 different people | minimum for scoring a soft group | v0 |
| `MERGE_MAX_SPAN_H` | 168 h (7 days) | fragment merge: each fragment at most this long | Task 6 |
| `MERGE_MIN_OVERLAP` | 0.6 | fragment merge: overlap of activity windows | Task 6 |
| `MERGE_RATIOS` | size 0.5–2, span 0.5–2, gap 0.4–2.5, amount 0.33–3 | fragment merge: "same shape" | Task 6 |
| `MERGE_MAX_WEB_DIFF` | 0.5 | fragment merge: channel mix | Task 6 |
| `HOUSEHOLD_LINK_START_H` | 24 h | household cells must start this close | Task 8 |
| `HOUSEHOLD_LINK_AMOUNT_BAND` | ×1.35 | largest / smallest amount over both cells | Task 8 |
| `HOUSEHOLD_LINK_RARITY` | 0.001 | the amount band must be this rare | Task 8 |
| `HUB_MIN_PEOPLE` | 5 | a value used by this many people may be a hub | Task 13 |
| `HUB_WINDOW_DAYS` / `HUB_MAX_SHARE` | 7 days / 0.5 | ...if fewer than half of them appear in its busiest week | Task 13 |
| `LINK_GAP_DAYS` | 21 days | a value silent this long starts a new link | Task 13 |
| Final scaling | score × 0.99 + up to 0.001 | tie-breaker by amount | v0 |

## 6.5 Worked score calculations

These use real groups from our submitted test set. You can check each one yourself with the commands in section 11.

| Group | Rules that fire | Logit | Score | Ring id? |
| --- | --- | --- | --- | --- |
| Payout-mule ring R17 (11 people, 1 account, 5 hours) | base −4.0, account shared +2.6, extra people +3.2 (9, capped at 4), burst +3.0, rapid fire +1.5, high amount +0.8, scattered pins +0.6 | **+7.7** | 0.99955 | yes |
| Device-farm ring R2 (2 people, 1 phone, one of them 3 times) | −4.0, rapid fire +1.5, phone shared +1.0, strangers +1.5, person multi-kit +2.6, 1 extra account +1.0, person burst +1.5, high amount +0.8 | **+5.9** | 0.997 | yes |
| Honest family on one phone (3 Nayaks, 10 days) | −4.0, phone shared +1.0, family device −1.8 | **−4.8** | 0.008 | no |
| Honest joint account (2 Ansaris, one pin) | −4.0, account shared +2.6, joint account −2.4 | **−3.8** | 0.022 | no |
| One honest person, 2 accounts and 2 phones | −4.0, person multi-kit +2.6 | **−1.4** | 0.198 | no |
| Missed local-recruiter ring R7 (8 people, 1 phone, 1 district) | −4.0, phone shared +1.0, strangers +1.5, local shared phone −2.5 | **−4.0** | 0.018 | no (a miss) |
| Mule-account fragment of ring R14 (3 people, 1 account, weeks) | −4.0, account shared +2.6, 1 extra person +0.8, scattered pins +0.6 | **0.0** | 0.500 (shown as 0.495) | yes, but only a fragment |

## 6.6 How the reasons are written

Each rule has one plain-English sentence in `SCORE_RULES` (for example `strangers_on_phone` → "unrelated people used
the same phone within a few days"). For a flagged group, the reasons are the sentences of the rules that fired with a
**positive** weight, sorted by how much they added (weight × value), largest first. Rules with an empty sentence
(`base`, `acct_extra_people`, `person_many_accts`) are counted in the score but not shown. Honest discounts are not
shown as reasons, because the reasons explain why something *is* suspicious.

Household-cell rings (Task 8) get an extra first reason: "several household-like groups applied within a day asking
for the same uncommon amount".

## 6.7 Why the weights are what they are

The weights were **set by hand**. The v0 weights (17 rules) were never changed; each later rule's weight was chosen
by an experiment, usually a sweep:

| Rule | Weights tried | Chosen | Why |
| --- | --- | --- | --- |
| `strangers_on_phone` | 1.5, 2.5, 3.5 | 1.5 | higher weights created honest false positives (Task 5) |
| `family_burst` | 1.0, 1.5, 1.8, 3.0 | 1.8 | 1.0 and 1.5 left families above the threshold; 1.8 as good as 3.0 and better under mimicry (Task 7) |
| `local_shared_phone` | 1.5, 2.0, 2.5, 3.0 | 2.5 | 2.5 and 3.0 equal; smaller kept (Task 11) |
| `sim_multi_people`, `family_sim` | copied from the phone rules | 1.0, −1.8 | the SIM counterpart of an existing, tested rule (Task 4) |

::: {.box .infer}
[Inferred]{.boxtitle}

The repository does not record how the original v0 weights were chosen; they appear in the first commit. What we can
say from the history is that they were kept unchanged through all 14 tasks, and that the leave-one-family-out test
refitted them by logistic regression only as a held-out check, not for the submission.
:::

The fitted weights from that test (section 8.6) are interesting to compare: for example, with all five families
in training, logistic regression puts more weight on "unrelated people on one phone" (+4.48 vs our 1.5) and on
`high_amount` (+3.96 vs 0.8), and gives the public-terminal and local-phone discounts a weight of 0, most likely
because they never fire in that training data [INFERRED]{.tag .inferred}. The weights differ a lot, yet the fitted
all-family weights and our hand-set weights catch almost the same rings (section 8.6: for example 63 vs 60 of 64
device-farm rings, 64 of 64 payout-mule rings for both).
