"""Task 13: identifier hubs (public terminals, placeholder ids) and long-silent identifiers.

Compares the Task 12 detector (a core.py given by --baseline, e.g. from `git show 04488ba:detector/core.py`) with
this repo and with variants of it set through its constants:
  nohub    hub detection off (HUB_MIN_PEOPLE very large), gap splitting kept
  nogap    gap splitting off (LINK_GAP_DAYS very large), hub detection kept
  gap14    LINK_GAP_DAYS = 14 instead of 21
Stress scenarios, each applied to the 7 default/foreign datasets of eval/run_suite.py:
  sentinel-sim-web    every web application carries one placeholder SIM hash
  sentinel-dev-web    every web application carries one placeholder device id
  sentinel-acct-5pct  5% of applications, at random, carry one placeholder account hash
  sentinel-dev-5pct   5% of applications, at random, carry one placeholder device id
  glue-csc            one member of every ring applies once from an honest public web terminal
  glue-family         one member of every ring shares their phone with 2 honest relatives, 20-60 days apart
  glue-acct           one member of every ring shares their account with an honest spouse, 20-60 days apart
  ring-at-csc         rings that share a phone (device_farm, device_rotation, org_sample_style) use honest public
                      web terminals instead
The earlier probes (Tasks 7-12) are run by task12_busy_district_experiment.py with --baseline set to the Task 12 core.

    git show 04488ba:detector/core.py > /tmp/core_task12.py
    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task13_hub_identifiers_experiment.py --baseline /tmp/core_task12.py --work /tmp/suite
"""
import argparse, collections, datetime as dt, importlib.util, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
from task7_family_burst_experiment import load, evaluate, singles, END  # noqa: E402

T = lambda r: dt.datetime.fromisoformat(r['ts'])  # noqa: E731


def weeks_away(x, rnd):
    """a time 20-60 days before or after application x, inside the data window"""
    t = T(x) + dt.timedelta(days=rnd.choice([-1, 1]) * rnd.uniform(20, 60))
    return min(END, max(dt.datetime(2026, 9, 1), t)).isoformat(timespec='seconds')


def sentinel(rows, lab, field, value='0000000000000000', ch='web'):
    rows = [dict(r) for r in rows]
    for r in rows:
        if r['channel'] == ch: r[field] = value
    return rows

def sentinel_frac(rows, lab, field, frac=0.05, value='na', seed=5):
    rows = [dict(r) for r in rows]; rnd = random.Random(seed)
    for r in rows:
        if rnd.random() < frac: r[field] = value
    return rows

def rings(lab):
    g = collections.defaultdict(list)
    for a, rid in lab.items(): g[rid].append(a)
    return {k: sorted(v) for k, v in sorted(g.items())}

def glue_csc(rows, lab, seed=7):
    rows = [dict(r) for r in rows]; rnd = random.Random(seed)
    by = collections.defaultdict(list)
    for r in rows:
        if r['application_id'] not in lab: by[r['device_id']].append(r)
    hubs = [d for d, v in sorted(by.items()) if len(v) >= 8 and sum(x['channel'] == 'web' for x in v) >= 0.7 * len(v)]
    pos = {r['application_id']: r for r in rows}
    for k, (rid, mem) in enumerate(rings(lab).items()):
        if not hubs: break
        x = pos[rnd.choice(mem)]; x['device_id'] = hubs[k % len(hubs)]; x['channel'] = 'web'
    return rows

def glue_family(rows, lab, seed=8, k=2):
    rows = [dict(r) for r in rows]; it, rnd = singles(rows, lab, seed)
    pos = {r['application_id']: r for r in rows}
    for rid, mem in rings(lab).items():
        x = pos[rnd.choice(mem)]; sur = x['name'].split()[-1]
        for _ in range(k):
            h = next(it); h['device_id'] = x['device_id']; h['pin_code'] = x['pin_code']
            h['name'] = h['name'].split()[0] + ' ' + sur
            h['ts'] = weeks_away(x, rnd)
    return rows

