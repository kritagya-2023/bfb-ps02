#!/usr/bin/env python3
"""Build the three animated SVGs shown in README.md from real repository data.

    python tools/make_readme_anims.py                 # writes docs/anim/*.svg
    python tools/make_readme_anims.py --check         # exit 1 if the committed SVGs are out of date

Everything shown is computed here, on `testcases/`, by the frozen detector (read-only, the same way
`tools/ring_view.py` uses it):
  * ring_forming.svg: a real ring the detector flags, chosen by a fixed rule (see `pick_hero`), drawn the way
    union-find sees it: applications in time order, each linked to the phones, SIMs and bank accounts it shares
    with another application of the ring, then the detector's own verdict and reasons.
  * pipeline.svg: the detector's stages, each with its real count on the test set.
  * scores.svg: our own evaluation on our test set with the organisers' scoring formula, against the organisers'
    baseline, and per attack family. It is labelled as our evaluation, not an official hackathon result.

The SVGs use CSS animations only (GitHub removes scripts from SVG images), loop or play once, honour
`prefers-reduced-motion` (the final frame is the static frame), and are byte-for-byte deterministic.
Standard library only. This is a documentation tool: it never changes a score or a ring id.
"""
import argparse
import csv
import html
import os
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from detector import core  # noqa: E402
from bfb_checker import score_ps02  # noqa: E402
import ring_view  # noqa: E402

OUT_DIR = os.path.join(ROOT, 'docs', 'anim')
DATA = os.path.join(ROOT, 'testcases')
FAMILIES = os.path.join(ROOT, 'eval', 'testcases_families.csv')
# designed after the detector was frozen (report/results.md, section 1): the detector never saw them
HELD_OUT = {'sim_swap_takeover', 'id_pack_mules', 'kyc_rental_agent'}

FONT = 'system-ui,-apple-system,&quot;Segoe UI&quot;,Roboto,&quot;Noto Sans&quot;,Helvetica,Arial,sans-serif'
INK, INK2, LINE, CARD = '#1d2430', '#5b6575', '#dde1e7', '#f4f6f9'
RED, RED_BG = '#b3261e', '#fdeceb'
KIND_COLOUR = {k: c for k, _, c in ring_view.KINDS}       # same colours as the analyst ring view
KIND_LABEL = {'device_id': 'Phone', 'sim_hash': 'SIM', 'payout_account_hash': 'Bank account'}
SERIES = ('#257de0', '#f47230')                             # recall, ring recall (validated categorical slots 1-2)
BASELINE = '#9aa3b2'


def esc(s):
    return html.escape(str(s), quote=True)


