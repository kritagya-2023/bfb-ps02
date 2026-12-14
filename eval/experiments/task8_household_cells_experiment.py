"""Task 8: rebuilding rings that hide as several household-sized cells. Candidates, probes and honest controls.

"base" = the detector with the committed Task 8 step switched off (= end of Task 7). Each candidate is applied on top
of base output, so nothing in the repo is changed. The chosen candidate pairU_s24_b1.35_r1e-3 reproduces the committed
detector exactly. Datasets as in task6_ring_reconstruction_compare.py:

    python eval/experiments/task8_household_cells_experiment.py /tmp/d7 /tmp/d11 /tmp/d23 /tmp/d42 /tmp/f101 /tmp/f202 /tmp/f303

Variant names: <mode>[U]_s<start window h>_b<amount band>[_r<rarity>]
  mode pair = link any two cells; core2 = keep only cells linked to 2+ others (needs 3+ coordinated cells)
  U = score the linked cells as one group with the ordinary rules (otherwise ring ids only)
  r = amount agreement only counts if share_of_applications_in_band ** (members - 1) <= r

Honest controls (no new fraud): gen, hard (Task 6's 420 hard honest rows), hard+otherfam (+ Task 7's 60 untuned
families), hard+otherfam+tiers (as before, but honest amounts drawn from only 3 product tiers).
Probes: 10 rings of household cells (one phone, one surname, one pin, own SIMs and accounts per cell) injected into
hard+otherfam, with different coordination: tight (one amount per ring, 40 h), jitter (+-15 %), wide (+-25 %),
mixed (2-4 cells of 3-4 people, +-15 %, 48 h), two (2 cells), slow (spread over 120 h), free (no amount coordination).
"""
import argparse, collections, datetime as dt, itertools, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
from task7_family_burst_experiment import load, hard_honest, other_families, singles, evaluate  # noqa: E402

COMMITTED_LINK = C.link_household_cells
STYLES = {
    'tight': dict(ncells=3, size=3, window_h=40, amount='same'),
    'jitter': dict(ncells=3, size=3, window_h=40, amount='jitter', jit=0.15),
    'wide': dict(ncells=3, size=3, window_h=40, amount='jitter', jit=0.25),
    'mixed': dict(ncells=(2, 3, 4), size=(3, 4), window_h=48, amount='jitter', jit=0.15),
    'two': dict(ncells=2, size=3, window_h=40, amount='jitter', jit=0.15),
    'slow': dict(ncells=3, size=3, window_h=120, amount='jitter', jit=0.15),
    'free': dict(ncells=3, size=3, window_h=40, amount='free'),
}


def cell_rings(rows, lab, style, nrings=10, seed=11):
    rows, lab = [dict(r) for r in rows], dict(lab)
    it, rnd = singles(rows, lab, seed)
    pool = [r['amount'] for r in rows if r['application_id'] not in lab]
    pick = lambda v: v if isinstance(v, int) else rnd.choice(v)  # noqa: E731
    for g in range(nrings):
        t0 = dt.datetime(2026, 9, 3) + dt.timedelta(days=rnd.uniform(0, 80))
        base = float(rnd.choice(pool))
        for _ in range(pick(style['ncells'])):
            mem = [next(it) for _ in range(pick(style['size']))]
            for x in mem:
                x['device_id'], x['pin_code'] = mem[0]['device_id'], mem[0]['pin_code']
                x['name'] = x['name'].split()[0] + ' ' + mem[0]['name'].split()[-1]
                x['ts'] = (t0 + dt.timedelta(hours=rnd.uniform(0, style['window_h']))).isoformat(timespec='seconds')
                if style['amount'] == 'same':
                    x['amount'] = str(int(base))
                elif style['amount'] == 'jitter':
                    x['amount'] = str(int(round(base * rnd.uniform(1 - style['jit'], 1 + style['jit']), -2)))
                lab[x['application_id']] = 'CELL%02d' % g
    return rows, lab


def prepare(rows):
    """the detector's own normalisation, person resolution and union-find components"""
    rows = [dict(r) for r in rows]
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            r[k] = (r.get(k) or '').strip().lower()
    person = C.resolve_people(rows)
    ts = [C.parse_ts(r['ts']) for r in rows]
    amts = sorted(float(r['amount'] or 0) for r in rows)
    q90 = amts[int(0.9 * (len(rows) - 1))]
    uf, first = C.UF(len(rows)), {}
    for i, r in enumerate(rows):
        for key in (('d', r['device_id']), ('s', r['sim_hash']), ('a', r['payout_account_hash']), ('p', person[i])):
            if key in first:
                uf.union(i, first[key])
            else:
                first[key] = i
    cc = collections.defaultdict(list)
    for i in range(len(rows)):
        cc[uf.find(i)].append(i)
    return rows, person, ts, q90, amts, cc


