#!/usr/bin/env python3
"""Analyst ring view: one offline HTML page, one screen per flagged ring, readable by a non-expert in 30 seconds.

    python tools/ring_view.py --input testcases/applications.csv --out ring_view.html
    python tools/ring_view.py --input applications.csv --scores scores_explained.csv --out ring_view.html
    python tools/ring_view.py --input testcases/applications.csv --labels testcases/labels.csv \
        --families eval/testcases_families.csv --out ring_view.html     # also show the answer (test data only)

Reads the applications and either runs the frozen detector in-process or reads `run.py --explain` output. Writes
one self-contained HTML file: no network, no external fonts or scripts. Each ring's screen shows, top to bottom:
  1. one sentence saying what the ring is, and the risk score;
  2. the detector's reasons, in plain language;
  3. a picture: every application in the ring on the left, linked to the phones, SIMs and bank accounts it shares
     with other applications of the ring on the right (identifiers nobody else in the ring uses are left out);
  4. a suggested next step.
This is a display tool only. It never changes a score or a ring id.
"""
import argparse
import csv
import datetime as dt
import html
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from detector import core  # noqa: E402

KINDS = [  # (column, label, colour) in the order they are drawn, left to right
    ('device_id', 'Phone', '#1f5fbf'),
    ('sim_hash', 'SIM', '#7b3fbf'),
    ('payout_account_hash', 'Bank account', '#c0561a'),
]
SOFT_KINDS = [('ifsc', 'Bank branch', '#0f7a5a')]     # rings with nothing in common but branch and pin code
PERSON_KINDS = [('_person', 'Person', '#0f5f6b')]      # one identity used again and again, nothing else shared
PLURAL = {'Phone': 'Phones', 'SIM': 'SIMs', 'Bank account': 'Bank accounts', 'Bank branch': 'Bank branches',
          'Person': 'People'}
LOWER = {'Phone': ('phone', 'phones'), 'SIM': ('SIM', 'SIMs'), 'Bank account': ('bank account', 'bank accounts')}
ROW_H = 30
MAX_ROWS = 40


def esc(s):
    return html.escape(str(s), quote=True)


