# Tests

```bash
python -m unittest discover tests -v      # unit + contract tests (standard library only)
python tools/bfb_checker.py --problem PS-02 --repo . --run
python eval/evaluate.py --data <dir> --entry tools/baseline_run.py   # organisers' baseline, for comparison
```

`tests/fixtures/tiny_applications.csv`: the 3 rings of the organisers' sample (A000xx, labelled in `tiny_labels.csv`)
plus 7 honest rows (H000xx): a family sharing a phone, a repeat borrower, a phone upgrade and a one-off applicant.

Known bugs are kept as `@unittest.expectedFailure` tests so they stay visible until fixed.