def household_cells(rows, person, ts, q90, cc):
    out = []
    for root, idx in sorted(cc.items()):
        if len(idx) < 2:
            continue
        f = C.group_features(idx, rows, person, ts, q90)
        if f.get('family_burst') and C.logit(f, 'base') - C.W['family_burst'] >= 0:
            out.append(dict(idx=sorted(idx), t0=min(ts[i] for i in idx), amts=sorted(float(rows[i]['amount'] or 0) for i in idx),
                            n=len(idx), web=sum(rows[i]['channel'] == 'web' for i in idx) / len(idx)))
    return out


def linked(a, b, start_h, band, rare, all_amts):
    if abs((a['t0'] - b['t0']).total_seconds()) / 3600 > start_h:
        return False
    lo, hi = min(a['amts'][0], b['amts'][0]), max(a['amts'][-1], b['amts'][-1])
    if hi / max(lo, 1) > band or abs(a['web'] - b['web']) > 0.5:
        return False
    if rare is None:
        return True
    share = sum(1 for x in all_amts if lo <= x <= hi) / len(all_amts)
    return share ** (a['n'] + b['n'] - 1) <= rare


def groups(cells, start_h, band, rare, mode, all_amts):
    adj = collections.defaultdict(set)
    for x, y in itertools.combinations(range(len(cells)), 2):
        if linked(cells[x], cells[y], start_h, band, rare, all_amts):
            adj[x].add(y)
            adj[y].add(x)
    if mode == 'core2':
        alive, changed = set(adj), True
        while changed:
            changed = False
            for v in list(alive):
                if len(adj[v] & alive) < 2:
                    alive.discard(v)
                    changed = True
        adj = {v: adj[v] & alive for v in alive}
    seen, out = set(), []
    for v in adj:
        if v in seen or not adj[v]:
            continue
        stack, comp = [v], []
        while stack:
            u = stack.pop()
            if u not in seen:
                seen.add(u)
                comp.append(u)
                stack.extend(adj[u] - seen)
        if len(comp) >= 2:
            out.append(comp)
    return out


def run(rows, variant):
    C.link_household_cells = lambda *a, **k: []
    try:
        out = C.detect([dict(r) for r in rows])
    finally:
        C.link_household_cells = COMMITTED_LINK
    score, ring = [o[0] for o in out], [o[1] for o in out]
    if variant == 'base':
        return score, ring
    parts = variant.split('_')
    mode, start_h, band = parts[0], float(parts[1][1:]), float(parts[2][1:])
    rare = float(parts[3][1:]) if len(parts) > 3 else None
    uplift = mode.endswith('U')
    rows2, person, ts, q90, all_amts, cc = prepare(rows)
    cells = household_cells(rows2, person, ts, q90, cc)
    for g in groups(cells, start_h, band, rare, mode.rstrip('U'), all_amts):
        idx = sorted(i for c in g for i in cells[c]['idx'])
        if uplift:
            s_m = C.sigmoid(C.logit(C.group_features(idx, rows2, person, ts, q90), 'base'))
            if s_m < 0.5:
                continue
            for i in idx:
                tb = 0.001 * min(float(rows2[i]['amount'] or 0), 50000) / 50000
                score[i] = max(score[i], min(1.0, round(s_m * 0.99 + tb, 6)))
        for i in idx:
            ring[i] = 'H%05d' % (idx[0] + 1)
    return score, ring


def scenarios(d):
    rows, lab, fam = load(d)
    hh = hard_honest(rows, lab)
    ho = other_families(hh, lab)
    yield 'gen', rows, lab, None
    yield 'hard', hh, lab, None
    yield 'hard+otherfam', ho, lab, None
    tiers, rnd = [dict(r) for r in ho], random.Random(4)
    for r in tiers:
        if r['application_id'] not in lab:
            r['amount'] = rnd.choice(['5000'] * 6 + ['10000'] * 3 + ['2000'])
    yield 'hard+otherfam+tiers', tiers, lab, None
    for s in STYLES:
        rr, lb = cell_rings(ho, lab, STYLES[s])
        yield 'cells-' + s, rr, lb, {g for g in lb.values() if g.startswith('CELL')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--variants', default='base,pair_s24_b1.35,pairU_s24_b1.35,pairU_s48_b1.35,pairU_s24_b1.6_r1e-3,'
                                          'core2U_s48_b1.35,pairU_s24_b1.35_r1e-3')
    ap.add_argument('data', nargs='+')
    a = ap.parse_args()
    names = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in a.data:
        prof = 'f' if os.path.basename(d.rstrip('/')).startswith('f') else 'd'
        for v, rows, lab, sub in scenarios(d):
            for name in names:
                s, g = run(rows, name)
                agg[(prof, v)][name].append(evaluate(rows, lab, s, g, subset=sub))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('means: total / app recall / ring P / ring R / honest ring ids [| probe rings: app recall / ring recall]')
    for key in sorted(agg):
        print('%s-%s' % key)
        for name in names:
            L = agg[key][name]
            print('   %-24s %5.1f  %.3f  %.3f  %.3f  %5.1f%s' % (
                name, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'), mean(L, 'hon_ring'),
                '   | %.2f  %.2f' % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))


if __name__ == '__main__':
    main()
