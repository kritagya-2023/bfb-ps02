"""Task 6: before/after comparison for the flagged-fragment merge (approach B), 14 scenarios.

Runs detect() from a baseline checkout and from this repo on each dataset, as generated and with 420 hard honest
rows injected, and reports application recall, ring precision/recall, checker total, merges, wrong merges, honest
rows with a ring id, whether every fraud score is identical, and rows that carry a ring id but a score < 0.5.

    git worktree add /tmp/base 6ffe4c5          # detector before Task 6
    python gen/generate.py --out /tmp/d7  --seed 7                                   # = testcases/
    python gen/generate.py --out /tmp/d11 --seed 11 --style 2 --rings-per-family 6
    python gen/generate.py --out /tmp/d23 --seed 23 --style 3 --rings-per-family 6
    python gen/generate.py --out /tmp/d42 --seed 42 --style 1 --rings-per-family 6
    for s in 101 202 303; do python gen/generate.py --out /tmp/f$s --seed $s --profile foreign --style $((s%3+1)); done
    python eval/experiments/task6_ring_reconstruction_compare.py --baseline /tmp/base /tmp/d7 /tmp/d11 /tmp/d23 \
        /tmp/d42 /tmp/f101 /tmp/f202 /tmp/f303
"""
import argparse, collections, csv, datetime as dt, importlib.util, os, random, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from bfb_checker import score_ps02  # noqa: E402


def load_core(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(path, 'detector', 'core.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load(d):
    rows = list(csv.DictReader(open(os.path.join(d, 'applications.csv'))))
    lab = {r['application_id']: r['ring_id'] for r in csv.DictReader(open(os.path.join(d, 'labels.csv')))}
    fam = {r['ring_id']: r['family'] for r in csv.DictReader(open(os.path.join(d, 'families.csv')))}
    return rows, lab, fam


def hard_honest(rows, lab, seed=3):
    """Inject 420 difficult honest rows: 60 stranger pairs on a phone within a week, 40 second-hand phones 3-10 days
    apart, 25 family triples on one phone within 2 days, 30 households sharing a SIM within a week."""
    rows = [dict(r) for r in rows]
    cnt = collections.Counter()
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            cnt[(k, r[k])] += 1
    single = [r for r in rows if r['application_id'] not in lab and r['channel'] != 'web' and
              all(cnt[(k, r[k])] == 1 for k in ('device_id', 'sim_hash', 'payout_account_hash'))]
    rnd = random.Random(seed)
    rnd.shuffle(single)
    it = iter(single)
    T = lambda r: dt.datetime.fromisoformat(r['ts'])  # noqa: E731
    END = dt.datetime(2026, 11, 29, 23)

    def at(r, base, days):
        r['ts'] = min(END, base + dt.timedelta(days=days)).isoformat(timespec='seconds')
    for _ in range(60):
        a, b = next(it), next(it)
        b['device_id'] = a['device_id']
        at(b, T(a), rnd.uniform(0.05, 7))
    for _ in range(40):
        a, b = next(it), next(it)
        b['device_id'] = a['device_id']
        at(b, T(a), rnd.uniform(3, 10))
    for _ in range(25):
        a, b, c = next(it), next(it), next(it)
        last = a['name'].split()[-1]
        for k, x in enumerate((b, c)):
            x['device_id'] = a['device_id']
            x['pin_code'] = a['pin_code']
            x['name'] = x['name'].split()[0] + ' ' + last
            at(x, T(a), 0.5 + k)
    for _ in range(30):
        a, b = next(it), next(it)
        b['sim_hash'] = a['sim_hash']
        b['pin_code'] = a['pin_code']
        b['name'] = b['name'].split()[0] + ' ' + a['name'].split()[-1]
        at(b, T(a), rnd.uniform(0.2, 7))
    return rows


def metrics(rows, lab, score, ring):
    out = [{'application_id': r['application_id'], 'fraud_score': s, 'ring_id': g} for r, s, g in zip(rows, score, ring)]
    rings = collections.defaultdict(set)
    for a, r in lab.items():
        rings[r].add(a)
    tot, p = score_ps02(rings, out)
    return tot, p['recall_at_2pct_fpr'], p['ring_precision'], p['ring_recall']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='checkout of the detector before Task 6')
    ap.add_argument('data', nargs='+')
    a = ap.parse_args()
    OLD, NEW = load_core(a.baseline, 'core_before'), load_core(ROOT, 'core_after')
    kinds = collections.Counter()
    for d in a.data:
        rows, lab, fam = load(d)
        for variant, rr in (('as generated', rows), ('+hard honest', hard_honest(rows, lab))):
            o = OLD.detect([dict(r) for r in rr])
            n = NEW.detect([dict(r) for r in rr])
            so, ro = [x[0] for x in o], [x[1] for x in o]
            sn, rn = [x[0] for x in n], [x[1] for x in n]
            ids = [r['application_id'] for r in rr]
            groups = collections.defaultdict(list)
            for i, g in enumerate(rn):
                if g.startswith('M'):
                    groups[g].append(i)
            honest_merges, wrong = [], 0
            for idx in groups.values():
                labs = {lab.get(ids[i], 'H') for i in idx}
                kind = 'all honest' if labs == {'H'} else 'one ring' if len(labs) == 1 else \
                    'ring + honest' if 'H' in labs else 'two+ rings'
                kinds[kind] += 1
                wrong += kind in ('two+ rings', 'ring + honest')
                if kind == 'all honest':
                    honest_merges.append(idx)
            undone = list(rn)   # Task 6 with the all-honest merges undone: the gain that is not an artefact
            for idx in honest_merges:
                for i in idx:
                    undone[i] = ro[i]
            mo, mn, mu = metrics(rr, lab, so, ro), metrics(rr, lab, sn, rn), metrics(rr, lab, sn, undone)
            hon = lambda r: sum(1 for x, g in zip(ids, r) if g and x not in lab)  # noqa: E731
            inc = lambda s, r: sum(1 for x, g in zip(s, r) if g and x < 0.5)  # noqa: E731
            print('%-6s %-13s total %5.1f -> %5.1f (%5.1f w/o honest merges) | app recall %.3f -> %.3f | '
                  'ring P %.3f -> %.3f | ring R %.3f -> %.3f | merges %2d, wrong %d, all-honest %d | '
                  'honest w/ ring id %2d -> %2d | scores identical %s | ring id & score<0.5 %2d -> %2d'
                  % (os.path.basename(d.rstrip('/')), variant, mo[0], mn[0], mu[0], mo[1], mn[1], mo[2], mn[2], mo[3],
                     mn[3], len(groups), wrong, len(honest_merges), hon(ro), hon(rn), so == sn, inc(so, ro), inc(sn, rn)))
    print('merge composition over all runs:', dict(kinds))


if __name__ == '__main__':
    main()
