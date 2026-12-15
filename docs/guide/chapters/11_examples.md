# 11. End-to-End Examples

Every example in this section is a **real group from our submitted test set** (`testcases/`), run through the frozen
detector. The scores, ring ids and reasons are exactly what `run.py --explain` writes. Identifiers are shortened to
their first characters to fit the page.

You can reproduce all of them:

```
python run.py --input testcases/applications.csv --output /tmp/scores.csv --explain /tmp/reasons.csv
grep -E "A00850|A00024|A02054" /tmp/reasons.csv
```

## 11.1 Example A, fraud: a payout-mule ring (true ring R17)

### The applications

Eleven applications on the evening of 16 Sep 2026, from 19:59 to 00:35 the next morning:

| Time | Name | DOB | Pin | Phone | SIM | Account | Branch | Amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 19:59 | Vikram Paswan | 1982-10-25 | 781051 | d_78953f | 512681 | **c14021** | SBIN0711580 | 45,000 |
| 20:26 | Bhupen Saikia | 1996-09-19 | 846013 | d_414e5e | 7ba84a | **c14021** | SBIN0711580 | 45,000 |
| 20:35 | Shabana Sharma | 1987-04-06 | 754006 | d_28b431 | bd063f | **c14021** | SBIN0711580 | 20,000 |
| 20:53 | Bhupen Gupta | 1981-01-16 | 752056 | d_84b959 | 8e6545 | **c14021** | SBIN0711580 | 50,000 |
| 20:59 | Rajesh Mandal | 1969-03-23 | 462036 | d_8aa37c | 7c8e65 | **c14021** | SBIN0711580 | 50,000 |
| 21:23 | Deepak Gupta | 1986-01-07 | 231038 | d_aeb1b0 | 77814f | **c14021** | SBIN0711580 | 40,000 |
| 21:38 | Bharti Singh | 1972-01-07 | 736032 | d_5a9332 | fc240e | **c14021** | SBIN0711580 | 30,000 |
| 21:47 | Usha Deka | 1974-08-04 | 754054 | d_bf72a7 | be54b2 | **c14021** | SBIN0711580 | 25,000 |
| 22:19 | Meena Devi | 1982-06-19 | 851042 | d_68c47c | c220c0 | **c14021** | SBIN0711580 | 49,000 |
| 22:31 | Sachin Verma | 1994-04-26 | 842059 | d_d68863 | 55b2c8 | **c14021** | SBIN0711580 | 50,000 |
| 00:35 | Manoj Mishra | 1968-05-12 | 784058 | d_94179d | 233ad3 | **c14021** | SBIN0711580 | 20,000 |

Every person has their own phone and SIM. The only thing they share is the payout account.

### Step by step

| Step | What happens to these rows |
| --- | --- |
| 0. Clean | ids lower-cased and trimmed (no visible change) |
| 1. Orient names | all are "First Last"; nothing turned |
| 2. Same person? | 11 different dates of birth, so no two rows are even compared: **11 different people** |
| 3. Links | Phones and SIMs are each used once, so they link nothing. The account `c14021…` is used by 11 people. Is it a hub? It has 5+ people, but all 11 are in its busiest week (share 1.0, far above 0.5), so it is a **burst, not a hub**: it links. |
| 4. Union-find | all 11 rows become **one group** (no other application touches this account) |
| 5. Score | the rules below fire; logit +7.7; score 0.99955; **ring id `G00850`** |
| 6. Soft groups | skipped: these rows already have a ring id |
| 7. Fragment merge | no other flagged fragment has the same shape in that week: id stays `G00850` |
| 8. Household cells | not a household: skipped |
| 9. Final score | 0.99955 × 0.99 + 0.001 × 45,000 / 50,000 = **0.990452** for Vikram Paswan's row |

### The arithmetic

| Rule | Why it fires here | Weight |
| --- | --- | --- |
| `base` | always | −4.0 |
| `acct_multi_people` | one account, 11 people | +2.6 |
| `acct_extra_people` | 11 − 2 = 9 extra people, capped at 4 | +3.2 |
| `burst_people` | 11 people within 4.6 hours (≤ 72 h) | +3.0 |
| `rapid_fire` | e.g. 20:53, 20:59, 21:23: three applications within 2 hours | +1.5 |
| `high_amount` | median amount ₹45,000 ≥ the file's 90th percentile (₹25,000) | +0.8 |
| `scattered_pins` | 10 different districts for 11 people (need ≥ max(3, 6.6)) | +0.6 |
| **Total logit** | | **+7.7** |

`sigmoid(7.7) = 0.99955`. Ring id given. All 11 true members are in this ring and nobody else is: Jaccard = 11/11 =
1.0, so this ring counts for ring precision **and** ring recall.

### What the analyst sees