def read(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def pct(t, T):
    return '%.2f%%' % (100.0 * min(max(t, 0.0), T) / T)


class Timeline:
    """One @keyframes rule per animated element, all on the same looping clock of T seconds.

    Elements are visible by default; only the keyframes hide them. With reduced motion (or a renderer without
    CSS animation) every element therefore shows in its final state."""

    def __init__(self, T, loop=True):
        self.T, self.loop, self.rules = T, loop, []

    def _add(self, frames, cls):
        """Register one @keyframes rule; return the element's class and style attributes that run it."""
        name = 'k%d' % len(self.rules)
        self.rules.append('@keyframes %s{%s}' % (name, ''.join('%s{%s}' % (p, v) for p, v in frames)))
        return 'class="%s" style="animation:%s %.2fs linear %s"' % (cls, name, self.T,
                                                                     'infinite' if self.loop else '1 both')

    def fade(self, start, dur=0.45, cls='a'):
        """Hidden until `start`, fades in over `dur`, stays until the loop's fade-out."""
        T = self.T
        if not self.loop:
            frames = [('0%', 'opacity:0'), (pct(start, T), 'opacity:0'), (pct(start + dur, T), 'opacity:1'),
                      ('100%', 'opacity:1')]
        else:
            frames = [('0%', 'opacity:0'), (pct(start, T), 'opacity:0'), (pct(start + dur, T), 'opacity:1'),
                      (pct(T - 0.6, T), 'opacity:1'), ('100%', 'opacity:0')]
        return self._add(frames, cls)

    def draw(self, start, dur=0.5, cls='a'):
        """A path (pathLength=1) that draws itself from end to end."""
        T = self.T
        frames = [('0%', 'stroke-dashoffset:1'), (pct(start, T), 'stroke-dashoffset:1'),
                  (pct(start + dur, T), 'stroke-dashoffset:0')]
        frames += ([(pct(T - 0.6, T), 'stroke-dashoffset:0;opacity:1'), ('100%', 'stroke-dashoffset:0;opacity:0')]
                   if self.loop else [('100%', 'stroke-dashoffset:0')])
        return self._add(frames, cls)

    def grow(self, start, dur=0.8, cls='a'):
        """A bar that grows from its left edge (play-once charts)."""
        T = self.T
        frames = [('0%', 'transform:scaleX(0)'), (pct(start, T), 'transform:scaleX(0)'),
                  (pct(start + dur, T), 'transform:scaleX(1)'), ('100%', 'transform:scaleX(1)')]
        return self._add(frames, cls + ' grow')

    def glow(self, start, dur, cls='a'):
        """Highlight on for `dur` seconds from `start`, then off (looping)."""
        T = self.T
        frames = [('0%', 'opacity:0'), (pct(start, T), 'opacity:0'), (pct(start + 0.25, T), 'opacity:1'),
                  (pct(start + dur, T), 'opacity:1'), (pct(start + dur + 0.35, T), 'opacity:0'), ('100%', 'opacity:0')]
        return self._add(frames, cls)

    def move(self, start, dur, dx, cls='a'):
        """A dot that travels dx pixels to the right, visible only while moving."""
        T = self.T
        frames = [('0%', 'transform:translateX(0);opacity:0'), (pct(start, T), 'transform:translateX(0);opacity:0'),
                  (pct(start + 0.05, T), 'transform:translateX(0);opacity:1'),
                  (pct(start + dur, T), 'transform:translateX(%dpx);opacity:1' % dx),
                  (pct(start + dur + 0.05, T), 'transform:translateX(%dpx);opacity:0' % dx),
                  ('100%', 'transform:translateX(%dpx);opacity:0' % dx)]
        return self._add(frames, cls)

    def css(self):
        return '\n'.join(self.rules)


def document(w, h, title, desc, tl, body, extra_css=''):
    css = ('svg{fill:%s}text{font-family:%s}.grow{transform-box:fill-box;transform-origin:0 50%%}'
           '.edge{fill:none;stroke-width:2;stroke-dasharray:1 1;stroke-dashoffset:0}' % (INK, FONT)
           + extra_css + '\n' + tl.css()
           + '\n@media (prefers-reduced-motion:reduce){*{animation:none!important}}')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" '
            'aria-labelledby="t d">\n<title id="t">%s</title>\n<desc id="d">%s</desc>\n<style>\n%s\n</style>\n'
            '<rect x="0.5" y="0.5" width="%d" height="%d" rx="14" fill="#ffffff" stroke="%s"/>\n%s\n</svg>\n'
            % (w, h, w, h, esc(title), esc(desc), css, w - 1, h - 1, LINE, '\n'.join(body)))


# ---------------------------------------------------------------------------------------------------- data


def load():
    rows = read(os.path.join(DATA, 'applications.csv'))
    res = core.detect([dict(r) for r in rows])
    labels = {r['application_id']: r['ring_id'] for r in read(os.path.join(DATA, 'labels.csv'))}
    fams = {r['ring_id']: r['family'] for r in read(FAMILIES)}
    return rows, res, labels, fams


def pick_hero(rows, res, labels):
    """The clearest caught ring: the detector's ring matches one labelled ring exactly, every application is a
    different person, and it shares all three kinds of identifier (phone, SIM, bank account), so the picture shows
    the whole linking idea. Smallest such ring first (easiest to read), then highest score, then ring id."""
    norm, person, ts, use, rings = ring_view.build_rings(rows, res)
    size = Counter(labels.values())
    best = []
    for g in rings:
        ids = [rows[i]['application_id'] for i in g['idx']]
        lab = {labels.get(a, '') for a in ids}
        if len(lab) != 1 or '' in lab or size[lab.pop()] != len(ids):
            continue
        if len({person[i] for i in g['idx']}) != len(ids):
            continue
        shared = ring_view.shared_values(g['idx'], norm, ring_view.KINDS)
        if not all(shared[k] for k, _, _ in ring_view.KINDS):
            continue
        best.append((len(ids), -g['score'], g['id'], g))
    if not best:
        raise ValueError('no flagged ring matches a labelled ring exactly with a shared phone, SIM and account')
    best.sort(key=lambda x: x[:3])
    g = best[0][3]
    return g, norm, person, ts, labels[rows[g['idx'][0]]['application_id']]


