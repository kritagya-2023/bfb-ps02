"""Task 4 false-positive probe: inject honest shared-SIM cases (households, recycled numbers) into an honest-only
copy of a default-profile dataset and compare two versions of the detector.

Usage: edit src / the two repo paths at the bottom, then: python eval/experiments/task4_shared_sim_probe.py
"""
# FP probe: inject honest shared-SIM cases into an honest-only copy of d7, compare old vs new detector
import collections, csv, random, subprocess, sys, datetime as dt
src = '/tmp/d7'
lab = {r['application_id'] for r in csv.DictReader(open(src + '/labels.csv'))}
rows = [r for r in csv.DictReader(open(src + '/applications.csv')) if r['application_id'] not in lab]
rnd = random.Random(1)
ts = lambda r: dt.datetime.fromisoformat(r['ts'])
cnt = collections.Counter()
for r in rows:
    for k in ('device_id', 'sim_hash', 'payout_account_hash'): cnt[(k, r[k])] += 1
    cnt[('n', r['name'], r['dob'])] += 1
singles = [r for r in rows if all(cnt[(k, r[k])] == 1 for k in ('device_id', 'sim_hash', 'payout_account_hash')) and cnt[('n', r['name'], r['dob'])] == 1]
rnd.shuffle(singles)
cases = {'household (same surname+pin, weeks apart)': [], 'recycled number (unrelated, weeks apart)': [],
         'household (same surname+pin, same day)': []}
used = 0
def pairs(k):
    global used
    out = []
    while len(out) < k:
        a, b = singles[used], singles[used + 1]; used += 2
        out.append((a, b))
    return out
for a, b in pairs(60):
    if abs((ts(a) - ts(b)).days) < 7: continue
    b['sim_hash'] = a['sim_hash']; b['pin_code'] = a['pin_code']; b['name'] = b['name'].split()[0] + ' ' + a['name'].split()[-1]
    cases['household (same surname+pin, weeks apart)'].append(b['application_id'])
for a, b in pairs(60):
    if abs((ts(a) - ts(b)).days) < 7: continue
    b['sim_hash'] = a['sim_hash']; cases['recycled number (unrelated, weeks apart)'].append(b['application_id'])
for a, b in pairs(30):
    b['sim_hash'] = a['sim_hash']; b['pin_code'] = a['pin_code']; b['name'] = b['name'].split()[0] + ' ' + a['name'].split()[-1]
    b['ts'] = (ts(a) + dt.timedelta(hours=3)).isoformat(); cases['household (same surname+pin, same day)'].append(b['application_id'])
with open('/tmp/t4/probe.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
for name, repo in (('before', '/tmp/oldrepo4'), ('after', '/home/user/bfb-ps02')):
    subprocess.run([sys.executable, repo + '/run.py', '--input', '/tmp/t4/probe.csv', '--output', '/tmp/t4/p.csv'], check=True)
    sc = {r['application_id']: r for r in csv.DictReader(open('/tmp/t4/p.csv'))}
    allhi = sum(1 for r in sc.values() if float(r['fraud_score']) >= 0.5)
    print(name, 'honest-only file, %d rows: score>=0.5: %d, with ring_id: %d' % (len(sc), allhi, sum(1 for r in sc.values() if r['ring_id'])))
    for c, ids in cases.items():
        s = [float(sc[i]['fraud_score']) for i in ids]
        print('   %-44s n=%2d  max score %.3f  flagged(>=0.5) %d' % (c, len(ids), max(s), sum(x >= .5 for x in s)))
