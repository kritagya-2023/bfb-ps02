#!/usr/bin/env python3
"""Leave-one-family-out (LOFO) held-out test, as the PS-02 brief asks: train on all but one attack family, test on
the last one, and report what we miss.

    python eval/lofo.py                     # prints the tables; writes nothing into the repo
    python eval/lofo.py --work /tmp/lofo    # keep the generated datasets for inspection

Why this needs care. The submitted detector (detector/core.py, frozen at commit 73a9190) does not train: its rule
weights were set by hand while all five default families were in view. Re-running it on one family is therefore NOT
a held-out test. This script instead keeps the detector's code (grouping, entity resolution, feature definitions,
every later stage) and replaces only the hand-set weights with weights fitted on data that never contains the
held-out family. It never edits detector/core.py: the weights are swapped in memory for one call and put back.

Four ways of scoring each held-out family, on the same unseen test datasets:
  frozen      the submitted detector, hand-set weights. It saw every family, so this is NOT held out (reference).
  fit-all     weights fitted on all 5 families (in-sample reference for the fitting method itself).
  lofo        weights fitted on the other 4 families only. The held-out family is absent from every training row,
              so a rule that only that family triggers gets no weight from the data (L2 keeps it at 0).
  lofo-strict lofo, and also with the rules that describe the held-out family's own pattern switched off, i.e. the
              detector as it would look if we had never imagined that family (SIGNATURE below). For sleeper_branch
              this switches off the whole soft (branch + pin) stage, which exists only because of that family.

What still leaks, stated plainly: entity resolution, the union-find grouping, the honest look-alike rules, and the
generic rules (burst_people, rapid_fire, high_amount, scattered_pins) were written with all families in mind, and
SIGNATURE is our own judgement of which rules each family motivated.

The fit: logistic regression, one row per application in a group, Gaussian prior of standard deviation 2 on every
rule weight (L2 = 1/4 on the summed log-loss; the hand-set weights lie within about +-3), bias not penalised. A
stage whose training data has no ring member is switched off. History, for honesty: a first run penalised the
weights 100x per application more strongly (0.01 on the mean log-loss); its in-sample reference (fit-all) already
lost identity_reuse rings, and the soft stage had no honest training rows at all because default-profile branches
are almost never shared. We then changed the penalty once and added the foreign-profile honest population (a small
pool of branches, so honest branch + pin groups exist). Both changes were decided from training data only; the
held-out columns of that first run were all-but-identical in recall and are not used anywhere.

Data, from our own generator (all five default attack families are supported in both honest populations):
  training  seeds 6001-6004 (default profile) and 6101-6104 (foreign profile), the four training families only
  test      seeds 7001-7004 (default profile) and 7101-7104 (foreign profile), all five families
8 rings per family, id styles 1-3 rotating. No test seed is used for training and no seed here is used elsewhere.
"""
import argparse
import csv
import math
import os
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from detector import core  # noqa: E402
from evaluate import family_table  # noqa: E402

GEN = os.path.join(ROOT, 'gen', 'generate.py')
FAMILIES = ['payout_mule', 'device_farm', 'daisy_chain', 'identity_reuse', 'sleeper_branch']
TRAIN_SEEDS = [(s, 'default') for s in (6001, 6002, 6003, 6004)] + [(s, 'foreign') for s in (6101, 6102, 6103, 6104)]
TEST_SEEDS = [(s, 'default') for s in (7001, 7002, 7003, 7004)] + [(s, 'foreign') for s in (7101, 7102, 7103, 7104)]
L2 = 0.25          # Gaussian prior, standard deviation 2, on each rule weight (summed log-loss)
HARD = [k for k, _, _ in core.SCORE_RULES if k != 'base']
SOFT = [k for k, _, _ in core.SOFT_RULES if k != 'soft_base']
# rules that describe a family's own pattern (our judgement; see the module docstring)
SIGNATURE = {
    'payout_mule': ['acct_multi_people', 'acct_extra_people'],
    'device_farm': ['device_multi_people'],
    'daisy_chain': ['chain'],
    'identity_reuse': ['person_multi_kit', 'person_many_accts', 'person_burst', 'name_variants'],
    'sleeper_branch': SOFT,
}


