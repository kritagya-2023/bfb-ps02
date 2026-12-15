# How to read this guide

This guide explains our whole PS-02 project from zero. You do not need to know anything about fraud detection,
graphs or machine learning before you start. Every technical word is explained the first time it appears, and again
in the glossary (section 13).

## Three ways to read it

| If you have... | Read | You will be able to... |
| --- | --- | --- |
| 30 minutes | Sections 1, 2, 3, 11 and the "Numbers to remember" table in section 13 | Explain what we built and show one fraud case and one honest case. |
| 2 hours | Add sections 6, 8 and 9 | Explain how the score is computed, what every metric means, and what we miss. |
| A full day | Everything, in order, then the practice questions in section 12 | Answer almost any judge question without help. |

## What the boxes mean

::: {.box .key}
[Key idea]{.boxtitle}

The one thing to remember from a part of the guide.
:::

::: {.box .why}
[Why we did it this way]{.boxtitle}

The reasoning behind a design decision, usually with the alternatives we tried and rejected.
:::

::: {.box .learn}
[What we learned]{.boxtitle}

A lesson from an experiment, often a surprise.
:::

::: {.box .warn}
[Be careful]{.boxtitle}

A limit, a trap, or a number that is easy to misread.
:::

::: {.box .infer}
[Inferred]{.boxtitle}

Something the repository does not say directly. We worked it out from the code or the results, and we say so. Short
inferred statements inside normal text carry the label [INFERRED]{.tag .inferred}.
:::

## Where the facts come from

Everything in this guide comes from the repository itself:

* the code (`detector/core.py`, `gen/generate.py`, `eval/`, `tools/`);
* the task write-ups in `eval/experiments/` (one per task);
* the submitted reports in `report/` (memo, results, assumptions, deck);
* the test descriptions in `tests/README.md`;
* the Git history (one commit per task).

On 15 Dec 2026, while writing this guide, we re-ran the main commands and got the same numbers as the reports:

| Command | Result on 15 Dec 2026 |
| --- | --- |
| `python -m unittest discover tests` | 117 tests, all OK (1 "expected failure", which is a known small bug kept visible on purpose) |
| `python tools/bfb_checker.py --problem PS-02 --repo . --run` | PASSED, score 81.7, deterministic, 0.2 s per run |
| `python eval/run_suite.py` | all 14 datasets match `report/results.md` |
| `python eval/run_suite.py --suite postfreeze` | all 8 datasets match `report/results.md` |
| `python eval/lofo.py --weights` | every cell matches `eval/experiments/lofo_results.md` (took about 1 minute) |

A few facts in this guide were found while writing it, by running the frozen code on our test set. They are marked
[NEW IN THIS GUIDE]{.tag .new} so you know they are not in the submitted reports.

::: {.box .warn}
[Be careful]{.boxtitle}

Names like `strangers_on_phone` or `local_shared_phone` are the exact names used in the code. When you see a word in
`this font`, it is something you can search for in the repository.
:::
