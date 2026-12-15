# 10. Codebase Walkthrough

## 10.1 The folder map

```
bfb-ps02/
├── run.py                     entry point the organisers run (40 lines)
├── requirements.txt           empty on purpose: standard library only
├── README.md                  how to run, what we built, tools and licences, AI disclosure, team decisions
├── PLAN.md                    the strategy written on day one
├── detector/
│   └── core.py                THE DETECTOR: entity resolution, grouping, rules, scoring (673 lines; frozen)
├── gen/
│   └── generate.py            the synthetic data generator, 14 attack families, 2 honest populations
├── eval/
│   ├── evaluate.py            official metric + per-family table for one dataset
│   ├── run_suite.py           builds the 14 standard datasets (or the 8 post-freeze ones) and scores entries
│   ├── lofo.py                leave-one-family-out held-out test
│   ├── testcases_families.csv which family each ring in testcases/ belongs to
│   └── experiments/           one results write-up (and usually one script) per task
├── tools/
│   ├── bfb_checker.py         the organisers' checker (starter kit v0.9), unchanged
│   ├── baseline_run.py        the organisers' baseline entry, unchanged, for comparison
│   └── ring_view.py           the analyst ring view (one offline HTML page)
├── tests/                     117 unit and contract tests + a tiny fixture + README
├── testcases/                 our submitted test set: applications.csv, labels.csv, README.md
├── models/                    empty (.gitkeep): there is no trained model
├── report/                    memo.pdf, deck.pdf, summary.md and their sources, build_pdfs.sh
└── docs/guide/                this guide: chapters/*.md, figures/*.svg, build_guide.sh, beginner_guide.pdf
```

## 10.2 `detector/core.py`, function by function

This is the file to know best. It reads top to bottom in the same order as the pipeline (section 3).

| Lines | Name | What it does | Task |
| --- | --- | --- | --- |
| 1–23 | docstring, `ER_RULES` | the pipeline summary and the entity-resolution rule in words | v0 |
| 25–48 | `ALIASES`, `skeleton()`, `name_tokens()` | name cleaning and the phonetic skeleton | v0 |
| 50–100 | `orient_names()`, `surname_set()`, `name_of()` | turn names the right way round; count distinct surnames with initials | 10, 12 |
| 103–135 | `edit1()`, `tok_match()`, `same_order_person()`, `same_person()` | when two name words / two names match | v0, 14 |
| 138–151 | `UF` | union-find | v0 |
| 154–178 | `parse_ts()`, `parse_date()`, `dob_keys()` | parsing, and the date-of-birth blocking keys | v0 |
| 181–210 | `FUZZY_WINDOW_DAYS`, `resolve_people()` | entity resolution: a person id for every row | v0, 2 |
| 213–254 | `sigmoid()`, `SCORE_RULES`, `SOFT_RULES`, `W`, `WHY` | every rule, its weight and its plain-English reason | v0, 4, 5, 7, 11 |
| 257–298 | `strangers_on_phone()`, `busy_districts()` | phone-rotation helper; busy-district pre-pass | 5, 12 |
| 301–392 | `group_features()` | computes every hard-group feature (the rules table of section 6.2) | v0 → 11 |
| 395–418 | `soft_features()` | the soft-group features | v0 |
| 421–422 | `logit()` | base + Σ weight × feature | v0 |
| 429–486 | `MERGE_*`, `fragment_profile()`, `fragments_belong_together()`, `merge_flagged_fragments()` | Task 6 fragment merge | 6 |
| 494–529 | `HOUSEHOLD_LINK_*`, `household_cells_linked()`, `link_household_cells()` | Task 8 household-cell linking | 8 |
| 532–580 | `HUB_*`, `LINK_GAP_DAYS`, `hub_identifiers()`, `link_keys()` | Task 13 hubs and link gaps | 13 |
| 583–673 | `detect()` | the whole pipeline, calling everything above | all |

::: {.box .learn}
[How to read core.py in 20 minutes]{.boxtitle}

1. Read the module docstring (lines 1–13) and `SCORE_RULES` (lines 217–241). That is the "what".
2. Read `detect()` (lines 583–673) slowly: it is the "how", in order. Every comment names the task that added it.
3. Read `group_features()` next to the table in section 6.2 of this guide.
4. Only then read the helpers (`resolve_people`, `link_keys`, `merge_flagged_fragments`, ...) one at a time.
:::

## 10.3 The other important files

**`run.py`**: argument parsing (`--input`, `--output`, optional `--explain`), reads the CSV with `utf-8-sig` (so a
byte-order mark from Excel does not break the first column name), calls `detect()`, writes the outputs. Reads nothing
else.

**`gen/generate.py`**: the class `Gen` holds a seeded random generator. Primitives (`device()`, `name()`, `pin()`,
`amount()`, `ts()`, ...) make single fields; `honest()` and `honest_foreign()` make the two honest populations;
`ring()` dispatches to the family recipes (`ring_foreign()`, `ring_household_cells()`, `ring_post_freeze()`, and the
five default families inside `ring()` itself); `write()` sorts by time, renumbers, and writes the three CSV files.

