# 1. Problem Statement

## 1.1 The world we are working in

Think of an **instant-loan app**. Someone in a small town in Assam or Bihar downloads the app, types their name, date
of birth, pin code and bank details, and asks for a small loan, say ₹5,000. If the app says yes, the money arrives in
their bank account within minutes.

The lender (in our hackathon, True Balance) gets thousands of these applications every day. Most applicants are
first-time borrowers with little or no credit history. The lender cannot phone every applicant or visit them. It has
to decide from the few details on the application.

Most applicants are honest. But some are part of a **fraud ring**: a group of people (or one person pretending to be
many people) who apply for many loans in a coordinated way and never pay them back.

## 1.2 What a fraud ring looks like

The problem statement is called **"One Person, Many Phones"**, and the name describes two classic patterns:

* **One person, many phones.** One fraudster (often with a stolen identity) applies again and again. Each time they
  use a different phone, a different SIM card and a different bank account, and they spell their name slightly
  differently ("Mohd Imran", "Mohammed Imran", "Md. Imran"). To the app, it looks like many different people.
* **Many people, one account.** Many different people (real or fake) apply, and the loan money for all of them is
  paid into the **same bank account**. That account is called a **mule account**: an account that collects money for
  the ring.

There are also cleverer rings that share almost nothing, and we will meet them later (section 7).

::: {.box .key}
[Key idea]{.boxtitle}

A fraud ring leaves **traces of coordination**: things that are shared between applications that should not be
shared (a phone, a SIM, a bank account, an identity), or a timing that is too tight to be a coincidence (many people
within a few hours).
:::

## 1.3 Why this is hard: honest people share things too

If sharing were always suspicious, the problem would be easy: "flag every group that shares a phone". But honest
people share all the time, especially in the places this lender serves:

* **Families share one phone.** In India, 75% of women and 85% of men own a mobile phone, and only 35% of women own a
  smartphone (GSMA Mobile Gender Gap Report 2024). Many people apply from a relative's phone.
* **Village service centres.** India has about 5.67 lakh Common Service Centres (CSCs) (MeitY via PIB, Dec 2025). A
  CSC operator helps many villagers apply from one computer, over weeks.
* **Married couples have joint accounts.** Two people, one surname, one pin code, one bank account.
* **People change phones and SIMs**, apply again as repeat borrowers, or buy second-hand phones.

These honest people are called **honest look-alikes** in this guide: they look a little like a ring, but they are not.

![Two groups that both share things. The left one is an honest family; the right one is a fraud ring. Our detector has to tell them apart using only the application fields.](figures/fig_problem.svg){width=100%}

::: {.box .why}
[Why honest look-alikes matter so much]{.boxtitle}

If a detector flags an honest family as a fraud ring, a real family is refused a loan, and the lender loses a good
customer. It also hurts our score directly: the main metric (section 8) only counts the frauds we catch *after*
we are allowed to wrongly flag 2% of honest people. So every honest person we score too high makes it harder to
catch real fraud. **Scoring honest look-alikes low is where most of the points come from** (`PLAN.md`).
:::

## 1.4 What information do we get?

Each loan application is one row in a file called `applications.csv`. It has exactly these 11 columns:

| Column | What it is | Example |
| --- | --- | --- |
| `application_id` | A unique id for this application | `A00850` |
| `ts` | Date and time the application was made | `2026-09-16T19:59:00` |
| `name` | Applicant's name, as typed | `Vikram Paswan` |
| `dob` | Date of birth | `1982-10-25` |
| `pin_code` | 6-digit Indian postal code | `781051` |
| `device_id` | An id for the phone or computer used | `d_78953f...` |
| `sim_hash` | A scrambled (hashed) id for the SIM card / mobile number | `512681...` |
| `payout_account_hash` | A hashed id for the bank account the loan is paid into | `c14021...` |
| `ifsc` | The bank branch code of that account | `SBIN0711580` |
| `amount` | Loan amount asked for, ₹1,000 to ₹50,000 | `45000` |
| `channel` | `android`, `ios` or `web` | `android` |

A **hash** is a scrambled version of a value. Two equal values give the same hash, so we can tell when two
applications use the same SIM or account, but we cannot see the real number. That protects privacy.

What we do **not** get: contacts, photos, location, call logs, or IP addresses. Lending apps in India are not allowed
to read contacts and similar data (RBI Digital Lending Directions 2025, para 12; Google Play policy for personal loan
apps). So we cannot build a "who knows whom" social network. We only have the 11 columns above.

## 1.5 What we must produce

`run.py` reads `applications.csv` and writes `scores.csv` with one row per application:

| Column | Meaning |
| --- | --- |
| `application_id` | Same id as the input |
| `fraud_score` | A number from 0 to 1. Higher means "more likely part of a ring". |
| `ring_id` | A label for the group we think this application belongs to (for example `G00850`), or empty if we do not think it is in a ring. All members of one predicted ring get the same `ring_id`. |

So there are two jobs at once: **rank** every application by risk (the score), and **group** the suspicious ones
into rings (the ring id).

## 1.6 What the organisers asked for, and how we are judged

The PS-02 brief asks each team to build five things:

1. A **generator** of synthetic (made-up) applications with Indian-shaped fields and at least 4 attack families of
   our own design, with every assumption backed by a public source.
2. A written **entity-resolution rule**: when are two applications the same person?
3. A **detector** behind `run.py` that scores each application and each cluster within a latency budget that we
   state ourselves.
4. An **analyst ring view**: one screen showing a flagged cluster and what it shares.
5. A **held-out test**: train on all but one attack family, test on the last one, and honestly report what we miss.

How the entry is scored (from the organisers' brief and rules pages, as summarised in our submission audit of 14 Dec
2026, kept in the team's project notes):

| Part | Points | What it measures |
| --- | --- | --- |
| Hidden organiser test set | 36 | Our detector on data we never see |
| Other teams' test sets | 24 | Our detector on the data other teams generate |
| Test-case quality | 10 | How good our own test set is |
| Judges | 30 | Assumptions vs public base rates, honesty of the held-out report, whether a non-expert can read the ring view in 30 seconds |

On each test set, the automatic score is:

**score = 50 × recall at 2% FPR + 25 × ring precision + 25 × ring recall** (out of 100)

Section 8 explains each of these three numbers slowly, with examples. For now, the short version:

* **Recall at 2% FPR**: of all ring members, what share do we score higher than 98% of honest applications?
* **Ring precision**: of the rings we predict, what share really match a true ring?
* **Ring recall**: of the true rings, what share did we find?

::: {.box .warn}
[Be careful]{.boxtitle}

60 of the 100 points (36 + 24 in the table above) come from running our detector on data **we never see**. The
organisers' checker itself warns: "a high number here proves your entry runs, not that
it will win". This is why most of our work was about **generalising** (working well on unfamiliar data), not about
scoring higher on our own data.
:::

## 1.7 The problem in one sentence

> Given only 11 fields per loan application, find the groups of applications that are coordinated fraud rings, give
> them high scores and a shared ring id, and leave honest people who share phones, computers and accounts alone.

::: {.box .check}
[Check your understanding]{.boxtitle}

1. Why can't we simply flag every phone used by more than one person?
2. What is a mule account?
3. Which two things does `run.py` output for each application?

*Answers: (1) honest families and village centres share phones too; (2) a bank account that collects loan money for
a ring; (3) a fraud score from 0 to 1 and a ring id (possibly empty).*
:::
