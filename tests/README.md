# Tests

```bash
python -m unittest discover tests -v      # unit + contract tests (standard library only)
python tools/bfb_checker.py --problem PS-02 --repo . --run
python eval/evaluate.py --data <dir> --entry tools/baseline_run.py   # organisers' baseline, for comparison
```

`tests/fixtures/tiny_applications.csv`: the 3 rings of the organisers' sample (A000xx, labelled in `tiny_labels.csv`)
plus 7 honest rows (H000xx): a family sharing a phone, a repeat borrower, a phone upgrade and a one-off applicant.

Known bugs are kept as `@unittest.expectedFailure` tests so they stay visible until fixed.

## Known bugs (open)

* **B1** `skeleton()` rewrites w→v before its ow→au rule (expected-failure test). Low impact: the one-edit fallback still matches.
* **B2** a payout-mule ring paying into two accounts is reported as two clusters. Not fixed on purpose: the merge rules
  tried in `eval/experiments/b2_merge_experiment.py` help on our own generator but cause many false merges when
  branch codes are concentrated (see the Task 2 report).

## Fixed

* **B3** (Task 2) fuzzy same-person matches (spelling variant or DOB ±1 day) now only link applications made within
  7 days of each other; exact name+DOB matches still link at any distance.

## Generator tests

`tests/test_generator.py` checks that both profiles pass the organisers' validation, are deterministic, that the
foreign profile produces all five of its families, and that the default profile still reproduces the committed
`testcases/` byte for byte.

`tests/test_sim_feature.py` (Task 4): three strangers on one SIM in a burst are flagged; a household sharing a number
weeks apart, a recycled number months apart, and one person reusing their own SIM are not.

`tests/test_phone_rotation.py` (Task 5): a pool of two phones rotated among six strangers is flagged; two strangers
in one week raise the score but are not a ring; a family, a second-hand phone weeks apart and a web terminal do not
trigger the rule.