def pipeline_counts(rows, res):
    """Counts for each stage, recomputed exactly as `core.detect` does (same preprocessing, same link keys)."""
    work = [dict(r) for r in rows]
    for r in work:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            r[k] = (r.get(k) or '').strip().lower()
    for r, t in zip(work, core.orient_names(work)):
        r['_name_tok'] = t
    person = core.resolve_people(work)
    ts = [core.parse_ts(r['ts']) for r in work]
    uf = core.UF(len(work))
    first = {}
    for i, key in core.link_keys(work, person, ts):
        if key in first:
            uf.union(i, first[key])
        else:
            first[key] = i
    comps = Counter(uf.find(i) for i in range(len(work)))
    weights = [w for f, w, _ in core.SCORE_RULES if f != 'base']
    ring_ids = {g for _, g, _ in res if g}
    return {'apps': len(rows), 'people': len(set(person)),
            'groups': sum(1 for n in comps.values() if n >= 2),
            'rules': len(weights), 'rules_up': sum(1 for w in weights if w > 0),
            'rules_down': sum(1 for w in weights if w < 0),
            'rings': len(ring_ids), 'flagged_apps': sum(1 for _, g, _ in res if g)}


def evaluation(rows, res, labels, fams):
    """Our detector and the organisers' baseline on testcases/, with the checker's own scoring function."""
    rings = defaultdict(set)
    for a, g in labels.items():
        rings[g].add(a)
    ours = [{'application_id': r['application_id'], 'fraud_score': s, 'ring_id': g} for r, (s, g, _) in zip(rows, res)]
    ours_total, ours_parts = score_ps02(rings, ours)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'baseline.csv')
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'baseline_run.py'), '--input',
                        os.path.join(DATA, 'applications.csv'), '--output', out], check=True)
        base = [{'application_id': r['application_id'], 'fraud_score': float(r['fraud_score']),
                 'ring_id': r['ring_id']} for r in read(out)]
    base_total, base_parts = score_ps02(rings, base)
    sys.path.insert(0, os.path.join(ROOT, 'eval'))
    from evaluate import family_table   # noqa: E402  (same per-family table as eval/evaluate.py)
    table = family_table(rings, fams, [{'application_id': r['application_id'], 'fraud_score': r['fraud_score'],
                                        'ring_id': r['ring_id']} for r in ours])
    return {'ours': (ours_total, ours_parts), 'baseline': (base_total, base_parts), 'families': table,
            'n_apps': len(rows), 'n_rings': len(rings)}


# ---------------------------------------------------------------------------------------------------- hero


