# Leave-one-family-out (LOFO) results

Reproduce: `python eval/lofo.py --weights` (about 80 s, standard library only). The detector is the frozen commit
`73a9190`; the script never edits `detector/core.py`.

## Method, and why it is not simply "run the detector on one family"

The brief asks us to train on all but one attack family and test on the last one. Our submitted detector does not
train: we set its rule weights by hand while all five default families were in view. Running it on one family would
therefore not be a held-out test, and we do not report it as one.

`eval/lofo.py` keeps everything in the detector except the weights: entity resolution, grouping, every rule's
definition and the later stages (fragment merge, household link). It then fits the weights by logistic regression
on data where the held-out family is absent from every row. A rule that only that family triggers gets no weight
from the data. It scores each held-out family in four ways, all on the same eight unseen test datasets:

| Column | Weights | Held out? |
| --- | --- | --- |
| frozen | the submitted, hand-set weights | **No.** We saw every family while setting them. Shown as a reference. |
| fit-all | fitted on all five families | No. This is the in-sample reference for the fitting method. |
| lofo | fitted on the other four families only | Yes, for the weights |
| lofo-strict | as lofo, and the rules that describe the held-out family's own pattern are switched off | Yes, for weights and for the family-specific rules |

The rules switched off in lofo-strict are our own judgement of which rules each family motivated:

| Held-out family | Rules switched off |
| --- | --- |
| payout_mule | `acct_multi_people`, `acct_extra_people` |
| device_farm | `device_multi_people` |
| daisy_chain | `chain` |
| identity_reuse | `person_multi_kit`, `person_many_accts`, `person_burst`, `name_variants` |
| sleeper_branch | the whole soft (branch + pin) stage |

**What still leaks.** The following were written with all families in mind, and the LOFO cannot remove them:

* the entity-resolution rule;
* the union-find grouping;
* the honest look-alike rules;
* the generic rules (`burst_people`, `rapid_fire`, `high_amount`, `scattered_pins`).

The LOFO numbers are therefore an upper bound on what a team that had never imagined the family would catch.

**Data.**

| Use | Seeds | Families |
| --- | --- | --- |
| Training | 6001-6004 (default honest population) and 6101-6104 (foreign honest population) | the four training families |
| Test | 7001-7004 and 7101-7104 | all five families |

All sets use 8 rings per family. No test seed is used for training, and none of these seeds is used anywhere else in `eval/`.

**Fit.** Each application in a group is one row. Every rule weight has a Gaussian prior with standard deviation 2; the bias is not penalised. A stage whose training data holds no ring member is switched off.

**One change after the first run, disclosed.** The first run penalised the weights far more strongly, and it trained on the default honest population only. It had two visible faults, both in the training data and the in-sample column:

* The in-sample fit-all column lost 7 of 32 identity_reuse rings.
* The soft stage had no honest training rows, because default-profile branches are almost never shared.

We changed the penalty once and added the foreign honest population. The decision did not use held-out results.
The first run's recall values were essentially the same; its numbers are not used.

## Results (8 unseen test sets, 64 rings per family)

Each cell gives two numbers:

* recall at 2% FPR: the family's members against all honest applications, averaged over the test sets;
* rings matched: rings matched by one of our ring ids at Jaccard ≥ 0.5.

| Held-out family | frozen (not held out) | fit-all (in-sample) | **lofo** | **lofo-strict** |
| --- | --- | --- | --- | --- |
| payout_mule | 1.00 / 64 of 64 | 1.00 / 64 of 64 | **0.99 / 61 of 64** | **0.99 / 61 of 64** |
| device_farm | 1.00 / 60 of 64 | 1.00 / 63 of 64 | **1.00 / 49 of 64** | **1.00 / 49 of 64** |
| daisy_chain | 1.00 / 63 of 64 | 1.00 / 63 of 64 | **1.00 / 63 of 64** | **1.00 / 63 of 64** |
| identity_reuse | 1.00 / 64 of 64 | 1.00 / 64 of 64 | **1.00 / 0 of 64** | **0.88 / 0 of 64** |
| sleeper_branch | 1.00 / 64 of 64 | 1.00 / 64 of 64 | **0.00 / 0 of 64** | **0.00 / 0 of 64** |

Honest applications given a ring id, mean per test set: frozen 0.0, fit-all 0.0, lofo 0.3, lofo-strict 0.3.

## What we miss, honestly

* **sleeper_branch is not caught at all when held out (recall 0.00).** Its members share no device, SIM or account.
  Only attribute similarity links them: one branch, one pin, near-maximum amounts, birth years in one year, and
  regular spacing. Nothing in the other four families teaches a detector to look at that, and the soft stage gets
  no ring member to learn from. Our soft stage exists only because we designed this family ourselves. A detector
  built without that foresight would miss such rings completely.
* **identity_reuse members still score high, but no ring is formed (0 of 64).**
  * Its members rank above 98% of honest applications in lofo (recall 1.00), and in lofo-strict 0.88 of them still do. The ranking comes from the generic rules (`high_amount`, `scattered_pins`).
  * The ring id needs a score above 0.5, and none reaches it. Without identity_reuse in training, "one person, several bank accounts" is learned as normal: the honest population holds people with a Jan Dhan and a salary account, so `person_multi_kit` gets weight −1.5 instead of +3.3.
  * In other words, an identity being reused is only suspicious once you have seen it being abused.
* **device_farm loses 15 of 64 rings (49 of 64 matched)**, although all its members still rank high. With the
  family held out, the weight on "several people on one phone" falls from 3.2 to 0.04, because honest families share
  phones. The rings it then misses are mostly small: 11 of the 15 have only 4-5 members, and they stay below 0.5.
* **payout_mule and daisy_chain generalise.** Generic signals catch them without their own rules: bursts, rapid
  applications, people from scattered pins, high amounts, and accounts shared by unrelated people. daisy_chain is caught even with the `chain` rule switched off.

## What this means for the submitted detector

The frozen detector catches all five families because we wrote a rule for each. The LOFO shows how much of that
depends on having imagined the family first:

* **little** for payout_mule and daisy_chain;
* **some** for device_farm, which loses rings, not ranking;
* **ring formation** for identity_reuse;
* **everything** for sleeper_branch.

A ring type nobody has imagined that shares no identifier is the clearest blind spot. The honest picture for
the hidden test set is that a new family will most likely be ranked high only if it shares devices, accounts or
timing in ways the generic rules see.
