"""Task 7: honest households applying together from one phone. Candidate fixes, honest probes and evasion probes.

Every candidate is applied by patching group_features at run time; "base" switches the committed family_burst rule
off (weight 0), which reproduces the detector before Task 7 exactly. Datasets as in task6_ring_reconstruction_compare.py:

    python eval/experiments/task7_family_burst_experiment.py /tmp/d7 /tmp/d11 /tmp/d23 /tmp/d42 /tmp/f101 /tmp/f202 /tmp/f303
    python eval/experiments/task7_family_burst_experiment.py --detail base,B7_p4_w1.8_dev /tmp/d7 ...   # per run

Scenarios per dataset:
  hard      task 6's 420 hard honest rows (includes 25 family triples on one phone within 2 days: the tuning target)
  otherfam  honest families NOT used for tuning: 20 families of 4 within 2 days, 20 triples with one member of another
            surname, 20 triples spread over 3 days
  mimic     evasion: every fraud ring's members take one surname and one pin code
  cells     evasion: 10 extra rings built from 3 'household cells' each (3 people, one phone, one surname, one pin,
            own accounts, within 2 days, one amount per ring), on top of the hard honest rows
"""
import argparse, collections, datetime as dt, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
from task6_ring_reconstruction_compare import load, hard_honest, metrics  # noqa: E402

BASE_GF = C.group_features
COMMITTED_W = C.W['family_burst']
VARIANTS = {   # name: (family_burst weight, max household size, device only)
    'base': None, 'A_strict': None, 'B0_family_any_span': None,
    'B1_p4_w1.5': (1.5, 4, False), 'B2_p4_w3': (3.0, 4, False), 'B3_p3_w1.5': (1.5, 3, False),
    'B4_p4_w1.0': (1.0, 4, False), 'B5_p3_w1.8': (1.8, 3, False), 'B6_p4_w1.8': (1.8, 4, False),
    'B7_p4_w1.8_dev': (1.8, 4, True), 'B8_p3_w1.8_dev': (1.8, 3, True)}


def household(idx, rows, person, max_people):
    people = {person[i] for i in idx}
    if not 2 <= len(people) <= max_people or len(idx) != len(people):
        return False
    if len({C.skeleton(C.name_tokens(rows[i]['name'])[1]) for i in idx}) != 1 or len({rows[i]['pin_code'] for i in idx}) != 1:
        return False
    acct = collections.defaultdict(set)
    for i in idx:
        acct[rows[i]['payout_account_hash']].add(person[i])
    return all(len(v) < 2 for v in acct.values())


def make(variant):
    def gf(idx, rows, person, ts, q90):
        f = BASE_GF(idx, rows, person, ts, q90)
        f.pop('family_burst', None)       # candidates start from the detector without the committed rule
        if variant == 'A_strict':         # ring id only when s > 0.5 (a tiny negative term breaks the exact tie)
            f['eps'] = 1
        elif variant == 'B0_family_any_span':   # drop the "> 72 h" condition of family_device / family_sim
            sur = {C.skeleton(C.name_tokens(rows[i]['name'])[1]) for i in idx}
            if len(sur) == 1 and len({rows[i]['pin_code'] for i in idx}) == 1:
                if f.get('device_multi_people'):
                    f['family_device'] = 1
                if f.get('sim_multi_people'):
                    f['family_sim'] = 1
        elif VARIANTS[variant]:
            w, mx, dev_only = VARIANTS[variant]
            link = (f.get('device_multi_people') and not f.get('sim_multi_people')) if dev_only else \
                (f.get('device_multi_people') or f.get('sim_multi_people'))
            if f.get('burst_people') and link and household(idx, rows, person, mx):
                f['family_burst'] = 1
        return f
    return gf


def run(rows, variant):
    C.group_features = make(variant)
    C.W['eps'], C.WHY['eps'] = -1e-9, ''
    C.W['family_burst'] = -VARIANTS[variant][0] if VARIANTS.get(variant) else 0.0
    try:
        out = C.detect([dict(r) for r in rows])
    finally:
        C.group_features, C.W['family_burst'] = BASE_GF, COMMITTED_W
    return [o[0] for o in out], [o[1] for o in out]


def singles(rows, lab, seed):
    cnt = collections.Counter()
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            cnt[(k, r[k])] += 1
    single = [r for r in rows if r['application_id'] not in lab and r['channel'] != 'web' and
              all(cnt[(k, r[k])] == 1 for k in ('device_id', 'sim_hash', 'payout_account_hash'))]
    random.Random(seed).shuffle(single)
    return iter(single), random.Random(seed + 1)


END = dt.datetime(2026, 11, 29, 23)


def other_families(rows, lab, seed=9):
    rows = [dict(r) for r in rows]
    it, rnd = singles(rows, lab, seed)

    def join(a, xs, keep_surname=True, days=2):
        for x in xs:
            x['device_id'], x['pin_code'] = a['device_id'], a['pin_code']
            if keep_surname:
                x['name'] = x['name'].split()[0] + ' ' + a['name'].split()[-1]
            x['ts'] = min(END, dt.datetime.fromisoformat(a['ts']) + dt.timedelta(days=rnd.uniform(0.1, days))).isoformat(timespec='seconds')
    for _ in range(20):
        a = next(it); join(a, [next(it) for _ in range(3)])
    for _ in range(20):
        a, b, c = next(it), next(it), next(it); join(a, [b]); join(a, [c], keep_surname=False)
    for _ in range(20):
        a = next(it); join(a, [next(it), next(it)], days=3)
    return rows


