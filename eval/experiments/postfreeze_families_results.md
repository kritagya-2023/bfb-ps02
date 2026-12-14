# Post-freeze attack families: a truly unseen test, and a harder test set

Reproduce:

* `python eval/run_suite.py --suite postfreeze` for the 8 datasets;
* `python tools/bfb_checker.py --problem PS-02 --repo . --run` for our new `testcases/`.

The detector is the frozen commit `73a9190`, unchanged.

## Why

The leave-one-family-out test (`lofo_results.md`) can only hold out weights and a few rules. The rest of the detector
was written with all five original families in view. The cleanest held-out test is a family designed after the
detector was frozen. These three families were written on 14 Dec 2026, after the freeze. The detector has not been
changed since.

**Disclosure.** The same team, with the same AI assistant, wrote the detector and these families, so we knew the
detector's rules while designing them. We based each family on a publicly reported pattern, not on our code. We
also accepted the results as they came, with no detector changes and no re-rolled seeds.

## The three families (generator: `--add-families id_pack_mules,kyc_rental_agent,sim_swap_takeover`)

### id_pack_mules

**Pattern.** Forged identity packs, loaded onto a freshly reset phone:

* every application has a fresh device and a fresh SIM;
* loans are small (₹5,000-20,000);
* payouts go to 3-4 rented mule accounts;
* applications are spread over 2-4 weeks.

**Public basis.**

* [Deccan Herald, citing The Indian Express](https://www.deccanherald.com/india/how-fraud-loan-apps-are-being-conned-to-lend-money-to-users-with-fake-ids-2781284): AI-made identity packs sold on Telegram for about ₹300, loaded onto an otherwise empty phone, loans of ₹5,000-20,000.
* [I4C advisory against renting bank accounts](https://deccanherald.com/india/cybercrime-alert-centre-warns-people-against-selling-or-renting-bank-accounts-company-registration-certificates-others-3252430).

### kyc_rental_agent

**Pattern.** A local recruiter applies for 6-10 villagers of one district, from the recruiter's own 1-2 phones, over 4-12 days:

* each villager keeps their own SIM, for the OTP, and their own account;
* 70% of those accounts are at one nearby branch or BC point;
* 80% of the applications ask for the same starter amount.

**Public basis.** [Star of Mysore, 28 Jan 2025](https://starofmysore.com/con-couple-cheats-35-villagers-go-at-large/amp): a couple collected the Aadhaar cards of about 35 village women and borrowed about ₹50 lakh from more than 10 lenders in their names.

**Our assumption.** The phone, SIM and account details above are ours. The report does not describe them.

### sim_swap_takeover

**Pattern.** A crew takes over the mobile numbers of 4-7 existing borrowers and re-applies in the victims' names:

* applications come from the crew's 1-2 phones;
* payouts go to 1-3 mule accounts;
* everything happens within 3-10 days.

Each victim's own earlier application is honest and unlabelled.

**Public basis.**

* [Daily Pioneer, 12 Jul 2026](https://dailypioneer.com/news/man-held-in-rs-1-6-crore-loan-fraud-racket): about 50 victims' Aadhaar-linked numbers changed, ₹1.6 crore of NBFC loans paid into accounts rented for a commission.
* SIM-swap fraud is listed in RBI's BE(A)WARE booklet (March 2022).

## Results on 8 unseen datasets (4 default + 4 foreign honest populations)

| Family | Rings | Recall at 2% FPR | Ring recall | Why |
| --- | --- | --- | --- | --- |
| sim_swap_takeover | 52 | 1.00 | 1.00 | Unrelated people on one phone, with accounts shared by unrelated people. Caught by the existing generic rules. |
| id_pack_mules | 52 | 0.99 | **0.00** | Ranked high (accounts shared by unrelated people from scattered pins), but each mule account becomes its own group. The fragments are active over 2-4 weeks, beyond the fragment-merge window (7 days), so no predicted ring reaches Jaccard 0.5. The 3-4 fragments of each ring also cost ring precision. |
| kyc_rental_agent | 52 | **0.17** | **0.00** | Scores about 0.02. The pattern is exactly what our Task 11 `local_shared_phone` discount treats as an honest local helper: unrelated people of one district on one phone, each with their own SIM and account. |

Totals per dataset (all families, including the original ones):

| Population | Score range | Score before the new families (same seeds) |
| --- | --- | --- |
| Default | 81.9-85.1 | — |
| Foreign | 73.3-80.2 | 89.6 and 91.6 (f9201 and f9202) |

## What this means

* **kyc_rental_agent is a real blind spot, and it comes from a deliberate trade-off.**
  * Task 11 accepted it to stop honest local helpers from being flagged. Task 12's busy-district guard only helps when several such phones are active in one district at the same time.
  * From the public record, a ring that recruits locals is at least as plausible as an honest neighbour helping out.
  * We have not changed the detector. This is brought to the team as a decision.
* **id_pack_mules shows the fragmentation weakness again**, which we had already seen on foreign data (device_rotation). Rings whose members share only payout accounts, rotated slowly, are ranked but not reconstructed.
* **sim_swap_takeover is caught** without any rule written for it.

## The test set we submit (`testcases/`)

`testcases/` is now:

`python gen/generate.py --out testcases --seed 7 --rings-per-family 5 --add-families id_pack_mules,kyc_rental_agent,sim_swap_takeover`

It has 5,000 rows and 40 rings in 8 families, 5 rings each. 287 ring rows, 5.7% of the file. The official checker
validates it.

| Entry | Score | Before |
| --- | --- | --- |
| Our frozen detector | 81.7 (recall 0.875, ring precision 0.769, ring recall 0.750) | 98.1 |
| The organisers' baseline | 17.9 | 17.2 |

The old test set is still reproducible (`--seed 7` alone), and a test pins its hash.