`python tools/ring_view.py --input testcases/applications.csv --labels testcases/labels.csv --families eval/testcases_families.csv --out ring_view.html`
draws this exact ring:

![The ring view screen for this ring: one sentence, the risk, the reasons in plain language, who shares what, and a suggested next step. (From report/src/ring_view.png.)](../../report/src/ring_view.png){width=80% .shot}

The reasons on the screen are the sentences of the positive rules, largest contribution first. The suggested next
step is "hold the payouts to the bank account shown and review these 11 applications together".

## 11.2 Example B, fraud: one person, many phones (true ring R2)

Four applications on 28 Sep 2026, all from **one phone** `d_e9090e`, each with a different SIM and bank account:

| Time | Name | DOB | Pin | Account | Amount | Channel |
| --- | --- | --- | --- | --- | --- | --- |
| 07:40 | Arjun P | 1994-03-03 | 444017 | a2eed5 | 40,000 | android |
| 08:03 | A. Paswan | 1994-03-04 | 262048 | c6eb10 | 25,000 | web |
| 09:34 | Dhruba Ghosh | 1998-06-21 | 431052 | e9ac70 | 50,000 | android |
| 11:14 | Arju P | 1994-03-04 | 332020 | e746d8 | 25,000 | android |

**Step 2 is the key step.** Entity resolution (worked in detail in section 4.1) decides that "Arjun P", "A. Paswan"
and "Arju P" are **one person**: dates of birth one day apart, names matching by initials and by one edit, all within
a few hours. Dhruba Ghosh is a second person. So the group is **2 people, 4 applications, 1 phone**, and one person
used 3 different bank accounts.

| Rule | Why | Weight |
| --- | --- | --- |
| `base` | | −4.0 |
| `rapid_fire` | 07:40, 08:03, 09:34 within 2 hours | +1.5 |
| `device_multi_people` | 2 people on one phone | +1.0 |
| `strangers_on_phone` | 2 people with 2 surnames within 3 days | +1.5 |
| `person_multi_kit` | one person, 3 accounts | +2.6 |
| `person_many_accts` | 3 − 2 = 1 extra account | +1.0 |
| `person_burst` | that person applied 3 times within a day | +1.5 |
| `high_amount` | median amount ₹40,000 ≥ ₹25,000 (the code takes the upper of the two middle values) | +0.8 |
| **Total** | | **+5.9 → 0.997, ring `G01554`** |

Without entity resolution, these would look like 4 different people with nothing suspicious except a shared phone.
This is the problem statement's own attack.

## 11.3 Example C, honest: a family sharing one phone

Three applications, all from phone `d_6a3bae` and pin code 731033:

| Date | Name | DOB | SIM | Account | Branch | Amount |
| --- | --- | --- | --- | --- | --- | --- |
| 1 Sep 15:21 | Babita Nayak | 1984-04-10 | 0bece3 | e7fe17 | CBIN0635634 | 1,000 |
| 9 Sep 10:22 | Ramesh Nayak | 1972-05-22 | 741f7d | aa9d97 | PYTM0765341 | 10,000 |
| 11 Sep 19:07 | Mukesh Nayak | 1999-10-06 | fe0986 | d74ce8 | CNRB0772338 | 6,000 |

| Step | What happens |
| --- | --- |
| 2. Same person? | different dates of birth: 3 people |
| 3. Links | the phone is used by 3 people. A hub needs 5+ people, so it is not a hub: it links |
| 4. Union-find | one group of 3 |
| 5. Score | see below |

| Rule | Why | Weight |
| --- | --- | --- |
| `base` | | −4.0 |
| `device_multi_people` | 3 people on one phone | +1.0 |
| `family_device` | one surname (Nayak), one pin, spread over 10 days (> 72 h) | −1.8 |
| (not `strangers_on_phone`) | only one surname | 0 |
| (not `burst_people`) | 10 days, not ≤ 3 days | 0 |
| (not `high_amount`) | median ₹6,000 < ₹25,000 | 0 |
| **Total** | | **−4.8 → 0.008, no ring id** |

Final score 0.008101. The 2%-FPR threshold on this file is 0.0393, so this family is **below** it: it does not use
up any of the lender's review budget.

::: {.box .learn}
[What if this family had applied together?]{.boxtitle}

We moved the three applications to within 2 days and re-ran the frozen detector [NEW IN THIS GUIDE]{.tag .new}. Now
`burst_people` fires (+3.0) and `family_device` does not (the span is under 72 hours), but Task 7's `family_burst`
does (−1.8): −4.0 + 3.0 + 1.0 − 1.8 = **−1.8 → score 0.140, no ring id**. Before Task 7 the same family would have
scored −4.0 + 3.0 + 1.0 = 0 → exactly 0.5 → **a ring id**. This is precisely the bug Task 7 fixed.
:::

## 11.4 Example D, honest: a village service-centre terminal