def glue_acct(rows, lab, seed=9):
    rows = [dict(r) for r in rows]; it, rnd = singles(rows, lab, seed)
    pos = {r['application_id']: r for r in rows}
    for rid, mem in rings(lab).items():
        x = pos[rnd.choice(mem)]; h = next(it)
        h['payout_account_hash'], h['ifsc'], h['pin_code'] = x['payout_account_hash'], x['ifsc'], x['pin_code']
        h['name'] = h['name'].split()[0] + ' ' + x['name'].split()[-1]
        h['ts'] = weeks_away(x, rnd)
    return rows

RING_AT_CSC = ('device_farm', 'device_rotation', 'org_sample_style')


def ring_at_csc(rows, lab, fams=RING_AT_CSC, seed=12):
    """rings that share a phone apply instead from an honest public web terminal"""
    rows = [dict(r) for r in rows]
    by = collections.defaultdict(list)
    for r in rows:
        if r['application_id'] not in lab: by[r['device_id']].append(r)
    hubs = [d for d, v in sorted(by.items()) if len(v) >= 8 and sum(x['channel'] == 'web' for x in v) >= 0.7 * len(v)]
    fam = FAM[0]; devmap = {}; k = 0
    for r in rows:
        rid = lab.get(r['application_id'])
        if rid and fam.get(rid) in fams and hubs:
            key = (rid, r['device_id'])
            if key not in devmap: devmap[key] = hubs[k % len(hubs)]; k += 1
            r['device_id'] = devmap[key]; r['channel'] = 'web'
    return rows
FAM = [None]

SCEN = {
    'sentinel-sim-web': lambda r, l: sentinel(r, l, 'sim_hash'),
    'sentinel-dev-web': lambda r, l: sentinel(r, l, 'device_id', 'web-browser'),
    'sentinel-acct-5pct': lambda r, l: sentinel_frac(r, l, 'payout_account_hash'),
    'sentinel-dev-5pct': lambda r, l: sentinel_frac(r, l, 'device_id'),
    'glue-csc': glue_csc,
    'glue-family': glue_family,
    'glue-acct': glue_acct,
    'ring-at-csc': ring_at_csc,
}


def run(rows, mode):
    keep = (C.HUB_MIN_PEOPLE, C.LINK_GAP_DAYS)
    try:
        if mode == 'task12':
            out = OLD.detect([dict(r) for r in rows])
        else:
            if mode == 'nohub':
                C.HUB_MIN_PEOPLE = 10 ** 9
            elif mode == 'nogap':
                C.LINK_GAP_DAYS = 10 ** 6
            elif mode == 'gap14':
                C.LINK_GAP_DAYS = 14
            out = C.detect([dict(r) for r in rows])
    finally:
        C.HUB_MIN_PEOPLE, C.LINK_GAP_DAYS = keep
    return [o[0] for o in out], [o[1] for o in out]


OLD = None
if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='core.py of the detector after Task 12')
    ap.add_argument('--work', required=True, help='folder where eval/run_suite.py built the datasets')
    ap.add_argument('--variants', default='task12,after,nohub,nogap,gap14')
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location('core_task12', a.baseline)
    OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
    MODES = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in ['d7', 'd11', 'd23', 'd42', 'f101', 'f202', 'f303']:
        rows, lab, fam = load(os.path.join(a.work, d)); FAM[0] = fam
        for sn, make in SCEN.items():
            rr = make(rows, lab)
            sub = {k for k, x in fam.items() if x in RING_AT_CSC} if sn == 'ring-at-csc' else None
            for m in MODES:
                s, g = run(rr, m); agg[(d[0], sn)][m].append(evaluate(rr, lab, s, g, subset=sub))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('total / app recall / ring P / ring R / honest ring ids [| subset app rec / ring rec]')
    for key in sorted(agg, key=lambda k: (k[0], list(SCEN).index(k[1]))):
        print('%s-%s' % key)
        for m in MODES:
            L = agg[key][m]
            print('   %-7s %5.1f %.3f %.3f %.3f %6.1f%s' % (
                m, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'), mean(L, 'hon_ring'),
                ' | %.2f %.2f' % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))
