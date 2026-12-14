"""Task 12: the busy-district guard on local_shared_phone, and the surname-initial fix.

Compares the Task 11 detector (a core.py given by --baseline, e.g. from `git show 7d21f8b:detector/core.py`) with
this repo, and with variants of this repo:
  nofix      the guard without the surname-initial fix
  busy1      guard threshold 1 other local stranger phone instead of 2
  busy3      guard threshold 3
  noguard    the surname-initial fix alone (guard switched off)
Scenarios: everything in task11_local_shared_phone_experiment.py, plus
  agents-dense        honest stress: 40 local helper phones packed into 4 districts within 4 weeks
  all-rings-local     every ring of each dataset given addresses in one district (14 suite datasets)
and a direct probe of honest families written with a surname initial ("Y. Ramesh" in a Yadav family).

    git show 7d21f8b:detector/core.py > /tmp/core_task11.py
    python eval/run_suite.py --work /tmp/suite --suite all     # builds the datasets
    python eval/experiments/task12_busy_district_experiment.py --baseline /tmp/core_task11.py --work /tmp/suite
"""
import argparse, collections, datetime as dt, importlib.util, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
import task11_local_shared_phone_experiment as E  # noqa: E402
from task7_family_burst_experiment import load, singles, evaluate, END  # noqa: E402

SUITE = ['d7', 'd11', 'd23', 'd42', 'f101', 'f202', 'f303', 'hd7', 'hd11', 'hd23', 'hd42', 'hf101', 'hf202', 'hf303']


def old_surname_set(names):
    """Task 10/11 version: the initial is compared with the skeleton of the surname"""
    full = {C.skeleton(t[1]) for t in names if len(t[1]) > 1}
    out = set(full)
    for t in names:
        if len(t[1]) == 1 and not any(f.startswith(t[1]) for f in full):
            out.add(t[1])
        elif not t[1]:
            out.add('')
    return out


def agents_dense(rows, lab, n=40, ndist=4, days=28, seed=41):
    rows = [dict(r) for r in rows]; it, rnd = singles(rows, lab, seed)
    dists = sorted({r['pin_code'][:3] for r in rows})[:ndist]; t00 = dt.datetime(2026, 10, 1)
    for _ in range(n):
        k = rnd.randint(3, 6); mem = [next(it) for _ in range(k)]; a = mem[0]; d = rnd.choice(dists)
        t0 = t00 + dt.timedelta(days=rnd.uniform(0, days))
        for x in mem:
            x['device_id'] = a['device_id']; x['pin_code'] = d + '%03d' % rnd.randint(1, 60)
            x['ts'] = min(END, t0 + dt.timedelta(days=rnd.uniform(0, 7))).isoformat(timespec='seconds')
    return rows


def all_rings_local(rows, lab):
    rows = [dict(r) for r in rows]; first = {}
    for r in rows:
        g = lab.get(r['application_id'])
        if g:
            first.setdefault(g, r['pin_code'][:3]); r['pin_code'] = first[g] + r['pin_code'][3:]
    return rows


def run(rows, mode):
    keep = (C.BUSY_DISTRICT_PHONES, C.surname_set, C.busy_districts)
    try:
        if mode == 'task11':
            out = OLD.detect([dict(r) for r in rows])
        else:
            if mode == 'nofix':
                C.surname_set = old_surname_set
            elif mode.startswith('busy'):
                C.BUSY_DISTRICT_PHONES = int(mode[4:])
            elif mode == 'noguard':
                C.busy_districts = lambda *a: set()
            out = C.detect([dict(r) for r in rows])
    finally:
        C.BUSY_DISTRICT_PHONES, C.surname_set, C.busy_districts = keep
    return [o[0] for o in out], [o[1] for o in out]


def scen():
    for p, v, rows, lab, sub in E.scen():
        yield p, v, rows, lab, sub
        if v == 'gen':
            yield p, 'agents-dense', agents_dense(rows, lab), lab, None
    for d in SUITE:
        rows, lab, fam = load(os.path.join(E.T.WORK, d))
        rl = all_rings_local(rows, lab)
        yield d, 'all-rings-local', rl, lab, None
        rot = {k for k, x in fam.items() if x == 'device_rotation'}
        if rot:
            yield d, 'all-rings-local/rotation', rl, lab, rot


def initial_probe(modes):
    """honest families on one phone within a day, one pin, one member written with a surname initial"""
    cases = {'Yadav, 3 people': ['Anil Yadav', 'Sunita Yadav', 'Y. Ramesh'],
             'Wani, 3 people': ['Rahul Wani', 'Asha Wani', 'W. Imran'],
             'Kumar, 3 people (control)': ['Anil Kumar', 'Sunita Kumar', 'K. Ramesh']}
    bg = load(os.path.join(E.T.WORK, 'f101'))[0]
    print('surname-initial probe (f101 as background): max score / ring id')
    for name, ns in cases.items():
        fam = [{'application_id': 'F%02d' % k, 'ts': '2026-10-05T%02d:00:00' % (8 + 5 * k), 'name': x,
                'dob': '19%d-04-%02d' % (60 + 9 * k, 3 + k), 'pin_code': '781014', 'device_id': 'PHX',
                'sim_hash': 'sx%d' % k, 'payout_account_hash': 'ax%d' % k, 'ifsc': 'SBIN0%06d' % k,
                'amount': str(5000 + 1000 * k), 'channel': 'android'} for k, x in enumerate(ns)]
        res = []
        for m in modes:
            s, g = run([dict(r) for r in bg] + fam, m)
            res.append('%s %.2f%s' % (m, max(s[-len(ns):]), ' ring' if any(g[-len(ns):]) else ''))
        print('   %-26s %s' % (name, ' | '.join(res)))


OLD = None
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='core.py of the detector after Task 11')
    ap.add_argument('--work', required=True, help='folder where eval/run_suite.py built the datasets')
    ap.add_argument('--variants', default='task11,after,nofix,noguard,busy1,busy3')
    a = ap.parse_args()
    E.T.WORK = a.work
    spec = importlib.util.spec_from_file_location('core_task11', a.baseline)
    OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
    MODES = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, v, rows, lab, sub in scen():
        key = (re.sub(r'\d+', '', p), v)
        for m in MODES:
            s, g = run(rows, m); agg[key][m].append(evaluate(rows, lab, s, g, subset=sub))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('total / app recall / ring P / ring R / honest ring ids [| subset app rec / ring rec]')
    for key in sorted(agg):
        print('%s-%s' % key)
        for m in MODES:
            L = agg[key][m]
            print('   %-7s %5.1f %.3f %.3f %.3f %6.1f%s' % (
                m, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'), mean(L, 'hon_ring'),
                ' | %.2f %.2f' % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))
    initial_probe(MODES)
