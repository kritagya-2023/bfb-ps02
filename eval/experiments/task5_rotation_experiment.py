"""Task 5 experiment: candidate phone-rotation signals, added by monkeypatching detector.core.

Run with the pre-Task-5 detector (the candidates are added on top of it):
    python eval/experiments/task5_rotation_experiment.py /path/to/checkout/of/a5e9656
Expects generated data in /tmp/d7 /tmp/d11 /tmp/d23 /tmp/d42 /tmp/f101 /tmp/f202 /tmp/f303.
"""
import collections, csv, datetime as dt, os, random, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import detector.core as C
from bfb_checker import score_ps02, recall_at_fpr
BASE_GF = C.group_features

def make_gf(min_people, window_days):
    def gf(idx, rows, person, ts, amt_q90):
        f = BASE_GF(idx, rows, person, ts, amt_q90)
        by_dev = collections.defaultdict(list)
        for i in idx:
            by_dev[rows[i]['device_id']].append(i)
        for dev, ii in by_dev.items():
            if sum(rows[i]['channel'] == 'web' for i in ii) / len(ii) >= 0.7:
                continue                      # public web terminals are handled by csc_terminal
            ii.sort(key=lambda i: ts[i])
            for a in range(len(ii)):          # sliding window over this phone's applications
                win = [i for i in ii[a:] if (ts[i] - ts[ii[a]]).total_seconds() <= window_days * 86400]
                ppl = {person[i] for i in win}
                sur = {C.skeleton(C.name_tokens(rows[i]['name'])[1]) for i in win}
                if len(ppl) >= min_people and len(sur) >= min_people:
                    f['strangers_week'] = 1
                    return f
        return f
    return gf

def load(d):
    rows = list(csv.DictReader(open(d + '/applications.csv')))
    lab = {r['application_id']: r['ring_id'] for r in csv.DictReader(open(d + '/labels.csv'))}
    fp = d + '/families.csv'
    fam = {r['ring_id']: r['family'] for r in csv.DictReader(open(fp))} if os.path.exists(fp) else {}
    return rows, lab, fam

def evaluate(rows, lab, fam):
    res = C.detect([dict(r) for r in rows])
    out = [{'application_id': r['application_id'], 'fraud_score': x[0], 'ring_id': x[1]} for r, x in zip(rows, res)]
    rings = collections.defaultdict(set)
    for a, r in lab.items(): rings[r].add(a)
    s, p = score_ps02(rings, out) if rings else (0, {})
    scores = {o['application_id']: o['fraud_score'] for o in out}
    neg = {a: v for a, v in scores.items() if a not in lab}
    negs = sorted(neg.values(), reverse=True)
    r = dict(score=s, p98=negs[int(0.02 * len(negs))], hon_hi=sum(v >= 0.5 for v in negs),
             hon_ring=sum(1 for o in out if o['application_id'] not in lab and o['ring_id']), **p)
    if fam:
        m = set().union(*[rings[k] for k in rings if fam[k] == 'device_rotation']) if 'device_rotation' in fam.values() else set()
        if m:
            sub = dict(neg); sub.update({a: scores[a] for a in m}); r['rot_rec'] = recall_at_fpr(sub, m)
    return r, scores

DATA = ['/tmp/d7', '/tmp/d11', '/tmp/d23', '/tmp/d42', '/tmp/f101', '/tmp/f202', '/tmp/f303']
CANDS = [('none', None, 0)] + [('C%d_%dd_w%.1f' % (mp, wd, w), (mp, wd), w) for mp in (2, 3) for wd in (3, 7) for w in (1.5, 2.5, 3.5)]

def probe_rows(src, seed=1):
    """honest-only copy of src with injected honest phone sharing between unrelated people within a week"""
    rows, lab, _ = load(src)
    rows = [r for r in rows if r['application_id'] not in lab]
    cnt = collections.Counter()
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'): cnt[(k, r[k])] += 1
    single = [r for r in rows if all(cnt[(k, r[k])] == 1 for k in ('device_id', 'sim_hash', 'payout_account_hash')) and r['channel'] != 'web']
    rnd = random.Random(seed); rnd.shuffle(single)
    inj = []
    for j in range(0, 240, 2):          # 60 pairs: phone sold/lent within 2-7 days; 60 pairs: friends same day
        a, b = single[j], single[j + 1]
        b['device_id'] = a['device_id']
        gap = rnd.uniform(2, 7) if j < 120 else rnd.uniform(0.05, 1)
        b['ts'] = (dt.datetime.fromisoformat(a['ts']) + dt.timedelta(days=gap)).isoformat(timespec='seconds')
        inj.append(b['application_id']); inj.append(a['application_id'])
    for j in range(240, 300, 3):        # 20 triples: three friends/colleagues on one phone within 5 days
        a, b, c = single[j], single[j + 1], single[j + 2]
        for k, x in enumerate((b, c)):
            x['device_id'] = a['device_id']
            x['ts'] = (dt.datetime.fromisoformat(a['ts']) + dt.timedelta(days=1 + 2 * k)).isoformat(timespec='seconds')
        inj += [a['application_id'], b['application_id'], c['application_id']]
    return rows, inj

if __name__ == '__main__':
    loaded = {d: load(d) for d in DATA}
    probes = {p: probe_rows(p) for p in ('/tmp/d7', '/tmp/f101')}
    for name, prm, w in CANDS:
        C.group_features = BASE_GF if prm is None else make_gf(*prm)
        C.W['strangers_week'] = w; C.WHY['strangers_week'] = 'unrelated people used the same phone within days'
        line = []
        for d in DATA:
            r, _ = evaluate(*loaded[d])
            line.append('%s %.1f%s hi%d' % (os.path.basename(d), r['score'], ' rot%.2f' % r['rot_rec'] if 'rot_rec' in r else '', r['hon_hi']))
        pl = []
        for p, (rows, inj) in probes.items():
            res = C.detect([dict(x) for x in rows]); sc = {x['application_id']: v[0] for x, v in zip(rows, res)}
            neg = sorted(sc.values(), reverse=True)
            pl.append('%s-probe hi%d inj>=.5:%d p98 %.3f' % (os.path.basename(p), sum(v >= .5 for v in neg), sum(sc[i] >= .5 for i in inj), neg[int(.02 * len(neg))]))
        print('%-14s' % name, ' | '.join(line), ' || ', ' | '.join(pl))
