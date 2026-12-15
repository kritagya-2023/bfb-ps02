# 7. Dataset and Data Generation

## 7.1 Why we generate our own data

* There is **no public labelled dataset** of Indian loan applications with known fraud rings.
* Using any real person's data is forbidden by the hackathon rules (disqualification).
* The brief asks every team to build a generator, and each team's test set is used against the other teams.

So `gen/generate.py` makes fully synthetic applications. It uses only the Python standard library and is
**deterministic**: the same `--seed` always gives the same file, byte for byte (a test checks this).

## 7.2 How one application is made

| Field | How the generator makes it |
| --- | --- |
| `name` | a first name from a list of 60 and a surname from a list of 40, covering many regions (e.g. Paswan, Kalita, Reddy, Ansari). Some families use spelling variants (Mohd/Md/Mohammed, Laxmi/Lakshmi, Choudhury/Chowdhury). The foreign profile writes 20% of names initial-first ("K. Ramesh") and 10% surname-first |
| `dob` | a random date, birth year 1966–2006 |
| `pin_code` | one of 42 three-digit district prefixes from Tier 2–4 regions (Assam, Bihar, UP, Odisha, MP, Rajasthan, West Bengal, Jharkhand, Maharashtra), plus three more digits |
| `device_id`, `sim_hash`, `payout_account_hash` | random hashes. Three formatting **styles** (`--style 1/2/3`) change the look (`d_…`, `DEV…`, `acc_…`) so the detector cannot rely on id formats |
| `ifsc` | a real-looking branch code: 4-letter bank code (SBIN, PUNB, AIRP, FINO, ...) + `0` + 6 digits |
| `amount` | default profile: a tiered menu from ₹1,000 to ₹50,000, weighted towards small loans; foreign profile: a smooth (log-normal) distribution, median about ₹6,600 |
| `channel` | 86% Android, 4% iOS, 10% web |
| `ts` | a day within 90 days (1 Sep – 29 Nov 2026) and an hour weighted towards the evening |

Rings are made first, then honest applicants fill the file up to 5,000 rows. Finally all rows are **sorted by time
and renumbered**, so the application id (`A00001`, `A00002`, ...) tells you nothing about who is in a ring.

The generator writes three files: `applications.csv` (the input), `labels.csv` (which applications belong to which
ring: the answers) and `families.csv` (which attack family each ring is; our own addition, used for per-family
tables).

## 7.3 Two honest populations

The honest population is what makes the problem hard. We built **two**, on purpose with different assumptions,
because we cannot know which is closer to the hidden data.

### The default honest population

| Honest behaviour | Share of honest groups | Why it looks suspicious |
| --- | --- | --- |
| Repeat borrower: same person, phone, SIM and account, 2–4 times, weeks apart | 7% | one person, many applications |
| Phone upgrade or SIM swap by one person | 3% | one person, two phones or two SIMs |
| Family on one dual-SIM phone: 2–3 people, one surname, one pin, own SIMs and accounts | 3% | several people, one phone |
| Common Service Centre terminal: 8–30 villagers of one district, one web device, over weeks | 0.5% | many people, one device |
| Joint account of a couple: one surname, one pin, one account | 0.5% | two people, one account |
| Everyone else: one application, nothing shared | 86% | nothing |

### The foreign honest population (`--profile foreign`)

Built in Task 3 to imitate what *another team* might generate:

| Honest behaviour | Share | Why it is a trap |
| --- | --- | --- |
| Second-hand phone: two unrelated people, one device, 30–80 days apart | 8% | strangers on one phone |
| One person with two payout accounts (e.g. a Jan Dhan and a salary account) | 6% | one person, several accounts |
| SIM churn: one person, one phone, three SIMs | 5% | one person, many SIMs |
| Repeat borrower | 5% | as above |
| Family on one phone | 3% | as above |
| Common Service Centre terminal | 0.5% | as above |
| **Branches from a small pool of 40**, a few very common | all rows | unrelated people share a branch (a trap for the soft stage and for branch-based merging) |
| Continuous amounts, initial-first and surname-first names | all rows | breaks rules that assume amount tiers or "First Last" names |