**`eval/evaluate.py`**: runs an entry (`--entry path/to/run.py`, default ours) on a generated folder and prints the
official score plus one line per family (it reuses the organisers' `score_ps02` from the checker).

**`eval/run_suite.py`**: builds the standard datasets into a work folder (reused if present) and prints a table for
one or more entries, then a per-family table pooled over datasets. `--suite postfreeze` uses the 8 post-freeze
datasets instead.

**`eval/lofo.py`**: the held-out test of section 8.6. It reproduces the first half of `detect()` to get the groups,
fits weights by L2-regularised logistic regression, scores the held-out family four ways, and with `--weights` prints
the hand-set and fitted weights side by side. It never edits `detector/core.py`; it swaps weights in memory and puts
them back (a test checks this).

**`tools/ring_view.py`**: runs the frozen detector in-process (or reads `run.py --explain` output) and writes one
self-contained HTML file: per ring, a one-line description, the risk score, the plain-language reasons, a picture
linking each application to the phones, SIMs and accounts it shares inside the ring, and a suggested next step. With
`--labels` and `--families` it also shows the true answer (test data only). Display only: it never changes a score.

**`tools/bfb_checker.py`**: the organisers' checker, unchanged. It checks the package layout, validates our test
cases against the schema, removes the answers, runs `run.py` twice exactly as the evaluation machine will, checks
the output is identical both times, and prints the score on our cases.

## 10.4 The tests

| Test file | What it protects |
| --- | --- |
| `test_run_contract.py` | output format, determinism, row order does not change scores, the organisers' sample rings flagged and honest rows not, the `--explain` file, empty files, bad values, Excel-style BOM and line endings |
| `test_entity_resolution.py` | name matching, DOB keys, the 7-day window (B3), names in either order (Task 14), and B1 as an expected failure |
| `test_generator.py` | both profiles pass validation, are deterministic, reproduce `testcases/` byte for byte, opt-in families behave |
| `test_sim_feature.py` | Task 4 |
| `test_phone_rotation.py` | Task 5 |
| `test_ring_reconstruction.py` | Task 6: merges what it should, never changes scores |
| `test_family_burst.py` | Task 7 |
| `test_household_cells.py` | Task 8 |
| `test_name_formats.py` | Tasks 10 and 12 (orientation, initials Y./W./Z./Q./P.) |
| `test_local_shared_phone.py` | Task 11 |
| `test_busy_district.py` | Task 12 |
| `test_hub_identifiers.py` | Task 13 (and a device farm is still a ring) |
| `test_lofo.py` | the LOFO script puts weights back, switches off empty stages |
| `test_ring_view.py` | one screen per ring, no network, same bytes every time, names escaped |

Many tests were written to **fail on the version before the task** and pass after it, which proves the test really
checks the change (for example, the four Task 13 tests fail on the Task 12 detector).

## 10.5 Commands cheat sheet

Run everything from the repository root. All of these were run on 15 Dec 2026 with the results shown.

| Goal | Command | What you should see |
| --- | --- | --- |
| Score a file | `python run.py --input testcases/applications.csv --output /tmp/scores.csv` | a CSV with `application_id,fraud_score,ring_id` |
| ...with reasons | add `--explain /tmp/reasons.csv` | a 4th column of plain-language reasons |
| Official check | `python tools/bfb_checker.py --problem PS-02 --repo . --run` | `score on these cases: 81.7 / 100 ... PASSED` |
| All tests | `python -m unittest discover tests -v` | `Ran 117 tests ... OK (expected failures=1)` |
| One dataset, per family | `python eval/evaluate.py --data /tmp/tc` | `overall 81.7/100` then one line per family |
| Make a dataset | `python gen/generate.py --out /tmp/d --seed 11 --style 2` | `5000 applications, ... ring members in 40 rings` |
| Foreign dataset | `python gen/generate.py --out /tmp/f --seed 101 --profile foreign` | a foreign-profile dataset |
| The suite | `python eval/run_suite.py` | 14 rows (98.1 ... 92.0) and a per-family table |
| Post-freeze suite | `python eval/run_suite.py --suite postfreeze` | 8 rows (82.3 ... 79.3) |
| Compare two versions | `python eval/run_suite.py --entry before=/path/old/run.py --entry after=run.py` | side-by-side rows |
| Held-out test | `python eval/lofo.py --weights` | the LOFO table and the weights (about 1 minute) |
| Ring view | `python tools/ring_view.py --input testcases/applications.csv --labels testcases/labels.csv --families eval/testcases_families.csv --out ring_view.html` | open `ring_view.html` in any browser |
| Rebuild memo and deck | `sh report/build_pdfs.sh` | needs pandoc and Chromium |
| Rebuild this guide | `sh docs/guide/build_guide.sh` | needs pandoc and Chromium |
| See any old version | `git show 159ed7b:detector/core.py > /tmp/core_task10.py` | the detector as it was after Task 10 |

::: {.box .warn}
[Be careful]{.boxtitle}

Every commit changes the repository's commit hash, and the organisers judge the exact 40-character hash we submit.
Do not commit to the submitted branch casually close to the deadline, and never change `detector/core.py`: it is
frozen at `73a9190`, and every held-out number in this guide depends on that.
:::
