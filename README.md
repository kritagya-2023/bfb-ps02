<div align="center">

# kpn_balance · One Person, Many Phones

**A fraud-ring detector for instant-loan sign-ups that explains itself.**<br>
Problem statement PS-02 · True Balance Build for Billions AI Hackathon · Team ID **TB-067**

![Python 3.11](https://img.shields.io/badge/python-3.11-3776ab?logo=python&logoColor=white)
![Dependencies: none](https://img.shields.io/badge/dependencies-none%20(standard%20library)-2ea44f)
![CPU only](https://img.shields.io/badge/runs%20on-CPU%20only-555)
![5,000 applications in 0.3 s](https://img.shields.io/badge/5%2C000%20applications-0.3%20s-1f5fbf)
![Detector frozen at 73a9190](https://img.shields.io/badge/detector-frozen%20at%2073a9190-b3261e)

**[Try the live demo](https://ps02-one-person-many-phones.onrender.com/)**: click *Use our test data*, *Go to Detect*, then *Run detector*.<br>
It is on a free server, so the first load can take about a minute.

<img src="docs/anim/ring_forming.svg" width="100%" alt="Animation of a real ring from our test set: six applications by six different people appear in time order, three shared phones, two shared SIMs and two shared bank accounts link them in a chain, and the detector flags them as one ring with risk 99%.">

</div>

Fraud rings apply for many small loans under many identities, from a few phones, SIMs and bank accounts. This
detector reads a CSV of loan applications and, for each one, outputs a fraud score and a ring id. It decides when two
applications are really the same person (fuzzy Indian names, date of birth), links applications that share a phone,
SIM or payout account, and scores each linked group with written rules that give plain-language reasons. Honest
sharing, such as families on one phone or village service-centre terminals, is discounted. An offline ring view shows
an analyst each flagged ring in 30 seconds.

**Contents:** [Highlights](#highlights) · [How it works](#how-it-works) · [Results](#results) ·
[How to run](#how-to-run) · [Repository layout](#repository-layout) · [Data, models and tools](#data-models-and-tools-used) ·
[AI disclosure and team](#ai-disclosure-and-team-contributions)

## Highlights

| | |
| --- | --- |
| **Explainable** | Every rule and weight is written in `SCORE_RULES`; each flagged application comes with plain-language reasons. |
| **Careful with honest people** | Families, households, joint accounts, village web terminals and hub identifiers are discounted, not flagged. |
| **Light** | Python standard library only, CPU only, deterministic: 5,000 applications in 0.3 s, 100,000 in 23 s. |
| **Tested honestly** | 14 attack families, a held-out test that leaves each family out, and 3 families designed after the freeze, misses included. |
| **Analyst ready** | One offline HTML page with one screen per flagged ring: who, what they share, why, and the next step. |

## How it works

<img src="docs/anim/pipeline.svg" width="100%" alt="Animated diagram of the five stages, with real counts on our test set: 5,000 applications, entity resolution to distinct people, union-find into linked groups, scoring with 21 written rules, and the flagged rings.">

1. **Entity resolution** (`detector/core.py`): decides when two applications are the same person, using phonetic
   surnames, name variants, initials and date of birth (rules in `ER_RULES`).
2. **Link graph:** a union-find graph over shared device, SIM, payout account and person.
3. **Scoring:** an interpretable score per group from the weighted rules in `SCORE_RULES`, with discounts for honest
   sharing, plus a second pass for rings that share no identifier (same branch and pin).
4. **Rings:** flagged fragments of one ring get one ring id; the ring view (`tools/ring_view.py`) shows each ring.

<details>
<summary><b>Detector details, task by task</b> (what each rule handles and where its experiment is)</summary>

<br>

* `detector/core.py`: entity resolution (when are two applications the same person), a union-find graph over shared
  device / SIM / payout account / person, a second pass for rings that share no identifier (same branch and pin),
  and an interpretable score. Every rule and its weight is listed in `SCORE_RULES`. A last step gives one ring id to
  flagged fragments of the same ring that union-find keeps apart (active in the same week, same kind of shared
  identifier, same shape); it changes ring ids only, never scores (`eval/experiments/task6_ring_reconstruction_results.md`).
* Households applying together from one phone are discounted (Task 7); several such households that start within a
  day of each other and all ask for the same uncommon amount are scored again as one group (Task 8,
  `eval/experiments/task8_household_cells_results.md`).
* Surnames for these household rules are read with each name turned the right way round using the whole file, so
  "Reddy Deepa" and "C. Ajay" count as Reddy and Choudhury family members (Task 10).
* A phone used by 3+ people with different surnames who all live in one district (same 3-digit pin prefix), each
  applying once with their own SIM and account, is discounted as a household with a married-in member or a local
  helper's phone (Task 11, `eval/experiments/task11_local_shared_phone_results.md`), unless 3 or more such phones
  are active in that district at the same time, which is how a phone-rotation ring with local addresses looks
  (Task 12, `eval/experiments/task12_busy_district_results.md`).
* Identifiers that many unrelated people use steadily over time (a cyber-cafe terminal, a placeholder id) link
  nothing, and an identifier silent for more than three weeks starts afresh, so one shared value cannot glue a ring
  to honest strangers (Task 13, `eval/experiments/task13_hub_identifiers_results.md`).
* Person matching accepts a name written the other way round ("Yadav Ramesh", "Y. Ramesh") when the DOB matches
  (Task 14, `eval/experiments/task14_name_order_results.md`).

</details>

> [!NOTE]
> **The detector is frozen at commit `73a9190`** (14 Dec 2026); later commits change only the generator, evaluation,
> tools and documents.

## Results

> [!IMPORTANT]
> **These are our own evaluations, not official hackathon results.** We measured them on synthetic data we generated
> ourselves, using the organisers' checker and scoring formula. Official results are computed by the organisers on
> their own data and are not reported here.

<img src="docs/anim/scores.svg" width="100%" alt="Bar chart of our own evaluation on our test set: our detector scores 81.7 out of 100 against 17.9 for the organisers' baseline. Five attack families are fully caught; of the three families designed after the freeze, sim_swap_takeover is caught, id_pack_mules is ranked high but not grouped (ring recall 0.00), and kyc_rental_agent is mostly missed (recall 0.10).">

| Our evaluation | Data | Score (0-100) |
| --- | --- | --- |
| Submitted test set (`testcases/`) | 5,000 rows, 40 rings, 8 families (3 designed after the freeze) | **81.7** (organisers' baseline: 17.9) |
| Families the detector was built on | 14 generated datasets, default and foreign honest populations | 87.4-99.7 |
| Families designed after the freeze | 8 generated datasets | 73.3-85.1 |

**What we miss:** rings that share nothing but attributes if never imagined, a local recruiter applying for
villagers (`kyc_rental_agent`), and rings linked only by slowly rotated payout accounts (`id_pack_mules`), which are
ranked high but split into fragments. Every table, the held-out tests and the latency figures are in
[`report/results.md`](report/results.md); the memo is [`report/memo.pdf`](report/memo.pdf) and the deck
[`report/deck.pdf`](report/deck.pdf).

## How to run

```bash
pip install -r requirements.txt          # nothing to install: standard library only
python run.py --input applications.csv --output scores.csv
python run.py --input applications.csv --output scores.csv --explain reasons.csv   # plain-language reasons per row
```

Or use the analyst app, a page in your browser that runs on your own computer (standard library only, no
internet needed, nothing leaves the laptop):

```bash
python app.py                            # opens http://127.0.0.1:8000: Load → Detect → Explore → Evaluate
```

It calls the same detector as `run.py` and adds no fraud logic of its own: load a CSV (or click "Use our test
data"), run the detector, browse the rings or look up one application, and score the run against an answer key.
The page opens in a dark "night" look; the button at the top right switches to a light one and remembers the choice.
`run.py` is unchanged and is still the entry point the organisers score.

The same app is live at <https://ps02-one-person-many-phones.onrender.com/> and opens on any phone or laptop
(`python app.py --public`, one session per visitor, smaller upload limits). To put your own copy on Render's free
plan, see [`docs/DEPLOY.md`](docs/DEPLOY.md).

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kritagya-2023/bfb-ps02)

Check the package exactly as the organisers will:

```bash
python tools/bfb_checker.py --problem PS-02 --repo . --run
```

<details open>
<summary><b>Evaluate, explore and rebuild</b></summary>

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

Rebuild the README animations in `docs/anim/` from the test set (standard library only; `--check` reports if they are
out of date): `python tools/make_readme_anims.py`.

Run the tests: `python -m unittest discover tests -v` (see `tests/README.md`).

</details>

## Repository layout

| Path | What it is |
| --- | --- |
| `run.py` | Entry point: scores a CSV of applications, optionally with reasons (`--explain`). |
| `app.py` | Local analyst app in the browser (load, detect, explore rings and look up an application, evaluate) over the same detector. `--public` runs it as an online demo. |
| `render.yaml`, `docs/DEPLOY.md` | The optional free online demo of `app.py` on Render, and how to set it up. |
| `detector/core.py` | The frozen detector: entity resolution, union-find linking, scoring rules, ring ids. |
| `gen/generate.py` | The synthetic generator. Profile `default` has honest look-alikes plus five attack families; profile `foreign` makes data under deliberately different assumptions, to measure how well the detector generalises (`eval/experiments/foreign_profile_results.md`). `--add-families household_cells` adds rings disguised as several households, plus honest look-alike families, to either profile (`eval/experiments/task9_household_family_results.md`). Three families designed after the freeze from public Indian fraud reports (`id_pack_mules`, `kyc_rental_agent`, `sim_swap_takeover`) can be added the same way (`eval/experiments/postfreeze_families_results.md`). Every assumption and its public source: `report/assumptions.md`. |
| `testcases/` | Our submitted test set: the five default families plus the three post-freeze families (command in `testcases/README.md`). |
| `tools/ring_view.py` | The analyst ring view. |
| `tools/make_readme_anims.py` | Builds the README animations in `docs/anim/` from the test set and the frozen detector. |
| `eval/` | `evaluate.py`: official metric plus a per-family table; `run_suite.py` runs it over the standard datasets; `lofo.py` is the leave-one-family-out held-out test (`eval/experiments/lofo_results.md`). |
| `report/` | `memo.pdf` (memo, results per attack family, assumptions with sources; built from `memo.md`, `results.md`, `assumptions.md`), `deck.pdf`, `summary.md`. |
| `tests/` | Unit and contract tests, standard library only (`tests/README.md`). |

## Data, models and tools used

All data is synthetic, generated by `gen/generate.py`. No personal or customer data of any kind, no public dataset
copied in, and no pretrained models. Public reports and regulations informed the generator's assumptions; each one
is linked in `report/assumptions.md`.

| What | Used for | Link | Licence |
| --- | --- | --- | --- |
| Python 3.11 standard library | everything in `run.py`, `gen/`, `eval/`, `tools/` | https://www.python.org | PSF License |
| Organisers' checker and baseline (starter kit v0.9) | `tools/bfb_checker.py`, `tools/baseline_run.py`, unchanged, for testing only | https://buildforbillions.truebalance.net | starter-kit terms |
| Claude Code (Anthropic, Claude Opus 5.5) | AI coding assistant (see below) | https://claude.com/claude-code | Anthropic commercial terms |
| Render (free web service) | hosting the optional online demo of `app.py`, and its Deploy button image, only | https://render.com | Render terms of service |
| pandoc | building `report/memo.pdf` only | https://pandoc.org | GPL-2.0-or-later |
| Chromium | printing `report/memo.pdf` and `report/deck.pdf` only | https://www.chromium.org | BSD-3-Clause |
| shields.io | the static badges at the top of this README only | https://shields.io | CC0-1.0 |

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
| Pratyush |
| Kritagya |
| Kshitiz Kumar Rai |

The commit history records which task each change belongs to; each task's proposal and report are kept in the
team's project notes.