def mimic(rows, lab):
    rows = [dict(r) for r in rows]
    first = {}
    for r in rows:
        g = lab.get(r['application_id'])
        if g and g in first:
            r['name'] = r['name'].split()[0] + ' ' + first[g]['name'].split()[-1]
            r['pin_code'] = first[g]['pin_code']
        elif g:
            first[g] = r
    return rows


def cells(rows, lab, nrings=10, ncells=3, size=3, seed=11):
    rows, lab = [dict(r) for r in rows], dict(lab)
    it, rnd = singles(rows, lab, seed)
    for g in range(nrings):
        t0 = dt.datetime(2026, 10, 1) + dt.timedelta(days=rnd.uniform(0, 50))
        amt = rnd.choice([15000, 25000, 40000])
        for _ in range(ncells):
            mem = [next(it) for _ in range(size)]
            for x in mem:
                x['device_id'], x['pin_code'] = mem[0]['device_id'], mem[0]['pin_code']
                x['name'] = x['name'].split()[0] + ' ' + mem[0]['name'].split()[-1]
                x['ts'] = (t0 + dt.timedelta(hours=rnd.uniform(0, 40))).isoformat(timespec='seconds')
                x['amount'] = str(amt)
                lab[x['application_id']] = 'CELL%02d' % g
    return rows, lab


def evaluate(rows, lab, score, ring, subset=None):
    """checker metrics, honest rows with a ring id, ring id with score < 0.5, and app/ring recall on a subset of rings"""
    tot, rec, P, R = metrics(rows, lab, score, ring)
    ids = [r['application_id'] for r in rows]
    hon = sorted((s for a, s in zip(ids, score) if a not in lab), reverse=True)
    thr = hon[int(0.02 * len(hon))]
    res = dict(total=tot, rec=rec, P=P, R=R, hon_ring=sum(1 for a, g in zip(ids, ring) if g and a not in lab),
               incons=sum(1 for s, g in zip(score, ring) if g and s < 0.5))
    if subset:
        rings = collections.defaultdict(set)
        for a, g in lab.items():
            if g in subset:
                rings[g].add(a)
        mem = set().union(*rings.values())
        pc = collections.defaultdict(set)
        for a, g in zip(ids, ring):
            if g:
                pc[g].add(a)
        res['sub_rec'] = sum(1 for a, s in zip(ids, score) if a in mem and s > thr) / len(mem)
        res['sub_rr'] = sum(1 for t in rings.values() if any(len(q & t) / len(q | t) >= .5 for q in pc.values())) / len(rings)
    return res


def scenarios(d):
    rows, lab, fam = load(d)
    hh = hard_honest(rows, lab)
    yield 'gen', rows, lab, fam
    yield 'hard', hh, lab, fam
    yield 'otherfam', other_families(rows, lab), lab, fam
    yield 'mimic', mimic(rows, lab), lab, fam
    cr, cl = cells(hh, lab)
    yield 'cells', cr, cl, dict(fam, **{'CELL%02d' % g: 'household_cells' for g in range(10)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variants', default=','.join(VARIANTS))
    ap.add_argument('--detail', action='store_true', help='print every run, not only means')
    ap.add_argument('data', nargs='+')
    a = ap.parse_args()
    names = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    fam_agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in a.data:
        prof = 'f' if os.path.basename(d.rstrip('/')).startswith('f') else 'd'
        for v, rows, lab, fam in scenarios(d):
            for name in names:
                s, g = run(rows, name)
                m = evaluate(rows, lab, s, g, subset={k for k in fam if fam[k] == 'household_cells'} if v == 'cells' else None)
                agg[name][(prof, v)].append(m)
                if v == 'mimic':
                    for f in sorted(set(fam.values())):
                        fam_agg[name][f].append(evaluate(rows, lab, s, g, subset={k for k in fam if fam[k] == f}))
                if a.detail:
                    print('%-5s %-8s %-18s total %5.1f | app recall %.3f | ring P %.3f R %.3f | honest ring ids %3d | '
                          'ring id & score<0.5 %3d%s' % (os.path.basename(d.rstrip('/')), v, name, m['total'], m['rec'], m['P'],
                                                         m['R'], m['hon_ring'], m['incons'],
                                                         ' | cells app recall %.2f ring recall %.2f' % (m['sub_rec'], m['sub_rr'])
                                                         if 'sub_rec' in m else ''), flush=True)
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('\nMEANS (d = 4 default datasets, f = 3 foreign): total / app recall / ring P / ring R / honest ring ids')
    for key in sorted({k for n in names for k in agg[n]}):
        print('%s-%s' % key)
        for name in names:
            L = agg[name][key]
            print('   %-18s %5.1f  %.3f  %.3f  %.3f  %5.1f%s' % (name, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'),
                                                           mean(L, 'hon_ring'), '   cells: app recall %.2f ring recall %.2f'
                                                           % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))
    print('\nMIMICRY per attack family, app recall / ring recall (mean over datasets that have the family)')
    for name in names:
        print('   %-18s ' % name + ' | '.join('%s %.2f/%.2f' % (f, mean(L, 'sub_rec'), mean(L, 'sub_rr'))
                                             for f, L in sorted(fam_agg[name].items())))


if __name__ == '__main__':
    main()
