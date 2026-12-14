"""Task 14: "one person, many phones" with the name written in different orders.

Injects 10 identities into d7, d11, f101 and f202. Each identity applies 4-6 times, from the device, SIM, account and
address of an honest single, within 3 or 21 days, with one of these name/DOB variations:
  exact          the same name and DOB every time
  spelling       a one-letter spelling change in the first or last name
  order+middle   surname first, a middle name, or a surname initial first ("Yadav Ramesh", "Ramesh Kumar Yadav",
                 "Y. Ramesh")
  dob-typo       DOB one day off or day and month swapped
  spelling+dob   both
Compares the Task 13 detector (--baseline, e.g. `git show 90218b8:detector/core.py`) with this repo.

    git show 90218b8:detector/core.py > /tmp/core_task13.py
    python eval/run_suite.py --work /tmp/suite --suite all
    python eval/experiments/task14_name_order_experiment.py --baseline /tmp/core_task13.py --work /tmp/suite
"""
import argparse, collections, datetime as dt, importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); sys.path.insert(0, HERE)
import detector.core as C  # noqa: E402
from task7_family_burst_experiment import load, evaluate, singles, END  # noqa: E402


FIRST = ['Ramesh', 'Sunita', 'Mohammed', 'Lakshmi', 'Pradeep', 'Shabana', 'Jitendra', 'Priya', 'Santosh', 'Bharti']
LAST = ['Yadav', 'Choudhury', 'Hussain', 'Baruah', 'Nayak', 'Rajbongshi', 'Mishra', 'Pillai', 'Gogoi', 'Paswan']


def spell(w, rnd):
    i = rnd.randrange(1, len(w) - 1)
    op = rnd.choice('dsi')
    if op == 'd':
        return w[:i] + w[i + 1:]
    if op == 's':
        return w[:i] + rnd.choice('aeiouy') + w[i + 1:]
    return w[:i] + rnd.choice('aeh') + w[i:]


def variant(kind, f, l, dob, rnd):
    d = dt.date.fromisoformat(dob)
    if kind == 'exact':
        return '%s %s' % (f, l), dob
    if kind == 'spelling':
        return rnd.choice(['%s %s' % (spell(f, rnd), l), '%s %s' % (f, spell(l, rnd)), '%s %s' % (f, l)]), dob
    if kind == 'order+middle':
        return rnd.choice(['%s %s' % (l, f), '%s Kumar %s' % (f, l), '%s. %s' % (l[0], f), '%s %s' % (f, l)]), dob
    if kind == 'dob-typo':
        swap = dt.date(d.year, d.day, d.month) if d.day <= 12 else d
        dd = rnd.choice([d + dt.timedelta(days=1), d - dt.timedelta(days=1), swap, d])
        return '%s %s' % (f, l), dd.isoformat()
    if kind == 'spelling+dob':
        n, _ = variant('spelling', f, l, dob, rnd)
        _, b = variant('dob-typo', f, l, dob, rnd)
        return n, b


def inject(rows, lab, kind, days, n=10, seed=3):
    rows, lab = [dict(r) for r in rows], dict(lab)
    it, rnd = singles(rows, lab, seed)
    for g in range(n):
        f, l = FIRST[g], LAST[g]
        dob = '19%d-%02d-%02d' % (70 + g, 1 + g, 3 + 2 * g)
        t0 = dt.datetime(2026, 9, 5) + dt.timedelta(days=rnd.uniform(0, 70))
        for k in range(rnd.randint(4, 6)):
            x = next(it)
            x['name'], x['dob'] = variant(kind, f, l, dob, rnd)
            x['ts'] = min(END, t0 + dt.timedelta(days=rnd.uniform(0, days))).isoformat(timespec='seconds')
            lab[x['application_id']] = 'OP%02d' % g
    return rows, lab

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True, help='core.py of the detector after Task 13')
    ap.add_argument('--work', required=True, help='folder where eval/run_suite.py built the datasets')
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location('core_task13', a.baseline)
    OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
    mods = {'task13': OLD, 'after': C}
    agg = collections.defaultdict(lambda: collections.defaultdict(list))
    for d in ['d7', 'd11', 'f101', 'f202']:
        rows, lab, fam = load(os.path.join(a.work, d))
        for kind in ['exact', 'spelling', 'order+middle', 'dob-typo', 'spelling+dob']:
            for days in (3, 21):
                rr, lb = inject(rows, lab, kind, days)
                for n, m in mods.items():
                    out = m.detect([dict(r) for r in rr])
                    agg[(kind, days, d[0])][n].append(evaluate(rr, lb, [o[0] for o in out], [o[1] for o in out],
                                                                 subset={'OP%02d' % k for k in range(10)}))
    mean = lambda L, k: sum(x[k] for x in L) / len(L)  # noqa: E731
    print('variant days profile: total / identity app recall / identity ring recall')
    for key, vs in sorted(agg.items()):
        print('%-14s %3d %s  ' % key + ' | '.join('%s %5.1f %.2f %.2f' % (
            n, mean(L, 'total'), mean(L, 'sub_rec'), mean(L, 'sub_rr')) for n, L in vs.items()))
