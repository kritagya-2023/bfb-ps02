"""Task 5: re-run the best candidates after injecting honest strangers who share a phone within a week.

Same usage as task5_rotation_experiment.py.
"""
import sys, os, random, collections, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from task5_rotation_experiment import *  # noqa: F401,F403
def inject(d, npairs, seed=2):
    rows, lab, fam = load(d)
    cnt = collections.Counter()
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'): cnt[(k, r[k])] += 1
    single = [r for r in rows if r['application_id'] not in lab and r['channel'] != 'web' and all(cnt[(k, r[k])] == 1 for k in ('device_id', 'sim_hash', 'payout_account_hash'))]
    rnd = random.Random(seed); rnd.shuffle(single)
    for j in range(0, 2 * npairs, 2):
        a, b = single[j], single[j + 1]
        b['device_id'] = a['device_id']
        b['ts'] = min(dt.datetime(2026, 11, 29, 23), dt.datetime.fromisoformat(a['ts']) + dt.timedelta(days=rnd.uniform(0.05, 7))).isoformat(timespec='seconds')
    return rows, lab, fam
for npairs in (0, 50, 150):
    print('== honest strangers sharing a phone within a week injected: %d pairs (%d rows)' % (npairs, 2 * npairs))
    data = {d: inject(d, npairs) for d in DATA}
    for name, prm, w in [('none', None, 0), ('C2_7d_w1.5', (2, 7), 1.5), ('C2_3d_w1.5', (2, 3), 1.5), ('C3_7d_w1.5', (3, 7), 1.5)]:
        C.group_features = BASE_GF if prm is None else make_gf(*prm); C.W['strangers_week'] = w; C.WHY['strangers_week'] = 'x'
        out = []
        for d in DATA:
            r, _ = evaluate(*data[d]); out.append('%s %.1f%s hi%d' % (os.path.basename(d), r['score'], ' rot%.2f' % r['rot_rec'] if 'rot_rec' in r else '', r['hon_hi']))
        print('  %-11s' % name, ' | '.join(out))