### Honest look-alike households (only with `household_cells`)

When the `household_cells` attack family is requested, 0.8% of honest groups become a family of 3–4 on one phone
**applying together within two days**, each with their own amount. This makes sure that "a household applying
together" is not automatically a ring in our data.

## 7.4 The 14 attack families

An **attack family** is one style of fraud ring. Each family is a recipe; each ring is one random instance of it.

![The families grouped by what they share. The further right, the less they share, and the harder they are to catch.](figures/fig_families.svg){width=100%}

| Family | Profile | How a ring is built | What gives it away | Our result (section 8) |
| --- | --- | --- | --- | --- |
| `payout_mule` | default | 5–12 people on their own phones, all paid into 1–2 mule accounts at one branch, 5–50 minutes apart, high amounts | many people → one account, burst | caught |
| `device_farm` | default | 1–2 handsets, 4–10 applications, fresh SIM and account each time; 60% are name and DOB variants of one identity; within hours | many identities → one phone; one person → many accounts | caught |
| `daisy_chain` | default | 5–9 applications, each identifier shared by exactly two neighbours in a chain, over 1–3 weeks | the "every value used exactly twice" shape | caught |
| `identity_reuse` | default | one stolen name and DOB, spelling varied, sometimes in capitals, from 3–6 unrelated phones, SIMs and accounts | one person → many kits | caught |
| `sleeper_branch` | default | 5–9 people sharing **nothing**; accounts at one branch, one pin, birth years in one year, near-maximum amounts, evenly spaced every 2–5 days | only attribute similarity (soft stage) | caught, but missed when held out |
| `mule_slow` | foreign | 8–16 people paying into 3–4 mule accounts at different branches, over 2–5 days | shared accounts; ring split into fragments | mostly caught (Task 6) |
| `device_rotation` | foreign | a pool of 3–5 phones used at random by 8–14 unrelated people, fresh SIM and account each, over a week | strangers on phones; ring split per phone | ranked, rarely rebuilt |
| `sim_recycler` | foreign | 2 SIMs reused by 6–10 identities, each on a new phone, over 3 days | many people → one SIM | caught (Task 4) |
| `org_sample_style` | foreign | the two patterns in the organisers' public sample: one account with a different branch code on every row, or one phone with fresh SIMs and spelling/DOB variants | account under many branch codes; name variants | caught |
| `big_ring` | foreign | 20–40 members drawing from pools of 6 phones, 10 SIMs and 5 accounts, over 10 days | everything shared | caught |
| `household_cells` | either (opt-in) | a ring split into 2–4 cells, each looking like a household (3–4 people, one phone, one surname, one pin); amounts the same, near-equal or unrelated | cells start together and ask for the same uncommon amount | partly (Task 8) |
| `id_pack_mules` | either (post-freeze) | forged identities on freshly reset phones (fresh device and SIM every time), small loans, payouts rotated over 3–4 rented accounts, over 2–4 weeks | shared accounts, but slow | ranked, never rebuilt |
| `kyc_rental_agent` | either (post-freeze) | a local recruiter applies for 6–10 villagers of one district from 1–2 phones over 4–12 days; own SIMs and accounts, mostly one branch, the same starter amount | strangers on one phone... from one district | **missed** |
| `sim_swap_takeover` | either (post-freeze) | a crew hijacks 4–7 existing borrowers' numbers and re-applies in their names from 1–2 phones into 1–3 mule accounts within 3–10 days; each victim's own earlier application is honest | shared phones and accounts, burst | caught |

The first five were designed with the detector. The foreign five were designed in Task 3 to look like other teams'
data. `household_cells` came from Task 7's evasion probe. The last three were designed **after the detector was
frozen**, from public Indian fraud reports, as a truly held-out test.