def ring_forming_svg(g, norm, person, ts, label, fams):
    idx = g['idx']
    n = len(idx)
    W, LEFT, RIGHT = 960, 120, 24
    step = (W - LEFT - RIGHT) / n
    cw = min(140, step - 8)
    cx = {i: LEFT + step * (k + 0.5) for k, i in enumerate(idx)}
    t_app = {i: 0.6 + 1.1 * k for k, i in enumerate(idx)}
    CARD_Y, CARD_H = 104, 70
    shared = ring_view.shared_values(idx, norm, ring_view.KINDS)
    kinds = [k for k, _, _ in ring_view.KINDS if shared[k]]
    row_y = {k: 238 + 52 * r for r, k in enumerate(kinds)}
    t_end = 0.6 + 1.1 * n + 0.3
    T = t_end + 4.5
    tl = Timeline(T)
    body = []
    risk = int(round(100 * g['score']))
    body.append('<text x="24" y="38" font-size="19" font-weight="700">One ring, found by linking what applications '
                'share</text>')
    body.append('<text x="24" y="62" font-size="13" fill="%s">A real ring from our test set (testcases/), drawn '
                'from the frozen detector\'s own output. Applications arrive in time order.</text>' % INK2)
    # time axis
    body.append('<path d="M%d 86 H%d" stroke="%s" stroke-width="1.5"/>' % (LEFT, W - RIGHT - 32, LINE))
    body.append('<path d="M%d 82 L%d 86 L%d 90" fill="none" stroke="%s" stroke-width="1.5"/>' % (
        W - RIGHT - 38, W - RIGHT - 30, W - RIGHT - 38, INK2))
    body.append('<text x="24" y="90" font-size="11" font-weight="600" fill="%s">TIME</text>' % INK2)
    body.append('<text x="24" y="%d" font-size="11" font-weight="600" fill="%s">APPLICATION</text>' % (
        CARD_Y + 28, INK2))
    for k in kinds:
        body.append('<text x="24" y="%d" font-size="11" font-weight="600" fill="%s">%s</text>' % (
            row_y[k] + 4, KIND_COLOUR[k], KIND_LABEL[k].upper().replace('BANK ', '')))
    # identifier nodes: shown when the second application using them arrives (that is when union-find links)
    nodes = []
    for k in kinds:
        placed = []
        for num, v in enumerate(shared[k], 1):
            members = [i for i in idx if norm[i][k] == v]
            x = sum(cx[i] for i in members) / len(members)
            for px in sorted(placed):
                if abs(x - px) < 100:
                    x = px + 100
            placed.append(x)
            nodes.append((k, num, x, row_y[k], members, t_app[members[1]] + 0.35))
    for k, num, x, y, members, t in nodes:          # edges under cards and nodes
        for i in members:
            x0, y0, y1 = cx[i], CARD_Y + CARD_H, y - 12
            body.append('<path pathLength="1" %s d="M%.1f %d C %.1f %d, %.1f %d, %.1f %d" stroke="%s"/>'
                        % (tl.draw(t, 0.55, 'edge'), x0, y0, x0, y0 + 40, x, y1 - 40, x, y1, KIND_COLOUR[k]))
    for k, i in enumerate(idx):
        r = norm[i]
        x = cx[i] - cw / 2
        body.append('<g %s>' % tl.fade(t_app[i]))
        body.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="9" fill="%s" stroke="%s"/>' % (
            x, CARD_Y, cw, CARD_H, CARD, LINE))
        body.append('<text x="%.1f" y="%d" font-size="11" fill="%s">%s</text>' % (
            x + 10, CARD_Y + 19, INK2, ts[i].strftime('%d %b %H:%M')))
        body.append('<text x="%.1f" y="%d" font-size="13" font-weight="650">%s</text>' % (
            x + 10, CARD_Y + 38, esc(r['name'][:17])))
        body.append('<text x="%.1f" y="%d" font-size="11" fill="%s">pin %s</text>' % (
            x + 10, CARD_Y + 57, INK2, esc(r['pin_code'])))
        body.append('<text x="%.1f" y="%d" font-size="11" font-weight="600" text-anchor="end">%s</text>' % (
            x + cw - 9, CARD_Y + 57, esc(ring_view.rupees(float(r['amount'] or 0)))))
        body.append('<circle cx="%.1f" cy="%d" r="3.5" fill="%s"/></g>' % (cx[i], CARD_Y + CARD_H, INK))
    for k, num, x, y, members, t in nodes:
        body.append('<g %s><rect x="%.1f" y="%d" width="92" height="24" rx="12" fill="%s"/>'
                    '<text x="%.1f" y="%d" font-size="12" font-weight="600" fill="#ffffff" text-anchor="middle">'
                    '%s %d</text></g>' % (tl.fade(t, 0.35), x - 46, y - 12, KIND_COLOUR[k], x, y + 4,
                                          {'Bank account': 'Account'}.get(KIND_LABEL[k], KIND_LABEL[k]), num))
    # verdict: the ring outline and the detector's own reasons
    bottom = max(row_y.values()) + 26
    body.append('<rect %s x="%d" y="%d" width="%d" height="%d" rx="14" fill="none" stroke="%s" '
                'stroke-width="2" stroke-dasharray="7 5"/>' % (tl.fade(t_end, 0.5), LEFT - 6, CARD_Y - 10,
                                                                W - LEFT - RIGHT + 10, bottom - CARD_Y + 10, RED))
    vy = bottom + 18
    counts = ', '.join('%d shared %s' % (len(shared[k]), ring_view.LOWER[KIND_LABEL[k]][len(shared[k]) > 1])
                       for k in kinds)
    people = len({person[i] for i in idx})
    reasons = g['reasons'][:3]
    vh = 74 + 20 * len(reasons)
    body.append('<g %s>' % tl.fade(t_end + 0.3, 0.5))
    body.append('<rect x="24" y="%d" width="%d" height="%d" rx="12" fill="%s"/>' % (vy, W - 48, vh, RED_BG))
    body.append('<text x="44" y="%d" font-size="17" font-weight="700" fill="%s">Flagged: ring %s · risk %d%%</text>'
                % (vy + 30, RED, esc(g['id']), risk))
    body.append('<text x="44" y="%d" font-size="13.5">%d applications by %d different people, linked by %s. '
                'The detector\'s top reasons:</text>' % (vy + 54, n, people, counts))
    for k, why in enumerate(reasons):
        body.append('<text x="56" y="%d" font-size="13">• %s</text>' % (vy + 78 + 20 * k, esc(why[0].upper() + why[1:])))
    body.append('</g>')
    H = vy + vh + 40
    body.append('<text x="24" y="%d" font-size="11.5" fill="%s">Test data check: these %d applications are exactly '
                'labelled ring %s (%s). The ring is chosen by a fixed rule in tools/make_readme_anims.py.</text>'
                % (H - 16, INK2, n, esc(label), esc(fams.get(label, '?'))))
    title = 'Ring %s: %d applications linked through shared phones, SIMs and bank accounts' % (g['id'], n)
    desc = ('Animation: %d applications from different people appear in time order; each shared phone, SIM or bank '
            'account links two of them, and the detector flags the chain as one ring with risk %d%%.' % (n, risk))
    return document(W, H, title, desc, tl, body)


