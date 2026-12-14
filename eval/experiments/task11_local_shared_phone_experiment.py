"""Task 11: phones shared by unrelated people who all live in one district (local_shared_phone).

Compares the detector with the new rule switched off ("before": W['local_shared_phone'] = 0, which scores exactly as
commit 159ed7b) against this repo ("after", weight -2.5), plus the weight sweep and the "most pins" variant that were
tried. Datasets: the 14 default/foreign datasets of eval/run_suite.py (built with --work) and the format-aware probes
of Task 10, plus three new probes:

  agents-local        40 assisted phones (a local agent / shop / kin helping neighbours): 3-6 honest people each,
                      applying within 7 days from one device, each with their own SIM and account, all with addresses
                      in the first person's district (same 3-digit pin prefix).
  agents-random-pins  the same phones, but the people keep their own (scattered) addresses.
  shared3             40 phones each used by 3 unrelated honest people with scattered addresses within a week.
  evasion-rotation-local (foreign only, where device_rotation exists): every device_rotation ring gets addresses in
                      one district, i.e. a fraudster who knows this rule and fakes local addresses.

    python eval/run_suite.py --work /tmp/suite --suite all     # builds the datasets
    python eval/experiments/task11_local_shared_phone_experiment.py --work /tmp/suite
"""
import argparse, collections, datetime as dt, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
import task10_name_formats_experiment as T  # noqa: E402
from task7_family_burst_experiment import load, singles, evaluate, END  # noqa: E402

BASE_GF = C.group_features


def agents(rows, lab, n=40, seed=31, local=True):
    rows = [dict(r) for r in rows]; it, rnd = singles(rows, lab, seed)
    for _ in range(n):
        k = rnd.randint(3, 6); mem = [next(it) for _ in range(k)]; a = mem[0]; t0 = dt.datetime.fromisoformat(a['ts'])
        for x in mem[1:]:
            x['device_id'] = a['device_id']
            if local:
                x['pin_code'] = a['pin_code'][:3] + '%03d' % rnd.randint(1, 60)
            x['ts'] = min(END, t0 + dt.timedelta(days=rnd.uniform(0.1, 7))).isoformat(timespec='seconds')
    return rows


def shared3(rows, lab, n=40, seed=21):
    rows = [dict(r) for r in rows]; it, rnd = singles(rows, lab, seed)
    for _ in range(n):
        a, b, c = next(it), next(it), next(it); t0 = dt.datetime.fromisoformat(a['ts'])
        for x in (b, c):
            x['device_id'] = a['device_id']
            x['ts'] = min(END, t0 + dt.timedelta(days=rnd.uniform(0.2, 7))).isoformat(timespec='seconds')
    return rows


def rotation_local(rows, lab, fam):
    rows = [dict(r) for r in rows]; first = {}
    for r in rows:
        g = lab.get(r['application_id'])
        if g and fam.get(g) == 'device_rotation':
            first.setdefault(g, r['pin_code'][:3])
            r['pin_code'] = first[g] + r['pin_code'][3:]
    return rows


def most_pins_gf(idx, rows, person, ts, q90):
    """rejected variant: 80% of the applications in one district instead of all of them"""
    f = BASE_GF(idx, rows, person, ts, q90)
    if f.get('strangers_on_phone') and not f.get('local_shared_phone'):
        pre = collections.Counter(rows[i]['pin_code'][:3] for i in idx)
        acct, sim = collections.defaultdict(set), collections.defaultdict(set)
        for i in idx:
            acct[rows[i]['payout_account_hash']].add(person[i]); sim[rows[i]['sim_hash']].add(person[i])
        n = len({person[i] for i in idx})
        if (n >= 3 and pre.most_common(1)[0][1] >= 0.8 * len(idx) and len(idx) == n
                and all(len(v) < 2 for v in acct.values()) and all(len(v) < 2 for v in sim.values())):
            f['local_shared_phone'] = 1
    return f


def run(rows, mode):
    """mode: before | after | w<weight> (all pins, weight -<weight>) | most (80% of pins, weight -2.5)"""
    keep_w = C.W['local_shared_phone']
    if mode == 'before':
        C.W['local_shared_phone'] = 0.0
    elif mode.startswith('w'):
        C.W['local_shared_phone'] = -float(mode[1:])
    elif mode == 'most':
        C.group_features = most_pins_gf
    try:
        out = C.detect([dict(r) for r in rows])
    finally:
        C.W['local_shared_phone'] = keep_w; C.group_features = BASE_GF
    return [o[0] for o in out], [o[1] for o in out]


def scen():
    for p, v, rows, lab, sub in T.scen():
        if v == 'mimic':
            continue                      # unchanged by this rule (checked); skipped to keep the run short
        yield p, v, rows, lab, sub
        if v == 'gen':
            yield p, 'agents-local', agents(rows, lab), lab, None
            yield p, 'agents-random-pins', agents(rows, lab, local=False), lab, None
            yield p, 'hard+agents-local', agents(T.hard_honest_fa(rows, lab), lab), lab, None
            yield p, 'shared3', shared3(rows, lab), lab, None
    for d in ['f101', 'f202', 'f303']:
        rows, lab, fam = load(os.path.join(T.WORK, d))
        yield 'f', 'evasion-rotation-local', rotation_local(rows, lab, fam), lab, \
            {k for k, x in fam.items() if x == 'device_rotation'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True, help='folder where eval/run_suite.py built the datasets')
    ap.add_argument('--variants', default='before,after,w1.5,w2.0,w3.0,most')
    a = ap.parse_args()
    T.WORK = a.work
    MODES = a.variants.split(',')
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, v, rows, lab, sub in scen():
        for m in MODES:
            s, g = run(rows, m); agg[(p, v)][m].append(evaluate(rows, lab, s, g, subset=sub))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('total / app recall / ring P / ring R / honest ring ids [| subset app rec / ring rec]')
    for key in sorted(agg):
        print('%s-%s' % key)
        for m in MODES:
            L = agg[key][m]
            print('   %-7s %5.1f %.3f %.3f %.3f %6.1f%s' % (
                m, mean(L, 'total'), mean(L, 'rec'), mean(L, 'P'), mean(L, 'R'), mean(L, 'hon_ring'),
                ' | %.2f %.2f' % (mean(L, 'sub_rec'), mean(L, 'sub_rr')) if 'sub_rec' in L[0] else ''))
