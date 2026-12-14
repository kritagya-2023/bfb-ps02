# How we built our test cases

`python gen/generate.py --out testcases --seed 7 --rings-per-family 5 --add-families
id_pack_mules,kyc_rental_agent,sim_swap_takeover` (standard library only, deterministic). 5,000 synthetic
applications over 90 days (1 Sep to 29 Nov 2026), Tier 2-4 pin codes, Indian names, ₹1,000-50,000 tickets, only
fields a compliant lending app may collect. No real person's data.

About 4,700 rows are honest but deliberately awkward, so a detector that flags every shared identifier pays for it:
repeat borrowers, phone upgrades and SIM swaps, families sharing one dual-SIM phone, Common Service Centre web
terminals used by many villagers over weeks, couples with a joint account, and borrowers whose number is later hijacked.

40 rings (287 rows, 5.7%), 5 per family:

Attack family: payout_mule - 5-12 different people, phones and SIMs paying into 1-2 mule accounts within hours
Attack family: device_farm - 1-2 handsets with a fresh SIM and account per application, name and DOB variants
Attack family: daisy_chain - every device, SIM and account is shared by exactly two consecutive applications
Attack family: identity_reuse - one stolen name and DOB, spelling varied, from unrelated phones and accounts
Attack family: sleeper_branch - no shared identifier at all; accounts at one branch, one pin, near-maximum amounts, evenly spaced
Attack family: id_pack_mules - forged identities on freshly reset phones, small loans paid into 3-4 rented accounts over weeks
Attack family: kyc_rental_agent - a local recruiter applies for villagers of one district from 1-2 phones, same starter amount
Attack family: sim_swap_takeover - hijacked numbers of existing borrowers, re-applying from the crew's phones into mule accounts

The last three were designed after our detector was frozen, from publicly reported Indian fraud patterns, and our
own detector misses two of them. Ring ids are assigned before rows are renumbered in time order, so application ids
leak nothing.
