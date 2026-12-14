# Generator assumptions and their public sources

This document lists every assumption in `gen/generate.py`, with its value and its basis.

The basis is one of three kinds:

* **Sourced**: a public document supports the value directly.
* **Informed**: a public document supports the pattern, but the exact number is ours.
* **Ours**: no public base rate was found, so we chose the value and say so.

Sources were checked on 14 Dec 2026. Our generator uses no real person's data, and no dataset is copied into it.

## 1. What a lending app may see (the schema)

| Assumption | Value in the generator | Basis | Source |
| --- | --- | --- | --- |
| Loan money goes into the borrower's own bank account. A payout account shared by unrelated borrowers is therefore abnormal. | Honest applicants always use their own account, except for joint accounts of a couple. | Sourced | RBI (Digital Lending) Directions, 2025, para 9(i)-(ii): disbursal "shall always be made into the bank account of the borrower", with no pass-through or pool accounts ([RBI](https://www.rbi.org.in/Scripts/FS_Notification.aspx?Id=12848)) |
| The app may not read contacts, files, media or call logs, so there are no social-graph fields. | The schema has only device, SIM, payout account, IFSC, pin, name, DOB, amount, channel and time. | Sourced | RBI Digital Lending Directions 2025, para 12(i); Google Play Financial Services policy for personal loan apps, which prohibits READ_CONTACTS, READ_MEDIA_IMAGES, ACCESS_FINE_LOCATION and READ_PHONE_NUMBERS ([Google Play](https://support.google.com/googleplay/android-developer/answer/9876821)) |
| A SIM identifier is available as a hash. | `sim_hash` is given on every row. | Ours, from the organisers' schema | Google Play blocks READ_PHONE_NUMBERS, so we assume the lender gets a hashed SIM or number through an allowed route, such as an OTP-verified number. |
| Pin codes have a structure: the first 3 digits are a sorting district. | Pins are drawn from 42 three-digit prefixes of Tier 2-4 districts. We treat "same first 3 digits" as "same district". | Sourced | India Post PIN structure ([overview](https://en.wikipedia.org/wiki/Postal_Index_Number)) |
| IFSC format: 4 letters of bank, then 0, then 6 characters of branch. | Bank codes include large public banks, private banks, payments banks and small finance banks. | Sourced | RBI IFSC format ([overview](https://en.wikipedia.org/wiki/Indian_Financial_System_Code)) |
| Channel mix | 86% Android, 4% iOS, 10% web | Informed | StatCounter: India mobile OS share about 94% Android and 6% iOS ([StatCounter](https://gs.statcounter.com/os-market-share/mobile/india/2025)). The 10% web share for assisted applications at kiosks is ours. |
| Ticket size | ₹1,000-50,000 (organisers' range). Default population: a tiered menu weighted to ₹1,000-10,000. Foreign population: log-normal, median about ₹6,600. | Informed | The organisers fix the range. CRIF reports that loans under ₹10,000 are a distinct, fast-growing segment with higher delinquency ([CRIF, Jan 2025](https://www.crifscore.com/news-events/news/2025/jan/personal-loans-under-rs-10-000-record-higher-default-rate)). The weights are ours. |
| Time window | 90 days (1 Sep - 29 Nov 2026) | Sourced | Organisers' rule: all timestamps within 90 days |
| Names | First and last names drawn from common Indian names across regions, with spelling variants (Mohd/Md/Mohammed, Lakshmi/Laxmi). The foreign population adds initial-first and surname-first forms. | Ours | No real person's data. Combinations are random. |

## 2. Honest applicants who look suspicious

These matter most: they are what pushes a naive detector's false-positive threshold up.

| Behaviour | Share in the generator | Basis | Source |
| --- | --- | --- | --- |
| Family members sharing one phone (same surname and pin, own SIMs and accounts) | 3% of honest groups (default), 3% (foreign) | Informed | GSMA Mobile Gender Gap Report 2024: in India 75% of women and 85% of men own a mobile phone, and only 35% of women own a smartphone ([GSMA](https://www.gsma.com/r/wp-content/uploads/2024/05/The-Mobile-Gender-Gap-Report-2024.pdf), p. 20 and 31). People without a phone of their own use a family member's. The 3% is ours. |
| Common Service Centre web terminal: 8-30 villagers from one district on one device, weeks apart | 0.5% of honest groups | Informed | 5.67 lakh CSCs are functional, 4.41 lakh at gram-panchayat level (MeitY via PIB, 12 Dec 2025, [PIB](https://pib.gov.in/PressReleasePage.aspx?PRID=2202905)). The share is ours. |
| Repeat borrowers: the same person, device, SIM and account, weeks apart | 7% (default), 5% (foreign) | Ours | No public repeat rate for small-ticket digital loans was found. |
| Phone upgrade or SIM swap by one person | 3% (default); SIM churn over 3 SIMs 5% (foreign) | Ours | - |
| Second-hand phone: two unrelated people on one device id, 30-80 days apart | 8% (foreign only) | Ours | - |
| One person with two payout accounts, for example Jan Dhan and salary | 6% (foreign only) | Ours | - |
| Joint account of a couple | 0.5% (default only) | Ours | - |
| Unrelated people at one branch (small pool of 40 IFSCs, Zipf-weighted) | foreign population | Ours | Represents one rural branch or banking-correspondent point serving a whole area. |
| Households applying together from one phone within two days | 0.8% of groups, only when household_cells is requested | Ours | - |
| A borrower whose number is later hijacked (their own earlier application is honest) | part of sim_swap_takeover | Informed | See family 9 below. |

## 3. Fraud prevalence

| Assumption | Value | Basis | Source |
| --- | --- | --- | --- |
| Share of applications that belong to a ring | 5.7% in our submitted test set; 2-10% allowed | Organisers' rule, plus Ours | TransUnion's H1 2026 report gives a 7.1% suspected digital-fraud attempt rate in India across all industries, and 2.6% for financial services ([Outlook Business, Jun 2026](https://www.outlookbusiness.com/news/india-digital-fraud-rate-nearly-double-global-average-at-71-says-transunion-report)). These are attempts across all transactions, not ring membership in loan applications. We found no public base rate for coordinated rings in Indian digital lending. |
| Mule accounts are common | Mule accounts are central to several families | Sourced | MHA froze about 4.5 lakh mule bank accounts (Business Standard, Nov 2024, [link](https://business-standard.com/india-news/centre-freezes-450-000-mule-bank-accounts-used-in-cyber-fraud-schemes-124111200320_1.html)). I4C warned citizens not to sell or rent their bank accounts ([Deccan Herald](https://deccanherald.com/india/cybercrime-alert-centre-warns-people-against-selling-or-renting-bank-accounts-company-registration-certificates-others-3252430)). |

## 4. Attack families

Each family is our own design. The **pattern** is informed by public reports. **Sizes, timings and amounts are ours** unless stated.

1. **payout_mule.** 5-12 people, each on their own phone, paying into 1-2 mule accounts within hours.
   * Basis: mule accounts (MHA / I4C above).
   * Abnormal because RBI requires disbursal into the borrower's own account.
2. **device_farm.** 1-2 handsets, a fresh SIM and account per application, and spelling and DOB variants of one name, within a day.
   * Basis: phone farms using forged identity packs ([Deccan Herald, citing The Indian Express](https://www.deccanherald.com/india/how-fraud-loan-apps-are-being-conned-to-lend-money-to-users-with-fake-ids-2781284)).
   * The handset count is ours.
3. **daisy_chain.** Every device, SIM and account is shared by exactly two consecutive applications, over 1-3 weeks.
   * Ours: written as an evasion of "count the people behind one identifier".
4. **identity_reuse.** One stolen name and DOB, spelling varied, from unrelated phones and accounts.
   * Basis: loans taken on misused Aadhaar/PAN details of about 50 victims ([Daily Pioneer, Jul 2026](https://dailypioneer.com/news/man-held-in-rs-1-6-crore-loan-fraud-racket)).
5. **sleeper_branch.** No shared identifier: accounts opened at one branch, one pin, near-maximum amounts, evenly spaced over weeks.
   * Ours: written as the hardest case, where only attribute similarity remains.
6. **Foreign profile families: mule_slow, device_rotation, sim_recycler, org_sample_style, big_ring.**
   * Ours: written to look like what other teams might generate.
   * org_sample_style copies the two patterns in the organisers' public 200-row sample.
7. **household_cells.** A ring split into 2-4 cells, each looking like one household.
   * Ours: written to evade household discounts.
8. **id_pack_mules (post-freeze).** Forged identities on freshly reset phones, ₹5,000-20,000 loans, payouts rotated over 3-4 rented accounts for 2-4 weeks.
   * Sourced pattern and amounts: identity packs for about ₹300 and loans of ₹5,000-20,000 (Deccan Herald / Indian Express, above).
   * Rented accounts: I4C (above).
9. **kyc_rental_agent (post-freeze).** A local recruiter applies for 6-10 villagers of one district from 1-2 phones over 4-12 days. The villagers keep their own SIMs and accounts and ask for the same starter amount.
   * Basis: a couple collected the Aadhaar of about 35 village women and borrowed about ₹50 lakh from more than 10 lenders in their names ([Star of Mysore, Jan 2025](https://starofmysore.com/con-couple-cheats-35-villagers-go-at-large/amp)).
   * The phone, SIM and account details are ours.
10. **sim_swap_takeover (post-freeze).** A crew takes over 4-7 existing borrowers' numbers and re-applies in their names from 1-2 phones into 1-3 mule accounts within 3-10 days.
    * Basis: changed Aadhaar-linked numbers of about 50 victims, with loans paid into accounts rented for a commission (Daily Pioneer, above).
    * SIM swap is a named modus operandi in RBI's BE(A)WARE booklet (March 2022).

## 5. What we could not source

The shares of honest look-alike behaviour (sections 2 and 3) are our own estimates. No public source gives, for
Indian small-ticket digital lending, how often borrowers share a phone, use a CSC, repeat-borrow or hold joint
accounts. We therefore test the detector on two honest populations with different shares, default and foreign, and
report both. We do not claim either matches reality. A lender's own data would replace these numbers first.
