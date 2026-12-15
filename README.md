# kpn_balance · PS-02 One Person, Many Phones

Team ID: TB-067

## How to run

```bash
pip install -r requirements.txt          # nothing to install: standard library only
python run.py --input applications.csv --output scores.csv
python run.py --input applications.csv --output scores.csv --explain reasons.csv   # plain-language reasons per row
```

Check the package exactly as the organisers will:

```bash
python tools/bfb_checker.py --problem PS-02 --repo . --run
```

Regenerate data and evaluate per attack family:

```bash
python gen/generate.py --out /tmp/d --seed 11 --style 2
python eval/evaluate.py --data /tmp/d
python gen/generate.py --out /tmp/f --seed 101 --profile foreign     # different assumptions: generalisation test
python eval/evaluate.py --data /tmp/f
```

Score one or more versions of the detector on the 14 standard datasets (default, foreign, and both with the
household_cells family), with a per-family table, and on the 8 datasets with families designed after the freeze:

```bash
python eval/run_suite.py
python eval/run_suite.py --entry before=/path/to/old/run.py --entry after=run.py
python eval/run_suite.py --suite postfreeze
```

Held-out test (train on all but one attack family, test on the last one; about 80 s):

```bash
python eval/lofo.py --weights
```

Analyst ring view: one offline HTML page, one screen per flagged ring (open it in any browser):

```bash
python tools/ring_view.py --input applications.csv --out ring_view.html
python tools/ring_view.py --input testcases/applications.csv --labels testcases/labels.csv \
    --families eval/testcases_families.csv --out ring_view.html          # also shows the answer for test data
```

Rebuild `report/memo.pdf` and `report/deck.pdf` from their sources (needs pandoc and Chrome/Chromium; documentation only):
`sh report/build_pdfs.sh`.

Run the tests: `python -m unittest discover tests -v` (see `tests/README.md`).

## What we built

* `detector/core.py`: entity resolution (when are two applications the same person), a union-find graph over shared
  device / SIM / payout account / person, a second pass for rings that share no identifier (same branch and pin),
  and an interpretable score. Every rule and its weight is listed in `SCORE_RULES`. A last step gives one ring id to
  flagged fragments of the same ring that union-find keeps apart (active in the same week, same kind of shared
  identifier, same shape); it changes ring ids only, never scores (`eval/experiments/task6_ring_reconstruction_results.md`).
  Households applying together from one phone are discounted (Task 7); several such households that start within a
  day of each other and all ask for the same uncommon amount are scored again as one group (Task 8,
  `eval/experiments/task8_household_cells_results.md`).
  Surnames for these household rules are read with each name turned the right way round using the whole file, so
  "Reddy Deepa" and "C. Ajay" count as Reddy and Choudhury family members (Task 10).
  A phone used by 3+ people with different surnames who all live in one district (same 3-digit pin prefix), each
  applying once with their own SIM and account, is discounted as a household with a married-in member or a local
  helper's phone (Task 11, `eval/experiments/task11_local_shared_phone_results.md`), unless 3 or more such phones
  are active in that district at the same time, which is how a phone-rotation ring with local addresses looks
  (Task 12, `eval/experiments/task12_busy_district_results.md`).
  Identifiers that many unrelated people use steadily over time (a cyber-cafe terminal, a placeholder id) link
  nothing, and an identifier silent for more than three weeks starts afresh, so one shared value cannot glue a ring
  to honest strangers (Task 13, `eval/experiments/task13_hub_identifiers_results.md`).
  Person matching accepts a name written the other way round ("Yadav Ramesh", "Y. Ramesh") when the DOB matches
  (Task 14, `eval/experiments/task14_name_order_results.md`). **The detector is frozen at commit `73a9190`** (14 Dec 2026); later commits change only the generator, evaluation,
tools and documents.
* `gen/generate.py`: the synthetic generator. Profile `default` has honest look-alikes plus five attack families;
  profile `foreign` makes data under deliberately different assumptions, to measure how well the detector
  generalises (results in `eval/experiments/foreign_profile_results.md`).
  `--add-families household_cells` adds rings disguised as several households, plus honest look-alike families,
  to either profile (`eval/experiments/task9_household_family_results.md`). Three families designed after the
  freeze from public Indian fraud reports (`id_pack_mules`, `kyc_rental_agent`, `sim_swap_takeover`) can be added
  the same way (`eval/experiments/postfreeze_families_results.md`). Every assumption and its public source:
  `report/assumptions.md`.