def read(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def rupees(x):
    x = int(round(x))
    if x >= 100000:
        return '₹%.1f lakh' % (x / 100000.0)
    s = str(x)
    if len(s) > 3:          # Indian grouping: 12,34,567
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        parts.insert(0, head)
        s = ','.join(p for p in parts if p) + ',' + tail
    return '₹' + s


def duration(h):
    if h < 1:
        return '%d minutes' % max(1, round(h * 60))
    if h < 48:
        return '%d hours' % round(h)
    return '%d days' % round(h / 24)


def score_rows(rows, scores_path):
    if scores_path:
        by_id = {r['application_id']: r for r in read(scores_path)}
        return [(float(by_id[r['application_id']]['fraud_score']), by_id[r['application_id']]['ring_id'],
                 by_id[r['application_id']].get('reasons', '')) for r in rows]
    return core.detect([dict(r) for r in rows])


def build_rings(rows, res):
    norm = []
    for r in rows:
        r = dict(r)
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            r[k] = (r.get(k) or '').strip().lower()
        norm.append(r)
    person = core.resolve_people(norm)
    ts = [core.parse_ts(r['ts']) for r in norm]
    use = defaultdict(lambda: defaultdict(int))        # how many applications in the whole file use each value
    for r in norm:
        for k, _, _ in KINDS:
            use[k][r[k]] += 1
    groups = defaultdict(list)
    for i, (s, g, _) in enumerate(res):
        if g:
            groups[g].append(i)
    rings = []
    for g, idx in groups.items():
        idx.sort(key=lambda i: ts[i])
        reasons = []
        for i in idx:
            for part in (res[i][2] or '').split('; '):
                if part and part not in reasons:
                    reasons.append(part)
        rings.append({'id': g, 'idx': idx, 'score': max(res[i][0] for i in idx), 'reasons': reasons})
    rings.sort(key=lambda x: (-x['score'], -len(x['idx']), x['id']))
    return norm, person, ts, use, rings


def describe(ring, norm, person, ts, shared):
    idx = ring['idx']
    people = len({person[i] for i in idx})
    hours = (ts[idx[-1]] - ts[idx[0]]).total_seconds() / 3600
    amount = sum(float(norm[i]['amount'] or 0) for i in idx)
    if people == 1:
        n_dev = len({norm[i]['device_id'] for i in idx})
        n_acc = len({norm[i]['payout_account_hash'] for i in idx})
        return ('%d applications in the name of one person within %s, from %d different phone%s into %d different '
                'bank account%s.' % (len(idx), duration(hours), n_dev, '' if n_dev == 1 else 's', n_acc,
                                     '' if n_acc == 1 else 's'), people, hours, amount)
    parts = ['%d applications by %d different people within %s' % (len(idx), people, duration(hours))]
    links = []
    for k, label, _ in KINDS:
        if shared[k]:
            n = len(shared[k])
            links.append('%d shared %s' % (n, LOWER[label][0 if n == 1 else 1]))
    if links:
        parts.append('linked by ' + ', '.join(links))
    elif shared.get('ifsc'):
        pins = sorted({norm[i]['pin_code'] for i in idx})
        parts.append('no phone, SIM or account in common, but the same bank branch and %s' % (
            'pin code %s' % pins[0] if len(pins) == 1 else 'nearby pin codes'))
    return ', '.join(parts) + '.', people, hours, amount


def shared_values(idx, norm, kinds):
    out = {}
    for k, _, _ in kinds:
        cnt = defaultdict(list)
        for i in idx:
            if norm[i][k]:
                cnt[norm[i][k]].append(i)
        out[k] = [v for v in sorted(cnt, key=lambda v: (-len(cnt[v]), min(cnt[v]))) if len(cnt[v]) >= 2]
    return out


def svg(ring, norm, person, ts, shared, kinds, use):
    idx = ring['idx'][:MAX_ROWS]
    pos = {i: 46 + n * ROW_H for n, i in enumerate(idx)}
    people_ids = {}
    for i in idx:
        people_ids.setdefault(person[i], len(people_ids) + 1)
    x_text, x_edge = 12, 440
    cols = [k for k, _, _ in kinds if shared.get(k)]
    col_x = {k: 540 + 160 * n for n, k in enumerate(cols)}
    width = max(540 + 160 * len(cols), 760)
    height = 46 + len(idx) * ROW_H + 10
    out = ['<svg viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="applications and what they share">'
           % (width, height, width, height)]
    out.append('<text x="%d" y="24" class="colhead">Application (time, applicant, pin code, amount)</text>' % x_text)
    for k, label, colour in kinds:
        if k in col_x:
            head = 'Same person' if k == '_person' else PLURAL[label] + ' shared'
            out.append('<text x="%d" y="24" class="colhead" fill="%s">%s</text>' % (col_x[k] - 10, colour, head))
    nodes = []
    for k, label, colour in kinds:
        if k not in col_x:
            continue
        placed = []
        for n, v in enumerate(shared[k]):
            members = [i for i in idx if (person[i] if k == '_person' else norm[i][k]) == v]
            if not members:
                continue
            y = sum(pos[i] for i in members) / len(members)
            for py in placed:                          # keep nodes at least one row apart
                if abs(y - py) < ROW_H:
                    y = py + ROW_H
            placed.append(y)
            outside = use[k][v] - sum(1 for i in ring['idx'] if norm[i][k] == v) if k in use else 0
            nodes.append((k, label, colour, n + 1, y, members, outside))
    for k, label, colour, num, y, members, outside in nodes:     # edges first, so nodes are drawn on top
        for i in members:
            out.append('<path d="M%d %d C %d %d, %d %d, %d %d" stroke="%s" class="edge"/>' % (
                x_edge, pos[i] - 4, x_edge + 60, pos[i] - 4, col_x[k] - 70, y - 4, col_x[k] - 8, y - 4, colour))
    for n, i in enumerate(idx):
        r = norm[i]
        y = pos[i]
        if n % 2 == 0:
            out.append('<rect x="0" y="%d" width="%d" height="%d" class="band"/>' % (y - 20, x_edge + 4, ROW_H))
        out.append('<text x="%d" y="%d" class="when">%s</text>' % (x_text, y, ts[i].strftime('%d %b %H:%M')))
        out.append('<text x="%d" y="%d" class="who">%s <tspan class="pid">P%d</tspan></text>' % (
            x_text + 98, y, esc(r['name'][:24]), people_ids[person[i]]))
        out.append('<text x="%d" y="%d" class="meta">%s</text>' % (x_text + 300, y, esc(r['pin_code'])))
        out.append('<text x="%d" y="%d" class="amt" text-anchor="end">%s</text>' % (
            x_edge - 8, y, rupees(float(r['amount'] or 0))))
        out.append('<circle cx="%d" cy="%d" r="4" class="dot"/>' % (x_edge, y - 4))
    for k, label, colour, num, y, members, outside in nodes:
        note = '%d apps' % len(members) + (' +%d outside' % outside if outside > 0 else '')
        name = {'Bank account': 'Account', 'Bank branch': 'Branch'}.get(label, label)
        if k == '_person':
            name, num = 'P%d' % people_ids[person[members[0]]], ''
        out.append('<rect x="%d" y="%d" width="142" height="24" rx="12" fill="%s"/>' % (col_x[k] - 10, y - 18,
                                                                                         colour))
        out.append('<text x="%d" y="%d" class="node">%s %s <tspan class="nodesub">%s</tspan></text>' % (
            col_x[k] + 2, y - 1, name, num, note))
    out.append('</svg>')
    out.append('<p class="more">P1, P2, … mark the same person: one person may appear with spelling variants of '
               'their name. "+N outside" means the phone, SIM or account is also used by N applications outside '
               'this ring.</p>')
    more = len(ring['idx']) - len(idx)
    if more > 0:
        out.append('<p class="more">and %d more applications in this ring (not drawn)</p>' % more)
    return '\n'.join(out)


def action(shared, people, ring):
    if people == 1:
        return ('Verify this person\'s identity before paying: the same name and date of birth applied %d times '
                'from different phones and bank accounts. Their identity may have been stolen.' % len(ring['idx']))
    if shared.get('payout_account_hash'):
        n = len(shared['payout_account_hash'])
        return ('Hold the payouts to the %s shown and review these %d applications together before paying any of them.'
                % ('bank account' if n == 1 else '%d bank accounts' % n, len(ring['idx'])))
    if shared.get('device_id') or shared.get('sim_hash'):
        return ('Review these %d applications together: call each applicant on a number that is not in this file '
                'before paying out.' % len(ring['idx']))
    return ('Review these %d applications together: check the accounts at this branch were not all opened '
            'recently by the same person.' % len(ring['idx']))


def ring_section(ring, norm, person, ts, use, truth):
    idx = ring['idx']
    shared = shared_values(idx, norm, KINDS)
    kinds = list(KINDS)
    people_n = len({person[i] for i in idx})
    if not any(shared.values()) and people_n < len(idx):
        cnt = defaultdict(int)
        for i in idx:
            cnt[person[i]] += 1
        shared['_person'] = sorted((p for p in cnt if cnt[p] >= 2), key=lambda p: -cnt[p])
        kinds += PERSON_KINDS
    elif not any(shared.values()):
        shared.update(shared_values(idx, norm, SOFT_KINDS))
        kinds += SOFT_KINDS
    headline, people, hours, amount = describe(ring, norm, person, ts, shared)
    risk = int(round(100 * ring['score']))
    chips = [('Risk', '%d%%' % risk), ('Applications', len(idx)), ('Different people', people),
             ('Asked in total', rupees(amount)), ('Time from first to last', duration(hours)),
             ('Pin codes', len({norm[i]['pin_code'] for i in idx}))]
    out = ['<section class="ring" id="%s">' % esc(ring['id'])]
    out.append('<div class="top"><div><div class="rid">Ring %s</div><h2>%s</h2></div>'
               '<div class="risk" style="--r:%d"><b>%d%%</b><span>risk</span></div></div>' % (
                   esc(ring['id']), esc(headline), risk, risk))
    out.append('<div class="chips">%s</div>' % ''.join('<div class="chip"><b>%s</b><span>%s</span></div>' % (
        esc(v), esc(k)) for k, v in chips[1:]))
    if ring['reasons']:
        out.append('<div class="why"><h3>Why it was flagged</h3><ul>%s</ul></div>' % ''.join(
            '<li>%s</li>' % esc(r[0].upper() + r[1:]) for r in ring['reasons']))
    out.append('<div class="pic">%s</div>' % svg(ring, norm, person, ts, shared, kinds, use))
    out.append('<div class="act"><b>Suggested next step.</b> %s</div>' % esc(action(shared, people, ring)))
    if truth is not None:
        out.append('<div class="truth">Test data only: %s</div>' % esc(truth))
    out.append('</section>')
    return '\n'.join(out)


def truth_note(ring, rows, labels, fams):
    lab = defaultdict(list)
    for i in ring['idx']:
        lab[labels.get(rows[i]['application_id'], '')].append(i)
    best, n = max(lab.items(), key=lambda kv: (len(kv[1]), kv[0]))
    if not best:
        return 'none of these applications is labelled as a ring member (a false alarm).'
    size = sum(1 for v in labels.values() if v == best)
    fam = fams.get(best, '')
    return '%d of these %d applications belong to labelled ring %s%s, which has %d members.' % (
        len(n), len(ring['idx']), best, ' (%s)' % fam if fam else '', size)


CSS = """
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;
color:#1d2430;background:#f4f5f7;display:flex;min-height:100vh}
nav{width:300px;flex:none;background:#fff;border-right:1px solid #dde1e7;
height:100vh;overflow:auto;position:sticky;top:0}
nav h1{font-size:17px;margin:16px 16px 4px}nav p{margin:0 16px 12px;color:#5b6575;font-size:13px}
nav a{display:block;padding:9px 16px;border-top:1px solid #eef0f3;color:inherit;text-decoration:none;font-size:13px}
nav a:hover{background:#f0f4fb}nav a b{display:inline-block;min-width:44px;color:#b3261e}
main{flex:1;padding:22px 28px;min-width:0}
.ring{display:none;background:#fff;border:1px solid #dde1e7;border-radius:14px;padding:22px 24px;max-width:1180px}
.ring:target{display:block}
.top{display:flex;justify-content:space-between;gap:20px;align-items:flex-start}
.rid{color:#5b6575;font-size:13px;letter-spacing:.04em;text-transform:uppercase}
h2{margin:4px 0 0;font-size:22px;line-height:1.3;font-weight:650}
.risk{flex:none;width:92px;height:92px;border-radius:50%;display:grid;place-content:center;text-align:center;
font-size:26px;font-weight:700;color:#b3261e;background:conic-gradient(#b3261e calc(var(--r)*1%),#f3d7d5 0)}
.risk{box-shadow:inset 0 0 0 9px #fff0}.risk span{display:block;font-size:12px;font-weight:500;color:#5b6575}
.risk{position:relative}
.risk::before{content:"";position:absolute;inset:9px;border-radius:50%;background:#fff;z-index:0}
.risk>*{position:relative}.risk{isolation:isolate}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
.chip{background:#f4f6f9;border-radius:10px;padding:8px 14px}.chip b{display:block;font-size:18px}
.chip span{font-size:12px;color:#5b6575}
.why h3{font-size:14px;margin:6px 0 4px;color:#5b6575;text-transform:uppercase;letter-spacing:.04em}
.why ul{margin:0 0 10px;padding-left:20px}.why li{margin:2px 0}
.pic{overflow-x:auto;border-top:1px solid #eef0f3;padding-top:8px}
svg text{font-size:13px;fill:#1d2430}.colhead{font-size:12px;font-weight:600;fill:#5b6575;text-transform:uppercase}
.when{fill:#5b6575;font-variant-numeric:tabular-nums}
.who{font-weight:600}.pid{fill:#8a93a3;font-weight:400;font-size:11px}
.meta{fill:#5b6575;font-variant-numeric:tabular-nums}.amt{font-variant-numeric:tabular-nums}
.band{fill:#f7f8fa}.edge{fill:none;stroke-width:1.6;opacity:.75}.dot{fill:#1d2430}
.node{fill:#fff;font-weight:600;font-size:12px}.nodesub{font-weight:400;opacity:.9}
.more{color:#5b6575;font-size:13px}
.act{margin-top:12px;background:#fff7e6;border:1px solid #f2d49b;border-radius:10px;padding:10px 14px}
.truth{margin-top:10px;font-size:13px;color:#5b6575;border-top:1px dashed #dde1e7;padding-top:8px}
.legend{font-size:12px;color:#5b6575;margin:0 16px 12px}.legend i{display:inline-block;width:10px;height:10px;
border-radius:50%;margin:0 4px 0 10px;vertical-align:-1px}
.empty{color:#5b6575}
@media print{nav{display:none}.ring{display:block;page-break-after:always;border:none}}
"""


def render(rows, res, labels=None, families=None, title='Flagged rings'):
    norm, person, ts, use, rings = build_rings(rows, res)
    fams = families or {}
    links = []
    for ring in rings:
        idx = ring['idx']
        people = len({person[i] for i in idx})
        links.append('<a href="#%s"><b>%d%%</b> %s · %d apps, %d %s</a>' % (
            esc(ring['id']), round(100 * ring['score']), esc(ring['id']), len(idx), people,
            'person' if people == 1 else 'people'))
    legend = ''.join('<i style="background:%s"></i>%s' % (c, l) for _, l, c in KINDS)
    sections = [ring_section(r, norm, person, ts, use,
                             truth_note(r, rows, labels, fams) if labels is not None else None) for r in rings]
    if not rings:
        sections = ['<p class="empty">No ring was flagged in this file.</p>']
    first = esc(rings[0]['id']) if rings else ''
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><style>%s</style></head>
<body><nav><h1>%s</h1><p>%d rings in %d applications, highest risk first. Click a ring to see it.</p>
<div class="legend">%s</div>%s</nav>
<main>%s</main>
<script>if(!location.hash&&%s)location.hash=%s;</script>
</body></html>
""" % (esc(title), CSS, esc(title), len(rings), len(rows), legend, '\n'.join(links), '\n'.join(sections),
       'true' if first else 'false', '"#%s"' % first if first else '""')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True, help='applications.csv')
    ap.add_argument('--scores', help='output of run.py --explain (default: run the detector here)')
    ap.add_argument('--labels', help='labels.csv, to show the answer under each ring (test data only)')
    ap.add_argument('--families', help='ring_id,family file to name the labelled ring\'s family')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    rows = read(a.input)
    res = score_rows(rows, a.scores)
    labels = {r['application_id']: r['ring_id'] for r in read(a.labels)} if a.labels else None
    fams = {r['ring_id']: r['family'] for r in read(a.families)} if a.families else None
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write(render(rows, res, labels, fams, title='Flagged rings · %s' % os.path.basename(a.input)))
    print('wrote %s' % a.out)


if __name__ == '__main__':
    main()