## 7.5 Generator options

```
python gen/generate.py --out DIR [--seed 7] [--n 5000] [--profile default|foreign]
                       [--families a,b,c] [--add-families household_cells,...]
                       [--rings-per-family N] [--style 1|2|3]
```

| Option | Effect |
| --- | --- |
| `--seed` | which random file you get (same seed, same file) |
| `--n` | number of rows (default 5,000) |
| `--profile` | which honest population and which default families |
| `--families` | replace the profile's family list |
| `--add-families` | add families to the profile's list (opt-in families never change outputs unless requested) |
| `--rings-per-family` | default 8 (default profile) or 5 (foreign) |
| `--style` | id formatting style |

## 7.6 Our submitted test set (`testcases/`)

Made with one command (`testcases/README.md`):

```
python gen/generate.py --out testcases --seed 7 --rings-per-family 5 \
    --add-families id_pack_mules,kyc_rental_agent,sim_swap_takeover
```

| Property | Value |
| --- | --- |
| Rows | 5,000 applications over 90 days |
| Rings | 40: the 5 default families + the 3 post-freeze families, 5 rings each |
| Ring rows | 287 (5.7% of the file; the rules allow 2–10%) |
| Honest rows | 4,713, including the SIM-swap victims' own earlier applications |
| Validation | passes the organisers' checker: exactly 5,000 rows, valid fields, 2–10% ring rows, at least 3 rings, at least 2 "Attack family:" lines in the README |
| Scores | ours **81.7**, organisers' baseline 17.9 |

Before 14 Dec, the test set was the default profile with seed 7 alone (5 families, 40 rings, 276 ring rows). We
scored 98.1 on it. We replaced it with a harder set that includes two families our own detector misses, because a
test set earns points by being *hard*, and because it is the honest thing to do. The old set can still be
reproduced, and a test pins its hash.

## 7.7 Every assumption, and where it comes from

`report/assumptions.md` lists every assumption with one of three labels:

* **Sourced**: a public document supports the value directly (e.g. RBI requires disbursal into the borrower's own
  account; IFSC and pin code formats; the 90-day window).
* **Informed**: a public document supports the pattern, but the exact number is ours (e.g. GSMA phone-ownership
  figures support "families share phones", but the 3% share is ours; 5.67 lakh CSCs support public terminals, but
  0.5% is ours; the channel mix follows StatCounter's ~94% Android share).
* **Ours**: no public base rate exists (repeat-borrower rate, phone upgrades, second-hand phones, joint accounts).

The three post-freeze families each have a public basis: forged identity packs sold for about ₹300 and loans of
₹5,000–20,000 (Deccan Herald citing The Indian Express); a couple who collected Aadhaar cards of about 35 village women
and borrowed about ₹50 lakh in their names (Star of Mysore, Jan 2025); about 50 victims' Aadhaar-linked numbers
changed for ₹1.6 crore of loans (Daily Pioneer, Jul 2026), and SIM swap is named in RBI's BE(A)WARE booklet.

::: {.box .warn}
[Be careful]{.boxtitle}

The shares of honest look-alike behaviour are **our estimates**. No public source says how often Indian small-loan
borrowers share a phone or use a CSC. That is exactly why we test on two honest populations and report both, and why
we never claim either one matches reality (`report/assumptions.md`, section 5).
:::

::: {.box .learn}
[What we learned building data]{.boxtitle}

* The generator and detector were written by the same people, so the generator tends to contain only the patterns the
  detector already knows. The foreign profile and the post-freeze families were deliberate attempts to break that.
* Small details of the generator decide results: a 40-branch pool broke the Task 2 merge rule; a small name pool made
  the "R. Pankaj" coincidence in Task 14 possible; only 42 district prefixes make busy districts more likely than in
  real India (Task 12 write-up).
:::
