# 2. Project Overview

## 2.1 What we built, in one paragraph

We built a **fraud-ring detector** for instant-loan sign-ups. It decides when two applications are the same person
(even with misspelt Indian names and small date-of-birth mistakes), links applications that share a phone, SIM, bank
account or person into groups, and scores each group with about 20 written rules. Some rules add evidence of a ring;
others subtract when there is an honest explanation (a family, a joint account, a village service centre). Around
the detector we built a **data generator** with 14 attack families, an **evaluation system** with two held-out tests,
and an **analyst ring view** that explains every flagged ring on one screen.

## 2.2 The four main parts

| Part | File(s) | What it does | Why we need it |
| --- | --- | --- | --- |
| **Detector** | `run.py`, `detector/core.py` | Reads applications, writes a score and ring id for each | This is what the organisers run and score |
| **Generator** | `gen/generate.py` | Makes realistic fake data: honest applicants, honest look-alikes and 14 kinds of fraud ring | There is no public labelled data; we need data to build and test on, and the brief asks for it |
| **Evaluation** | `eval/evaluate.py`, `eval/run_suite.py`, `eval/lofo.py`, `tools/bfb_checker.py` | Scores any version of the detector with the official metric, per attack family, on many datasets | So every change is measured, before and after |
| **Ring view** | `tools/ring_view.py` | Writes one offline web page with one screen per flagged ring | The brief asks for it, and judges check that a non-expert can read it in 30 seconds |

Plus the **reports** in `report/` (memo, per-family results, assumptions with public sources, a 6-slide deck and a
150-word summary) and the **test set** in `testcases/` (5,000 applications, 40 rings in 8 families).

![The whole system. The detector is the only part the organisers run; everything else exists to build, test and explain it.](figures/fig_system.svg){width=100%}

## 2.3 Key facts

| Fact | Value | Where it comes from |
| --- | --- | --- |
| Language and libraries | Python 3.11, **standard library only** (no pip packages, no models) | `requirements.txt`, README |
| Deterministic? | Yes: the same input always gives byte-identical output | Checker runs it twice and compares |
| Speed | 0.2–0.3 s for 5,000 applications; 23.4 s for 100,000 | Checker output; `report/results.md` |
| Detector frozen at | commit `73a9190`, 14 Dec 2026 (end of Task 14) | README |
| Score on our submitted test set | **81.7** / 100 (organisers' baseline: 17.9) | Checker, re-run 15 Dec |
| Score on our main generated datasets | 98.1–99.7 (default population), 90.6–94.2 (foreign population) | `eval/run_suite.py` |
| Tests | 117 unit and contract tests | `tests/` |
| Number of rules | 21 hard-group rules (plus the base) and 5 soft-group rules (plus a base) | `SCORE_RULES`, `SOFT_RULES` in `detector/core.py` |

## 2.4 Our design philosophy

These ideas, mostly written in `PLAN.md` on day one, shaped every later decision.

1. **Structure over surface.** We never key on things like the format of an id, a list of names, or a set of loan
   amounts, because another team's data will look different. We only use *relationships*: who shares what, with how
   many different people, over how much time.
2. **Every rule is written down and readable.** The detector is a list of named rules with weights, not a black box.
   Every flagged ring comes with plain-English reasons. This helps the analyst, the judges, and us when debugging.
3. **Honest look-alikes are first-class citizens.** For every kind of fraud sharing, we asked "what honest behaviour
   looks like this?" and wrote a rule that lowers the score for it (and then measured what that discount costs us).
4. **Ring-id discipline.** Only give a ring id to groups we are confident about, and never glue an honest crowd onto
   a ring, because ring precision counts every ring id we emit.
5. **Measure everything, before and after.** Each change was tested on many datasets, on "probes" (small
   hand-made scenarios), and against rejected alternatives. Results are written up in `eval/experiments/`.
6. **Be honest about what we miss.** The held-out tests and the "what we miss" lists are part of the deliverable,
   and judges score their honesty.

::: {.box .why}
[Why rules and not machine learning?]{.boxtitle}

We had no real labelled data, only data we generated ourselves. A machine-learning model trained on our own
generator would mostly learn our generator's habits, and might fail on the hidden data. Hand-written rules with
readable weights are easier to reason about, easier to explain to judges and analysts, and each rule can be tested
alone. We *did* use machine learning (logistic regression) in one place: the leave-one-family-out test (section 8.6),
to fit weights without one family and see what is lost. The submitted detector keeps the hand-set weights (memo,
section 7).
:::

## 2.5 How we worked

We built the project in **14 numbered tasks**, one at a time, plus a submission-preparation phase. Each task
followed the same five phases set by the team:

| Phase | What happens |
| --- | --- |
| A. Propose | Objective, files to change, plan, risks. **Stop and wait for the team's approval.** |
| B. Implement | Only the approved change; nothing unrelated. |
| C. Test | Run the code, write unit tests, test edge cases, run all earlier tests again (regression tests). |
| D. Explain | What was built, how it works, why this approach, limitations. |
| E. Report and stop | Files changed, test results, bugs found, next suggested task. Wait for approval. |

The code, tests, experiments and documents were written with **Claude Code** (Anthropic, model Claude Opus 5.5). The
team chose the problem, set this process, reviewed and approved or changed every proposal, made the design decisions
listed in the README (for example, rejecting the Task 2 merge rule, asking for two approaches to be compared in
Task 6, choosing the busy-district guard in Task 12, and deciding to freeze the detector after Task 14), and re-ran
the tests on their own machines. This is declared in the README and the memo, as the hackathon rules require.

## 2.6 The journey in one picture

![From the first draft to the frozen detector. Each box is one commit in the Git history.](figures/fig_timeline.svg){width=100%}

Section 5 tells this story task by task.