Device `d_653afe8c` was used by **28 different villagers**, all web applications, all from pin codes starting 814
(one district), spread from 2 Sep to 23 Nov 2026.

| Step | What happens |
| --- | --- |
| 2. Same person? | 28 different people |
| 3. Links | 28 people ≥ 5, so it might be a hub. Its busiest 7 days contain only 6 of the 28 (share **0.21**, below 0.5): it is used steadily, so it is a **hub** and **links nothing** |
| 4. Union-find | each villager stays in their own group of 1 |
| 5. Score | groups of 1 are not scored: score 0 |
| 9. Final score | only the tie-breaker: 0.001 × 10,000 / 50,000 = **0.0002** |

For comparison, the organisers' baseline puts all 28 in one group and gives each of them the **maximum score of 1.0**
and a ring id. This one pattern is why the baseline's recall is zero (section 8.1). All 17 hubs in our test set are
web terminals of this kind, and their users score at most 0.196 [NEW IN THIS GUIDE]{.tag .new}.

## 11.5 Example E, a miss: a local recruiter ring (true ring R7, `kyc_rental_agent`)

Eight villagers, all with pin codes starting 226, applied from **one phone** `d_a5cfe7` between 6 and 12 Oct 2026.
Each has their own SIM and their own account; 4 of them bank at the same branch (FINO0410113); 5 of them ask for the
same ₹3,000 starter amount.

| Step | What happens |
| --- | --- |
| 2. Same person? | 8 people |
| 3. Links | the phone (8 people, but its busiest week holds all of them: a burst, not a hub) links them |
| 4. Union-find | one group of 8 |
| Pre-pass | is the 226 district "busy"? No other local stranger phone is active there at the same time, so **no** |
| 5. Score | see below |

| Rule | Why | Weight |
| --- | --- | --- |
| `base` | | −4.0 |
| `device_multi_people` | 8 people on one phone | +1.0 |
| `strangers_on_phone` | different surnames on one phone within 3 days | +1.5 |
| `local_shared_phone` | 3+ people, one district, each applied once, own SIMs and accounts, district not busy | −2.5 |
| (not `burst_people`) | spread over 6 days | 0 |
| (not `high_amount`) | median ₹3,000 | 0 |
| **Total** | | **−4.0 → 0.018, no ring id** |

0.018 is below the 0.0393 threshold, so these ring members count as **missed**. And no soft group catches them: the
4 rows at the same branch have different pin codes.

**Why we accept this miss:** to the detector, this group is identical to an honest neighbour or shopkeeper helping 8
local people apply on their phone. Task 11 chose to protect those helpers (section 9.2).

::: {.box .infer}
[Inferred: a possible narrow fix]{.boxtitle}

This ring does leave coordination signals that an honest helper's customers might not: most members ask for the same
amount and use one branch. That is the same kind of signal Task 8 uses for household cells. Whether honest helpers'
customers look different on these signals has **not** been tested; the team decided that any such change comes to
the team first (section 9.4).
:::

## 11.6 Example F, fraud with nothing shared: a sleeper ring (true ring R5)

Eight people, each with their own phone, SIM and account, applying about every 4 days from 6 Oct to 4 Nov 2026. Each
is alone after union-find (score 0). But all 8 have an account at branch **PYTM0094807**, all live in pin **221004**,
all were born in **2002**, and all asked for ₹45,000–50,000.

Step 6 (soft groups) puts the 8 rows with key (PYTM0094807, 221004) together:

| Soft rule | Why | Weight |
| --- | --- | --- |
| `soft_base` | | −5.5 |
| `soft_people` | 8 people × 0.55 | +4.4 |
| `soft_high_amount` | median ₹48,000 ≥ ₹25,000 | +2.0 |
| `soft_same_channel` | all Android | +0.5 |
| `soft_dob_year` | all born in 2002 | +1.2 |
| `soft_regular` | gaps of about 4 days, regular | +1.0 |
| **Total** | | **+3.6 → 0.973, ring id `S02046`** |

This is the family that the held-out test showed we would miss if we had never imagined it (section 8.6).

## 11.7 Summary of the examples

| Example | Truth | Logit | Score | Ring id | Outcome |
| --- | --- | --- | --- | --- | --- |
| A. Payout mules | ring | +7.7 | 0.990 | `G00850` | caught and grouped |
| B. One person, many phones | ring | +5.9 | 0.988 | `G01554` | caught and grouped |
| C. Nayak family, one phone | honest | −4.8 | 0.008 | none | correctly left alone |
| D. Village centre terminal | honest | (hub: no group) | 0.0002 | none | correctly left alone |
| E. Local recruiter | ring | −4.0 | 0.018 | none | **missed** (a chosen trade-off) |
| F. Sleeper branch | ring | +3.6 (soft) | 0.965 | `S02046` | caught by the soft stage |
