"""Task 2 experiment (not used by run.py): would merging suspicious clusters fix bug B2 without false merges?

Usage: python eval/experiments/b2_merge_experiment.py DATA_DIR [DATA_DIR ...]
Each DATA_DIR needs applications.csv and labels.csv (make them with gen/generate.py).
"""
import csv, sys, os, hashlib, collections, itertools
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'tools'))
from detector.core import detect, parse_ts
from bfb_checker import score_ps02

def load(d, pool=None):
    rows = list(csv.DictReader(open(f'{d}/applications.csv')))
    if pool:  # generalisation probe: squeeze every IFSC into a small set of branches
        for r in rows:
            h = int(hashlib.md5(r['ifsc'].encode()).hexdigest(), 16) % pool
            r['ifsc'] = 'SBIN0%06d' % h
    lab = {r['application_id']: r['ring_id'] for r in csv.DictReader(open(f'{d}/labels.csv'))}
    return rows, lab

def variants(rows, res):
    cl = collections.defaultdict(list)
    for i, (s, rid, why) in enumerate(res):
        if rid: cl[rid].append(i)
    info = {}
    for k, idx in cl.items():
        t = sorted(parse_ts(rows[i]['ts']) for i in idx)
        info[k] = dict(t0=t[0], t1=t[-1], ifsc={rows[i]['ifsc'] for i in idx}, mo=res[idx[0]][2].split(';')[0])
    def overlap(a, b, gap_h=2):
        return a['t0'] <= b['t1'] + __import__('datetime').timedelta(hours=gap_h) and b['t0'] <= a['t1'] + __import__('datetime').timedelta(hours=gap_h)
    rules = {
        'V0 no merge': lambda a, b: False,
        'V1 overlap+IFSC (proposed)': lambda a, b: overlap(a, b) and a['ifsc'] & b['ifsc'],
        'V2 overlap only': lambda a, b: overlap(a, b),
        'V3 overlap+IFSC+same top reason': lambda a, b: overlap(a, b) and a['ifsc'] & b['ifsc'] and a['mo'] == b['mo'],
    }
    out = {}
    for name, rule in rules.items():
        parent = {k: k for k in cl}
        def f(x):
            while parent[x] != x: x = parent[x]
            return x
        pairs = []
        for a, b in itertools.combinations(sorted(cl), 2):
            if rule(info[a], info[b]):
                pairs.append((a, b)); parent[f(b)] = f(a)
        out[name] = ({i: f(k) for k, idx in cl.items() for i in idx}, pairs, cl)
    return out

def run(d, pool=None):
    rows, lab = load(d, pool)
    res = detect([dict(r) for r in rows])
    rings = collections.defaultdict(set)
    for a, r in lab.items(): rings[r].add(a)
    for name, (asg, pairs, cl) in variants(rows, res).items():
        out = [{'application_id': r['application_id'], 'fraud_score': res[i][0], 'ring_id': asg.get(i, '')} for i, r in enumerate(rows)]
        s, p = score_ps02(rings, out)
        def major(k):
            c = collections.Counter(lab.get(rows[i]['application_id'], 'HONEST') for i in cl[k]); return c.most_common(1)[0][0]
        good = sum(1 for a, b in pairs if major(a) == major(b) != 'HONEST')
        print(f"  {name:32s} merges {len(pairs):2d} (correct {good:2d}, wrong {len(pairs)-good:2d})  ring P {p['ring_precision']:.3f}  ring R {p['ring_recall']:.3f}  score {s:.1f}")

DIRS = sys.argv[1:] or ['/tmp/d7', '/tmp/d11', '/tmp/d23', '/tmp/d42']
for d in DIRS:
    for pool in (None, 25):
        print(f"== {d}  {'IFSC as generated' if not pool else 'PROBE: all IFSCs squeezed into 25 branches'}")
        run(d, pool)
