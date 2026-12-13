# PS-02 build plan (deadline: Tue 5 Jan 2027, 11:59:59 pm IST)

## Where we are (13 Dec)

The v0 entry passes the official checker: 97.6/100 on our own 5,000-row test set, under 1 s, standard library only.
**That number shows the entry runs. It does not show the entry will win.** 60% of screening runs on data we
never see, so everything below is about generalising.

## How scoring really works (from the checker source)

* `score = 50 × recall@2%FPR + 25 × ring precision + 25 × ring recall`
* The recall threshold sits at the 98th percentile of **honest** scores. Honest look-alikes (shared phones, CSC
  terminals) are what push that threshold up, so most points come from scoring them low.
* Ring precision counts every distinct `ring_id` we emit, and a cluster only matches a ring at Jaccard ≥ 0.5.
  **Emit a ring_id only for confident clusters, and never merge an honest blob into a ring.**
* Our own test set earns points when it catches out other detectors. Rings with no shared identifier, and honest
  rows that share identifiers, are what will break naive union-find baselines.

## Generalisation strategy

1. **Structure over surface.** Never key on ID formats, name lists or amount grids. Use only relationships:
   who shares what, with how many different people, over how much time.
2. **A foreign-generator gauntlet.** Write 3 or 4 deliberately *different* generators the way other teams might:
   different ring sizes, slower bursts, shared IFSC lists, many honest shared devices, organiser-sample style.
   Tune only on the union of all of them, and report each one separately.
3. **Leave-one-family-out (required by the brief).** Learn the rule weights with a small logistic regression on
   group features, training on 4 families and testing on the 5th. Report the misses honestly in the memo.
4. **Adaptive thresholds.** Compute "unusual" relative to the dataset, e.g. how common shared devices or a given
   IFSC are in this file, so a dataset with 20% shared phones doesn't light up everywhere.
5. **Ring-id discipline.** Split big hard components with an edge-type-aware community step, so one CSC terminal
   can't glue a ring to 30 villagers.

## Timeline

| Dates | Work |
| --- | --- |
| 13-17 Dec | Foreign generators, gauntlet runner, organiser-sample replica. Lock the threat model. |
| 18-24 Dec | Learned weights + LOFO table, adaptive thresholds, component splitting. Latency budget stated. |
| 26 Dec | Q&A: ask about hidden-set size, ring share, whether the schema can change from kit v0.9. |
| 27-30 Dec | Ring view UI (one screen, readable in 30 s by a non-expert, Hindi/English labels). Harden our test set. |
| 31 Dec-3 Jan | Assumptions memo with public base rates, deck, 3-5 min demo video. |
| 4 Jan | Freeze. Clean venv, run the checker, submit the commit hash. A day of buffer. |
| 5-22 Jan | Finale prep: 5-slide deck, live demo plus recorded fallback, Q&A drills. |

## Open items for the team

* Team size and who owns what: generator, detector, ring view, memo/deck.
* Create a **public** GitHub repo (it must be public at the deadline) and push this folder.
* Register on the site if not already done, so we get the Q&A link and the Team ID.