def read(p):
    with open(p, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def dataset(work, seed_profile, families):
    seed, profile = seed_profile
    name = '%s%d_%s' % (profile[0], seed, '+'.join(sorted(families)))
    out = os.path.join(work, name)
    if not os.path.exists(os.path.join(out, 'families.csv')):
        subprocess.run([sys.executable, GEN, '--out', out, '--seed', str(seed), '--style', str(seed % 3 + 1),
                        '--profile', profile, '--families', ','.join(families), '--rings-per-family', '8'],
                       check=True, capture_output=True)
    rows = read(os.path.join(out, 'applications.csv'))
    rings = defaultdict(set)
    for r in read(os.path.join(out, 'labels.csv')):
        rings[r['ring_id']].add(r['application_id'])
    fams = {r['ring_id']: r['family'] for r in read(os.path.join(out, 'families.csv'))}
    return rows, dict(rings), fams


# ---------------------------------------------------------------- the detector's groups, exactly as detect() makes them
def prepare(rows):
    """The first half of core.detect(): normalised rows, people, times and hard groups (no weights involved)."""
    rows = [dict(r) for r in rows]
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            r[k] = (r.get(k) or '').strip().lower()
    for r, t in zip(rows, core.orient_names(rows)):
        r['_name_tok'] = t
    person = core.resolve_people(rows)
    ts = [core.parse_ts(r['ts']) for r in rows]
    amts = sorted(float(r['amount'] or 0) for r in rows)
    amt_q90 = amts[int(0.9 * (len(rows) - 1))] if amts else 0
    uf = core.UF(len(rows))
    first_row = {}
    for i, key in core.link_keys(rows, person, ts):
        if key in first_row:
            uf.union(i, first_row[key])
        else:
            first_row[key] = i
    comps = defaultdict(list)
    for i in range(len(rows)):
        comps[uf.find(i)].append(i)
    busy = core.busy_districts(comps, rows, person, ts)
    hard = [(idx, core.group_features(idx, rows, person, ts, amt_q90, busy_district=root in busy))
            for root, idx in sorted(comps.items()) if len(idx) >= 2]
    return rows, person, ts, amt_q90, hard


def training_rows(data, w_hard):
    """One (features, label) pair per application in a hard group; then, with the fitted hard weights deciding which
    applications are already ringed (as detect() does), one pair per application in a soft (branch, pin) group."""
    hard_xy, soft_xy = [], []
    for rows, rings, _ in data:
        pos = set().union(*rings.values()) if rings else set()
        rows, person, ts, amt_q90, hard = prepare(rows)
        ringed = set()
        for idx, f in hard:
            z = w_hard['base'] + sum(w_hard.get(k, 0) * v for k, v in f.items()) if w_hard else None
            for i in idx:
                hard_xy.append((f, rows[i]['application_id'] in pos))
                if z is not None and z >= 0:
                    ringed.add(i)
        if w_hard is None:
            continue
        soft = defaultdict(list)
        for i, r in enumerate(rows):
            if i not in ringed:
                soft[(r['ifsc'].upper(), r['pin_code'])].append(i)
        for idx in soft.values():
            if len({person[i] for i in idx}) < 4:
                continue
            f = core.soft_features(idx, rows, person, ts, amt_q90)
            for i in idx:
                soft_xy.append((f, rows[i]['application_id'] in pos))
    return hard_xy, soft_xy


# ---------------------------------------------------------------- L2 logistic regression (Newton steps, stdlib only)
def solve(a, b):
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c and m[r][c]:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def fit(xy, names, bias_name):
    """Weights minimising summed log-loss + L2/2 * |w|^2 (bias not penalised). Identical rows are pooled.
    Returns None when the data holds no ring member (nothing to learn: the stage is switched off)."""
    pooled = defaultdict(lambda: [0, 0])
    for f, y in xy:
        pooled[tuple(float(f.get(k, 0)) for k in names)][1 if y else 0] += 1
    xs = [(list(x) + [1.0], c[0], c[1]) for x, c in sorted(pooled.items())]
    if not any(c1 for _, _, c1 in xs):
        return None
    d = len(names) + 1
    w = [0.0] * d
    for _ in range(50):
        g = [L2 * w[j] if j < d - 1 else 0.0 for j in range(d)]
        h = [[(L2 if (i == j and i < d - 1) else 0.0) for j in range(d)] for i in range(d)]
        h[d - 1][d - 1] += 1e-9
        for x, c0, c1 in xs:
            p = core.sigmoid(sum(a * b for a, b in zip(w, x)))
            r = (c0 + c1) * p - c1
            q = (c0 + c1) * p * (1 - p)
            for i in range(d):
                if x[i]:
                    g[i] += r * x[i]
                    for j in range(d):
                        if x[j]:
                            h[i][j] += q * x[i] * x[j]
        step = solve(h, g)
        w = [a - b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-8:
            break
    out = {k: round(v, 4) for k, v in zip(names, w)}
    out[bias_name] = round(w[-1], 4)
    return out


def fit_weights(train, drop=()):
    hard_names = [k for k in HARD if k not in drop]
    soft_names = [k for k in SOFT if k not in drop]
    hard_xy, _ = training_rows(train, None)
    w_hard = fit(hard_xy, hard_names, 'base')
    w_soft = None
    if soft_names:
        _, soft_xy = training_rows(train, w_hard)
        w_soft = fit(soft_xy, soft_names, 'soft_base')
    if w_soft is None:
        w_soft = {'soft_base': -50.0}         # the soft stage switched off: no soft group can reach 0.5
    w = {k: 0.0 for k in HARD + SOFT}
    w.update(w_hard)
    w.update(w_soft)
    return w


# ---------------------------------------------------------------- scoring a test set with given weights
def run_with(weights, rows):
    saved = dict(core.W)
    try:
        if weights is not None:
            core.W.update(weights)
        res = core.detect([dict(r) for r in rows])
    finally:
        core.W.clear()
        core.W.update(saved)
    return [{'application_id': r['application_id'], 'fraud_score': s, 'ring_id': g} for r, (s, g, _) in zip(rows, res)]


def held_out_metrics(weights, tests, family):
    recs, hit, total, honest_ids = [], 0, 0, 0
    for rows, rings, fams in tests:
        pred = run_with(weights, rows)
        row = [t for t in family_table(rings, fams, pred) if t[0] == family][0]
        recs.append(row[3])
        hit += round(row[4] * row[1])
        total += row[1]
        pos = set().union(*rings.values())
        honest_ids += sum(1 for p in pred if p['ring_id'] and p['application_id'] not in pos)
    return sum(recs) / len(recs), hit, total, honest_ids / len(tests)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', help='folder for the generated datasets (default: a temporary folder)')
    ap.add_argument('--weights', action='store_true', help='also print every fitted weight next to the hand-set one')
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix='lofo_')
    tests = [dataset(work, s, FAMILIES) for s in TEST_SEEDS]
    fitted = {'fit-all': fit_weights([dataset(work, s, FAMILIES) for s in TRAIN_SEEDS])}
    for fam in FAMILIES:
        train = [dataset(work, s, [f for f in FAMILIES if f != fam]) for s in TRAIN_SEEDS]
        fitted['lofo:' + fam] = fit_weights(train)
        fitted['strict:' + fam] = fit_weights(train, drop=SIGNATURE[fam])

    cols = ['frozen', 'fit-all', 'lofo', 'lofo-strict']
    print('Held-out family results on %d unseen test sets (seeds %s, all five families each).' % (
        len(tests), ', '.join('%d' % s for s, _ in TEST_SEEDS)))
    print('Cell: recall at 2% FPR (mean over test sets) / rings matched at Jaccard >= 0.5\n')
    print('%-16s %s' % ('family', ''.join('%-16s' % c for c in cols)))
    honest = defaultdict(list)
    for fam in FAMILIES:
        cells = []
        for c in cols:
            w = {'frozen': None, 'fit-all': fitted['fit-all'], 'lofo': fitted['lofo:' + fam],
                 'lofo-strict': fitted['strict:' + fam]}[c]
            rec, hit, total, hon = held_out_metrics(w, tests, fam)
            honest[c].append(hon)
            cells.append('%.2f / %2d of %2d' % (rec, hit, total))
        print('%-16s %s' % (fam, ''.join('%-16s' % x for x in cells)))
    print('\nhonest applications given a ring id, mean per test set: ' +
          ', '.join('%s %.1f' % (c, sum(v) / len(v)) for c, v in honest.items()))
    if a.weights:
        print('\nweights (hand-set, then fitted):')
        names = ['base'] + HARD + ['soft_base'] + SOFT
        keys = ['fit-all'] + ['lofo:' + f for f in FAMILIES]
        print('%-20s %7s %s' % ('rule', 'hand', ''.join('%9s' % k.split(':')[-1][:8] for k in keys)))
        for k in names:
            print('%-20s %7.2f %s' % (k, core.W[k], ''.join('%9.2f' % fitted[f][k] for f in keys)))


if __name__ == '__main__':
    main()