* `testcases/`: our submitted test set, the five default families plus the three post-freeze families (command in
  `testcases/README.md`).
* `tools/ring_view.py`: the analyst ring view.
* `eval/evaluate.py`: official metric plus a per-family table; `eval/run_suite.py` runs it over the standard
  datasets; `eval/lofo.py` is the leave-one-family-out held-out test (`eval/experiments/lofo_results.md`).
* `report/`: `memo.pdf` (memo, results per attack family, assumptions with sources; built from `memo.md`,
  `results.md`, `assumptions.md`), `deck.pdf`, `summary.md`.

## Data, models and tools used

All data is synthetic, generated by `gen/generate.py`. No personal or customer data of any kind, no public dataset
copied in, and no pretrained models. Public reports and regulations informed the generator's assumptions; each one
is linked in `report/assumptions.md`.

| What | Used for | Link | Licence |
| --- | --- | --- | --- |
| Python 3.11 standard library | everything in `run.py`, `gen/`, `eval/`, `tools/` | https://www.python.org | PSF License |
| Organisers' checker and baseline (starter kit v0.9) | `tools/bfb_checker.py`, `tools/baseline_run.py`, unchanged, for testing only | https://buildforbillions.truebalance.net | starter-kit terms |
| Claude Code (Anthropic, Claude Opus 5.5) | AI coding assistant (see below) | https://claude.com/claude-code | Anthropic commercial terms |
| pandoc | building `report/memo.pdf` only | https://pandoc.org | GPL-2.0-or-later |
| Chromium | printing `report/memo.pdf` and `report/deck.pdf` only | https://www.chromium.org | BSD-3-Clause |

## AI disclosure and team contributions

The hackathon allows AI tools as tools, provided we can explain every part of the entry and say which tools we
used. In full:

* **AI tool used:** Claude (Anthropic, model Claude Opus 5.5), through Claude Code.
* **What Claude did:** wrote the code, tests and documentation in this repository, ran the tests and experiments,
  and drafted each task's design proposal and report.
* **What the team did:** chose the problem statement; set the development process (one task at a time: propose,
  implement, test, explain, report, then wait for approval); reviewed and approved or changed every proposal before
  any code was written; made the design decisions recorded below; and re-ran the tests independently on our own
  machines after every task.
* **Design decisions made by the team** (examples):
  * Task 2: accepted the B3 fix only "subject to regression testing"; asked for the B2 cluster-merge rule to be
    evaluated for false merges first, and rejected it after the evaluation showed it does not generalise.
  * Task 3: decided to integrate new data scenarios into the single existing generator rather than a separate one.
  * Task 6: asked for at least two ring-reconstruction approaches to be compared experimentally before any code, then
    chose approach B restricted to already-flagged fragments, with all fraud scores left unchanged.
  * Task 7: asked for the honest-family false positives to be fixed with the fraud-ring evasion cost measured
    alongside, before and after.
  * Task 8: asked for rings disguised as several households to be linked through coordination signals, evaluated
    against the untuned honest families as well as the hard honest rows.
  * Task 9-10: asked for the household attack to become a generator family and part of the evaluation suite, and for
    the foreign name-format problem it exposed to be fixed and validated on both profiles.
  * Task 11: let Claude choose the next improvement, on condition that it is evaluated on existing and new
    scenarios, with before/after results and without significant regressions elsewhere.
  * Task 12: asked for the one-district rotation trade-off of Task 11 to be investigated before approving it, chose
    the busy-district guard over the household-only alternative, and asked for the surname-initial fix with it.
  * Task 13: asked for the most important remaining weakness to be found and fixed, compared against the current
    baseline on existing and stress-test scenarios.
  * Task 14: approved the name-order fix after the final review, and decided to freeze the detector after it and move
    to submission preparation.
  * Submission preparation: required the held-out family to be genuinely excluded from tuning in the
    leave-one-family-out test; approved 2-3 realistic new attack families to strengthen our test set; decided to
    finish the deliverables before exploring a fix for the missed local-recruiter rings, with any detector change
    brought to the team first.

| Team member |
| --- |
| Pratyush Kumar |
| Kritagya |
| Kshitiz Kumar Rai |

The commit history records which task each change belongs to; each task's proposal and report are kept in the
team's project notes.
