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
* **B2** a payout-mule ring paying into two accounts is reported as two clusters. The branch-code merge tried in
  `eval/experiments/b2_merge_experiment.py` was rejected (false merges when branch codes are concentrated). Task 6
  now merges such fragments when both are already flagged and active in the same week with the same shape; fragments
  that are weak, or spread over more than 7 days, are still reported apart. Two rings of the same family running in
  the same week can be merged by mistake (4 of 64 merges in the Task 6 evaluation).

## Fixed

* **B3** (Task 2) fuzzy same-person matches (spelling variant or DOB ±1 day) now only link applications made within
  7 days of each other; exact name+DOB matches still link at any distance.

## Generator tests

`tests/test_generator.py` checks that both profiles pass the organisers' validation, are deterministic, that the
foreign profile produces all five of its families, and that the default profile still reproduces the committed
`testcases/` byte for byte. Task 9 adds: the foreign profile's output is pinned by its sha1; datasets with the opt-in
`household_cells` family pass validation, are deterministic, have 2-4 cells of 3-4 people (one phone, surname and
pin, own SIMs and accounts), and contain honest look-alike families only when the family is requested.

`tests/test_sim_feature.py` (Task 4): three strangers on one SIM in a burst are flagged; a household sharing a number
weeks apart, a recycled number months apart, and one person reusing their own SIM are not.

`tests/test_phone_rotation.py` (Task 5): a pool of two phones rotated among six strangers is flagged; two strangers
in one week raise the score but are not a ring; a family, a second-hand phone weeks apart and a web terminal do not
trigger the rule.

`tests/test_ring_reconstruction.py` (Task 6): three co-timed mule fragments of the same shape get one ring id; fraud
scores and reasons are identical with and without the merge, and no application gains or loses a ring id; fragments
in different weeks, at a different amount level, of a different size, linked by a different identifier, or below
0.5 are not merged.

`tests/test_family_burst.py` (Task 7): a family of 3 or 4 (one surname, one pin, own accounts) applying from one phone
within two days gets no ring id; five people, a shared account, a shared SIM, different pin codes, different
surnames, or a member applying twice still do.

`tests/test_household_cells.py` (Task 8): three household cells that start within hours of each other and ask for
nearly the same uncommon amount become one ring scored >= 0.5; one household alone, households with spread amounts,
households days apart, and households matching an amount that everyone in the file asks for are not linked.

`tests/test_name_formats.py` (Task 10): names are turned round using the whole file ("Reddy Deepa", "C. Ajay",
"R. Kumar"), names written "First Last" are unchanged, a surname initial joins the matching surname, a household in
mixed name formats is not a ring, and strangers in mixed formats are still flagged.

`tests/test_local_shared_phone.py` (Task 11): three or more people with different surnames on one phone who all live
in one district, each with their own SIM and account, get no ring id (a local helper's phone, or a household with a
married-in member); strangers from different districts, a shared account or a shared SIM are still rings. Three
older tests now give their strangers addresses in different districts, since strangers from one district are no
longer a ring on their own.

`tests/test_busy_district.py` (Task 12): three local stranger phones active in one district at the same time are
flagged; two at once, three in different weeks, or three in different districts keep the Task 11 discount; and a
household with a member written "Ramesh Y." does not count as a stranger phone (surname-initial fix).
`tests/test_name_formats.py` also checks that "Y.", "W.", "Z.", "Q." and "P." join Yadav, Wani, Zaidi, Qureshi and
Phukan.

`tests/test_hub_identifiers.py` (Task 13): a public web terminal or a placeholder SIM shared by many people over weeks
does not glue a ring to them, a phone reused by family weeks later does not join the ring, blank ids link nothing,
and a device farm (many people on one handset in a day) is still one ring.

`tests/test_entity_resolution.py` also covers Task 14: "Yadav Ramesh", "Y. Ramesh" and "Ramesh Kumar Yadav" are the
same person as "Ramesh Yadav" when the DOB matches, while turned-round family members, or the same name with
another DOB, are different people.

`tests/test_lofo.py` (submission preparation): the leave-one-family-out script puts the hand-set weights back after
every run, switches a stage off when its training data has no ring member, and gives a rule never seen in training
no weight.

`tests/test_generator.py` also checks that the three post-freeze families (id_pack_mules, kyc_rental_agent,
sim_swap_takeover) pass the checker's validation in both honest populations and have their documented shape, that
`testcases/` is exactly what its README command produces, and that the old seed-7 default test set is unchanged.

`tests/test_ring_view.py` (submission preparation): the analyst ring view gives every flagged ring its own screen,
fetches nothing from the network, writes the same bytes for the same input, and escapes names.

`tests/test_readme_anims.py` (README animations): the three SVGs in `docs/anim/` are valid, have no scripts or
external links, are under 60 KB, are rebuilt byte for byte by `tools/make_readme_anims.py`, and show what the frozen
detector does on `testcases/`: the hero ring is a real flagged ring that matches one labelled ring exactly, the
pipeline counts match the detector, and the scores match an independent run of `eval/evaluate.py`.

`tests/test_app.py` (analyst app): the app's scores, ring ids and reasons are exactly `run.py --explain`'s on the
fixture and the test set, and its score is exactly `eval/evaluate.py`'s (81.7, with the same per-family table); bad
files (empty, not UTF-8, missing columns, repeated or blank ids, non-numeric amounts, broken quoting, too many rows or
bytes) are refused with a readable message and keep the data already loaded; an answer key must match the loaded
applications; steps out of order are refused; the honest Nayak family (A00024) is found with its two relatives and no
ring; the Detect screen's picture has one square per application in time order (or groups of applications in a big
file) without losing a ring member; each ring card says exactly what the ring view says about that ring, in the same
order; the night and light looks define every colour the page uses, the embedded ring view gets the same link
colours as the page's own charts and otherwise stays byte for byte the page `tools/ring_view.py` writes; the wording
has no implementation details, its test set numbers and file columns are the real ones, and the picture on the Load
screen is a real flagged ring (G00483); and the real
server on 127.0.0.1 serves a page that loads nothing from the network and never writes file contents as HTML, answers
413 to an oversize upload, 404 to unknown paths and 403 to requests for another host name. In hosted mode (`--public`), each
visitor gets their own session from a random cookie and cannot see or change another's; the test set is scored once
and shared, with exactly the same results as scoring it alone; the store keeps at most 15 visitors and forgets idle
ones; uploads are limited to 2 MB and 10,000 rows; any host name is answered; `/healthz` answers without making a
session; and `python app.py --public` starts on the port in `$PORT`.
