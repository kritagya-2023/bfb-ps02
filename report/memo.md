# One Person, Many Phones: memo

*PS-02 submission memo, team kpn_balance. Detector frozen at commit `73a9190`; numbers from the repository as of 14 Dec 2026.*

## 1. What we built

An instant-loan lender sees thousands of first-time borrowers a day and cannot call each one. Some applicants are
not who they seem. Some are one person behind many phones; some are many people behind one account. We built:

* **a generator** (`gen/generate.py`): Indian-shaped synthetic applications. It covers 14 attack families and two
  honest populations, with honest look-alikes that share phones and accounts for innocent reasons. Each assumption
  has its basis in Appendix B.
* **a detector** behind `run.py`. It scores every application and gives a ring id to every group it is confident
  about. It uses the standard library only, is deterministic, and reads nothing but the input file.
* **an analyst ring view** (`tools/ring_view.py`): one offline page with a screen for each flagged ring. Each screen
  gives one sentence about the ring, the reasons in plain language, and a picture of who shares which phone, SIM or
  bank account.
* **an honest evaluation**: two held-out tests, a per-family table and a list of what we miss (Appendix A).

## 2. Entity resolution rule

**Two applications are the same person** when both of these hold.

1. The **dates of birth** match, differ by one day, or have day and month swapped.
2. The **names** match, in either order ("Ramesh Yadav", "Yadav Ramesh"). Two words match when:
   * their phonetic skeletons are equal, or one edit apart (sh/s, w/v, z/j, doubled letters, vowels after the
     first letter);
   * or the raw words are one edit apart;
   * or one word is an initial of the other.

   Common aliases are merged (Md/Mohd/Mohammed, Laxmi/Lakshmi) and titles are dropped (Smt, Shri, Dr).

An exact match, with the same normalised name and the same date of birth, always links two applications. A fuzzy
match links them only when they were made **within 7 days** of each other, because two loose resemblances weeks
apart are more often two people.

**Devices, SIMs and payout accounts are the same** when the identifiers are identical after trimming and lower-casing.
Three exceptions:

* **Blank identifiers link nothing.**
* **Hub identifiers do not link.** A hub is an identifier used by at least 5 people, fewer than half of them in its
  busiest 7 days. Examples are a public web terminal or a placeholder SIM.
* **Gaps break links.** An identifier silent for more than 21 days starts a new segment, so a phone passed on to a
  relative weeks later does not join a ring.

## 3. How a group is scored

Applications linked by a shared device, SIM, payout account or person form a **group**. Each group gets a logistic
score from about 20 written rules (`SCORE_RULES` in `detector/core.py`).

**Evidence for a ring:**

* many people paid into one account;
* one account under several branch codes;
* three or more people within 3 days;
* applications minutes apart;
* unrelated people on one phone;
* one person with several bank accounts;
* identifiers reused exactly twice in a chain;
* high amounts;
* scattered pin codes.

**Honest explanations, which lower the score:**

* a family sharing a phone or number;
* a joint account;
* a public web terminal used over weeks;
* a household applying together;
* neighbours from one district on one phone.

Groups that share no identifier but share a bank branch and pin code are scored separately, on near-maximum
amounts, birth years in one year and regular spacing. A group scoring at least 0.5 gets a ring id. Flagged fragments
active at the same time with matching profiles are merged.

## 4. Latency budget

**At most 5 seconds for a 5,000-application file, and 60 seconds for 100,000, on one CPU core with no network.**

| Applications | Measured time |
| --- | --- |
| 5,000 | 0.3 s |
| 20,000 | 1.6 s |
| 100,000 | 23.4 s |

These are batch runs on Python 3.11. About 80% of the time is spent on person matching.

## 5. What the evaluation shows

**On the families we built the detector on, it is strong.**

| Data | Score |
| --- | --- |
| Default honest population | 98.1-99.7 |
| Default, fresh seeds (mean) | 98.8 |
| Foreign honest population, built to differ from ours | 90.6-94.2 |
| Foreign, fresh seeds (mean) | 90.6 |

These numbers are not held out: we wrote a rule for each of these families.

**Held-out test 1: leave one family out.** Our weights are hand-set, so we refitted them by logistic regression
on four families and tested on the fifth. A strict variant also removes the rules written for the held-out family.

* payout_mule and daisy_chain are still caught (61 and 63 of 64 rings).
* device_farm loses small rings (49 of 64).
* identity_reuse is ranked high, but no ring is formed.
* sleeper_branch, which shares no identifier, is **missed completely**.

**Held-out test 2: three families designed after the freeze**, from public Indian fraud reports.

* SIM-swap takeovers are caught (52 of 52 rings).
* Forged-identity rings paying into rented accounts are ranked high (recall 0.99), but **none is rebuilt as a ring**.
* A local recruiter applying for villagers is **missed** (recall 0.17).

Our submitted test set contains all eight families. On it, we score **81.7**; the organisers' baseline scores 17.9.

## 6. What we miss, and why

1. **Local recruiters.** We chose to treat neighbours on one phone as honest helpers, to avoid flagging village
   families. Rings that recruit neighbours get the same discount.
2. **Slow, account-only rings.** These are rings whose members share only payout accounts, rotated over weeks. They are ranked, but split into
   fragments. That costs ring recall and ring precision.
3. **Rings nobody imagined that share nothing.** Our soft branch-and-pin stage exists only because we designed
   such a family.
4. **Public terminals used by a ring.** Ignoring hub identifiers protects honest villagers, but it hides a ring
   working from a CSC (subset ring recall 0.53 default, 0.32 foreign).

## 7. What we left out

* No learned model in the submission. The weights stay hand-set and readable; learned weights are used only in the
  held-out test.
* No incremental, per-application scoring mode. Scoring is per file.
* No real data. The shares of honest look-alike behaviour are our estimates; no public base rate exists for them
  (Appendix B, section 5).
* No device fingerprints beyond the given id, no IP data, and no contact lists. Lending apps may not read contact lists, under RBI's 2025 Digital Lending Directions and Google Play policy.

## 8. Use of AI tools

The code, tests, generator, evaluation and this memo were written with Claude Code (Anthropic, model Claude Opus 5.5) under the
team's direction. The team reviewed and approved each step. Public sources were found with web search and checked
by reading them; Appendix B links every one.

---

*Appendix A: Results per attack family. Appendix B: Generator assumptions and their public sources.*