# ---------------------------------------------------------------------------------------------------- pipeline


def pipeline_svg(c):
    W, H = 960, 310
    stages = [
        ('1', 'Applications', '{:,}'.format(c['apps']), 'rows read from the CSV', 'phone, SIM, account, name'),
        ('2', 'Entity resolution', '{:,}'.format(c['people']), 'distinct people', 'fuzzy names + date of birth'),
        ('3', 'Link graph', '{:,}'.format(c['groups']), 'linked groups (2+ apps)', 'union-find on shared ids'),
        ('4', 'Score each group', '%d rules' % c['rules'], '%d raise, %d discount' % (c['rules_up'], c['rules_down']),
         'written weights, plain reasons'),
        ('5', 'Flag rings', '{:,}'.format(c['rings']), 'rings flagged', '%s applications' % '{:,}'.format(
            c['flagged_apps'])),
    ]
    tl = Timeline(9.0)
    body = ['<text x="24" y="38" font-size="19" font-weight="700">How the detector works</text>',
            '<text x="24" y="62" font-size="13" fill="%s">Five stages, standard library only. Numbers are the real '
            'counts on our 5,000-application test set (testcases/).</text>' % INK2]
    bw, gap, x0, y0, bh = 164, 25, 24, 92, 150
    for k, (num, name, big, small, how) in enumerate(stages):
        x = x0 + k * (bw + gap)
        t = 0.4 + 1.5 * k
        body.append('<rect x="%d" y="%d" width="%d" height="%d" rx="12" fill="%s" stroke="%s"/>' % (
            x, y0, bw, bh, CARD, LINE))
        body.append('<rect %s x="%d" y="%d" width="%d" height="%d" rx="12" fill="#eaf2fd" stroke="%s" '
                    'stroke-width="2"/>' % (tl.glow(t, 1.4), x, y0, bw, bh, SERIES[0]))
        body.append('<circle cx="%d" cy="%d" r="11" fill="%s"/><text x="%d" y="%d" font-size="12" font-weight="700" '
                    'fill="#ffffff" text-anchor="middle">%s</text>' % (x + 22, y0 + 24, INK, x + 22, y0 + 28, num))
        body.append('<text x="%d" y="%d" font-size="14" font-weight="700">%s</text>' % (x + 40, y0 + 29, esc(name)))
        body.append('<g %s><text x="%d" y="%d" font-size="25" font-weight="750" fill="%s">%s</text>'
                    '<text x="%d" y="%d" font-size="12" fill="%s">%s</text></g>' % (
                        tl.fade(t + 0.2, 0.4), x + 14, y0 + 78, RED if k == 4 else INK, esc(big), x + 14, y0 + 98,
                        INK2, esc(small)))
        body.append('<text x="%d" y="%d" font-size="11" fill="%s">%s</text>' % (x + 14, y0 + 134, INK2, esc(how)))
        if k < 4:
            ax = x + bw
            body.append('<path d="M%d %d H%d M%d %d L%d %d L%d %d" fill="none" stroke="%s" stroke-width="1.5"/>' % (
                ax + 2, y0 + bh / 2, ax + gap - 3, ax + gap - 8, y0 + bh / 2 - 4, ax + gap - 3, y0 + bh / 2,
                ax + gap - 8, y0 + bh / 2 + 4, INK2))
            body.append('<circle %s cx="%d" cy="%d" r="4" fill="%s"/>' % (
                tl.move(t + 1.0, 0.5, gap - 8), ax + 3, y0 + bh / 2, SERIES[0]))
    body.append('<text x="24" y="%d" font-size="12" fill="%s">Stage 4 discounts honest sharing (families, '
                'households, village web terminals) and runs a second pass for rings that share</text>' % (H - 40, INK2))
    body.append('<text x="24" y="%d" font-size="12" fill="%s">no phone, SIM or account (same bank branch and pin '
                'code). Every rule and weight is listed in SCORE_RULES in detector/core.py.</text>' % (H - 22, INK2))
    return document(W, H, 'How the detector works: five stages',
                    'Animation: each stage lights up in turn: %s applications, %s people, %s linked groups, %d scoring '
                    'rules, %d rings flagged.' % ('{:,}'.format(c['apps']), '{:,}'.format(c['people']),
                                                  '{:,}'.format(c['groups']), c['rules'], c['rings']), tl, body)


