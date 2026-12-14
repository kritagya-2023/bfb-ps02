"""Task 10: names written surname-first or initial-first, in the household and stranger rules.

Compares the detector before Task 10 (a core.py given by --baseline, e.g. from `git show f295cb9:detector/core.py`)
with this repo, and with two rejected variants: "noinit" (orientation, but an initial does not join a full surname)
and "people" (orientation also used for person resolution). Datasets: the 14 default/foreign datasets of
eval/run_suite.py (built with --work). The hard-honest, untuned-family and household-cell probes of Tasks 7-8 are
rebuilt here so that family members really share a surname whatever the name format: the earlier probes copied the
last word of the head's name, which on the foreign profile is often a given name.

    git show f295cb9:detector/core.py > /tmp/core_task9.py
    python eval/run_suite.py --work /tmp/suite --suite all     # builds the datasets
    python eval/experiments/task10_name_formats_experiment.py --baseline /tmp/core_task9.py --work /tmp/suite
"""
import argparse, collections, datetime as dt, importlib.util, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
from task7_family_burst_experiment import load, singles, evaluate, mimic  # noqa: E402
C9 = None
END = dt.datetime(2026, 11, 29, 23)
T = lambda r: dt.datetime.fromisoformat(r['ts'])

def namer(rows):
    tok = {r['application_id']: t for r, t in zip(rows, C.orient_names(rows))}
    def rename(x, head):
        g, s = tok[x['application_id']][0], tok[head['application_id']][1]
        x['name'] = ('%s. %s' % (s.upper(), g.title())) if len(s) == 1 else '%s %s' % (g.title(), s.title())
    return rename

def hard_honest_fa(rows, lab, seed=3):
    rows = [dict(r) for r in rows]; rename = namer(rows)
    it, _ = singles(rows, lab, seed); rnd = random.Random(seed)
    def at(r, base, days): r['ts'] = min(END, base + dt.timedelta(days=days)).isoformat(timespec='seconds')
    for _ in range(60):
        a, b = next(it), next(it); b['device_id'] = a['device_id']; at(b, T(a), rnd.uniform(0.05, 7))
    for _ in range(40):
        a, b = next(it), next(it); b['device_id'] = a['device_id']; at(b, T(a), rnd.uniform(3, 10))
    for _ in range(25):
        a, b, c = next(it), next(it), next(it)
        for k, x in enumerate((b, c)):
            x['device_id'], x['pin_code'] = a['device_id'], a['pin_code']; rename(x, a); at(x, T(a), 0.5 + k)
    for _ in range(30):
        a, b = next(it), next(it); b['sim_hash'], b['pin_code'] = a['sim_hash'], a['pin_code']; rename(b, a); at(b, T(a), rnd.uniform(0.2, 7))
    return rows

def other_families_fa(rows, lab, seed=9):
    rows = [dict(r) for r in rows]; rename = namer(rows)
    it, rnd = singles(rows, lab, seed)
    def join(a, xs, keep=True, days=2):
        for x in xs:
            x['device_id'], x['pin_code'] = a['device_id'], a['pin_code']
            if keep: rename(x, a)
            x['ts'] = min(END, T(a) + dt.timedelta(days=rnd.uniform(0.1, days))).isoformat(timespec='seconds')
    for _ in range(20): a = next(it); join(a, [next(it) for _ in range(3)])
    for _ in range(20): a, b, c = next(it), next(it), next(it); join(a, [b]); join(a, [c], keep=False)
    for _ in range(20): a = next(it); join(a, [next(it), next(it)], days=3)
    return rows

def cells_fa(rows, lab, ncells=3, size=3, window_h=40, jit=0.15, nrings=10, seed=11):
    rows, lab = [dict(r) for r in rows], dict(lab); rename = namer(rows)
    it, rnd = singles(rows, lab, seed); pool = [r['amount'] for r in rows if r['application_id'] not in lab]
    for g in range(nrings):
        t0 = dt.datetime(2026, 9, 3) + dt.timedelta(days=rnd.uniform(0, 80)); base = float(rnd.choice(pool))
        for _ in range(ncells):
            mem = [next(it) for _ in range(size)]
            for x in mem:
                x['device_id'], x['pin_code'] = mem[0]['device_id'], mem[0]['pin_code']
                if x is not mem[0]: rename(x, mem[0])
                x['ts'] = (t0 + dt.timedelta(hours=rnd.uniform(0, window_h))).isoformat(timespec='seconds')
                x['amount'] = str(int(round(base * rnd.uniform(1 - jit, 1 + jit), -2)))
                lab[x['application_id']] = 'CELL%02d' % g
    return rows, lab

def run(rows, mode):
    if mode == 'before':
        out = C9.detect([dict(r) for r in rows])
    elif mode == 'noinit':      # orientation without letting an initial join a full surname
        keep = C.surname_set
        C.surname_set = lambda names: {C.skeleton(t[1]) for t in names}
        try:
            out = C.detect([dict(r) for r in rows])
        finally:
            C.surname_set = keep
    elif mode == 'people':      # orientation also used for person resolution
        keep = C.resolve_people
        def rp(rows):
            toks = C.orient_names(rows); saved = C.name_tokens
            m = {r['name']: t for r, t in zip(rows, toks)}
            C.name_tokens = lambda name: m.get(name) or saved(name)
            try: return keep(rows)
            finally: C.name_tokens = saved
        C.resolve_people = rp
        try:
            out = C.detect([dict(r) for r in rows])
        finally:
            C.resolve_people = keep
    else:
        out = C.detect([dict(r) for r in rows])
    return [o[0] for o in out], [o[1] for o in out]

def scen():
    for d in ['d7', 'd11', 'd23', 'd42', 'f101', 'f202', 'f303']:
        rows, lab, fam = load(os.path.join(WORK, d)); p = d[0]
        yield p, 'gen', rows, lab, None
        rh, lh, fh = load(os.path.join(WORK, 'h' + d))
        yield p, 'household-gen', rh, lh, {k for k, v in fh.items() if v == 'household_cells'}
        hh = hard_honest_fa(rows, lab); yield p, 'hard', hh, lab, None
        yield p, 'otherfam', other_families_fa(rows, lab), lab, None
        yield p, 'mimic', mimic(rows, lab), lab, None
        rr, lb = cells_fa(other_families_fa(hh, lab), lab); yield p, 'cells', rr, lb, {g for g in lb.values() if g.startswith('CELL')}

WORK = None
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='core.py of the detector before Task 10')
    ap.add_argument('--work', required=True, help='folder where eval/run_suite.py built the datasets')
    ap.add_argument('--variants', default='before,after,noinit,people')
    a = ap.parse_args()
    WORK = a.work
    spec = importlib.util.spec_from_file_location('core_before', a.baseline)
    C9 = importlib.util.module_from_spec(spec); spec.loader.exec_module(C9)
    MODES = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, v, rows, lab, sub in scen():
        for m in MODES:
            s, g = run(rows, m); agg[(p, v)][m].append(evaluate(rows, lab, s, g, subset=sub))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)
    print('total / app recall / ring P / ring R / honest ring ids [| subset app rec / ring rec]')
    for key in sorted(agg):
        print('%s-%s' % key)
        for m in MODES:
            L = agg[key][m]
            print('   %-7s %5.1f %.3f %.3f %.3f %6.1f%s' % (m, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'), mean(L, 'hon_ring'),
                  ' | %.2f %.2f' % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))