# ---------------------------------------------------------------------------------------------------- scores


def scores_svg(ev):
    W = 960
    tl = Timeline(4.5, loop=False)
    ours, base = ev['ours'][0], ev['baseline'][0]
    body = ['<text x="24" y="38" font-size="19" font-weight="700">Our evaluation on our own test set</text>',
            '<text x="24" y="62" font-size="13" fill="%s">testcases/: %s applications, %d labelled rings, scored with '
            'the organisers\' checker formula. This is not an official hackathon result.</text>' % (
                INK2, '{:,}'.format(ev['n_apps']), ev['n_rings'])]
    # overall score
    LX, BX, BW = 24, 210, 640
    body.append('<text x="%d" y="100" font-size="12" font-weight="600" fill="%s">OVERALL SCORE (0-100)</text>' % (
        LX, INK2))
    for k, (name, v, col) in enumerate([('Our detector', ours, SERIES[0]), ('Organisers\' baseline', base, BASELINE)]):
        y = 116 + 34 * k
        body.append('<text x="%d" y="%d" font-size="14" font-weight="%s">%s</text>' % (
            LX, y + 17, 700 if k == 0 else 400, esc(name)))
        body.append('<rect x="%d" y="%d" width="%d" height="24" rx="4" fill="%s"/>' % (BX, y, BW, CARD))
        body.append('<rect %s x="%d" y="%d" width="%.1f" height="24" rx="4" fill="%s"/>' % (
            tl.grow(0.2 + 0.3 * k, 1.0), BX, y, BW * v / 100.0, col))
        body.append('<text %s x="%.1f" y="%d" font-size="14" font-weight="700">%.1f</text>' % (
            tl.fade(1.2 + 0.3 * k, 0.4), BX + BW * v / 100.0 + 8, y + 17, v))
    p = ev['ours'][1]
    body.append('<text x="%d" y="208" font-size="12" fill="%s">Our parts: recall at 2%% false-positive rate %.3f · ring '
                'precision %.3f · ring recall %.3f (score = 50 × recall + 25 × precision + 25 × ring recall)</text>' % (
                    LX, INK2, p['recall_at_2pct_fpr'], p['ring_precision'], p['ring_recall']))
    # per family
    y0 = 252
    body.append('<text x="%d" y="%d" font-size="12" font-weight="600" fill="%s">PER ATTACK FAMILY</text>' % (
        LX, y0, INK2))
    for k, (lab, col) in enumerate([('Recall at 2% FPR', SERIES[0]), ('Ring recall (Jaccard ≥ 0.5)', SERIES[1])]):
        lx = BX + 230 * k
        body.append('<rect x="%d" y="%d" width="12" height="12" rx="3" fill="%s"/><text x="%d" y="%d" font-size="12">'
                    '%s</text>' % (lx, y0 - 10, col, lx + 18, y0, esc(lab)))
    body.append('<text x="%d" y="%d" font-size="12" fill="%s" text-anchor="end">held out = designed after the '
                'detector was frozen</text>' % (W - 24, y0, INK2))
    fams = sorted(ev['families'], key=lambda r: (r[0] in HELD_OUT, r[0]))
    FB = 560
    for k, (fam, nr, nm, rec, rr) in enumerate(fams):
        y = y0 + 20 + 40 * k
        body.append('<text x="%d" y="%d" font-size="13" font-weight="600">%s</text>' % (LX, y + 15, esc(fam)))
        if fam in HELD_OUT:
            body.append('<rect x="%d" y="%d" width="62" height="18" rx="9" fill="%s"/><text x="%d" y="%d" '
                        'font-size="11" font-weight="600" fill="%s" text-anchor="middle">held out</text>' % (
                            LX, y + 20, '#fff4df', LX + 31, y + 33, '#8a5a00'))
        for j, (v, col) in enumerate([(rec, SERIES[0]), (rr, SERIES[1])]):
            by = y + 2 + 16 * j
            body.append('<rect x="%d" y="%d" width="%d" height="13" rx="3" fill="%s"/>' % (BX, by, FB, CARD))
            if v > 0:
                body.append('<rect %s x="%d" y="%d" width="%.1f" height="13" rx="3" fill="%s"/>' % (
                    tl.grow(1.0 + 0.12 * k, 0.8), BX, by, FB * v, col))
            body.append('<text %s x="%.1f" y="%d" font-size="12" font-weight="600">%.2f</text>' % (
                tl.fade(1.8 + 0.12 * k, 0.4), BX + FB * v + 8, by + 11, v))
        body.append('<text x="%d" y="%d" font-size="11" fill="%s" text-anchor="end">%d rings, %d apps</text>' % (
            W - 24, y + 22, INK2, nr, nm))
    H = y0 + 20 + 40 * len(fams) + 30
    body.append('<text x="24" y="%d" font-size="11.5" fill="%s">Computed by tools/make_readme_anims.py with the '
                'checker\'s score_ps02 and eval/evaluate.py\'s family table. Full tables: report/results.md.</text>' % (
                    H - 14, INK2))
    desc = ('Bar chart. Our detector scores %.1f out of 100 on our own test set against %.1f for the organisers\' '
            'baseline. Per family recall and ring recall: %s.' % (ours, base, '; '.join(
                '%s %.2f and %.2f' % (f, a, b) for f, _, _, a, b in fams)))
    return document(W, H, 'Our evaluation on our own test set (not an official result)', desc, tl, body)


# ---------------------------------------------------------------------------------------------------- main


def build():
    rows, res, labels, fams = load()
    g, norm, person, ts, label = pick_hero(rows, res, labels)
    return {'ring_forming.svg': ring_forming_svg(g, norm, person, ts, label, fams),
            'pipeline.svg': pipeline_svg(pipeline_counts(rows, res)),
            'scores.svg': scores_svg(evaluation(rows, res, labels, fams))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=OUT_DIR)
    ap.add_argument('--check', action='store_true', help='compare with the files in --out instead of writing')
    a = ap.parse_args()
    files = build()
    stale = []
    for name, text in files.items():
        p = os.path.join(a.out, name)
        if a.check:
            old = open(p, encoding='utf-8').read() if os.path.exists(p) else None
            if old != text:
                stale.append(name)
            continue
        os.makedirs(a.out, exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        print('wrote %s (%.1f KB)' % (os.path.relpath(p, ROOT), len(text.encode('utf-8')) / 1024))
    if stale:
        print('out of date: %s (run python tools/make_readme_anims.py)' % ', '.join(stale))
        sys.exit(1)


if __name__ == '__main__':
    main()
