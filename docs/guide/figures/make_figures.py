#!/usr/bin/env python3
"""Draw every figure of the beginner guide as a standalone SVG (standard library only).

    python docs/guide/figures/make_figures.py      # rewrites docs/guide/figures/*.svg

All numbers are hard-coded from runs of the frozen detector (commit 73a9190) on 15 Dec 2026, or copied from the task
write-ups in eval/experiments/; each figure function says where its numbers come from. Documentation only.
"""
import os
from html import escape

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = "Inter, 'DejaVu Sans', Arial, sans-serif"
INK, MUTED, LINE, BG = '#1d2430', '#5b6576', '#c9d1dd', '#f6f8fb'
BLUE, BLUE_L = '#257de0', '#e8f1fc'
ORANGE, ORANGE_L = '#e8641f', '#fdeee6'
GREEN, GREEN_L = '#0a7d1f', '#e6f4e9'
RED, RED_L = '#c62828', '#fdecec'
AMBER, AMBER_L = '#a35f00', '#fff3e0'
VIOLET, VIOLET_L = '#5a3fd0', '#efebfc'
GREY_L = '#eef1f5'


def svg(w, h, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="%s">\n'
            '<rect width="100%%" height="100%%" fill="white"/>\n%s\n</svg>\n' % (w, h, w, h, FONT, body))


def text(x, y, s, size=15, fill=INK, anchor='start', weight='normal', italic=False):
    st = ' font-style="italic"' if italic else ''
    return '<text x="%.1f" y="%.1f" font-size="%s" fill="%s" text-anchor="%s" font-weight="%s"%s>%s</text>' % (
        x, y, size, fill, anchor, weight, st, escape(s))


def lines(x, y, rows, size=15, fill=INK, anchor='start', weight='normal', gap=None):
    gap = gap or size * 1.3
    return '\n'.join(text(x, y + i * gap, r, size, fill, anchor, weight) for i, r in enumerate(rows))


def box(x, y, w, h, fill='white', stroke=LINE, r=8, sw=1.5, dash=None):
    d = ' stroke-dasharray="%s"' % dash if dash else ''
    return '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%s" fill="%s" stroke="%s" stroke-width="%s"%s/>' % (
        x, y, w, h, r, fill, stroke, sw, d)


def line(x1, y1, x2, y2, stroke=LINE, sw=1.5, dash=None, arrow=False):
    d = ' stroke-dasharray="%s"' % dash if dash else ''
    m = ' marker-end="url(#arr)"' if arrow else ''
    return '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s"%s%s/>' % (
        x1, y1, x2, y2, stroke, sw, d, m)


def circle(x, y, r, fill, stroke='white', sw=2):
    return '<circle cx="%.1f" cy="%.1f" r="%s" fill="%s" stroke="%s" stroke-width="%s"/>' % (x, y, r, fill, stroke, sw)


ARROW = ('<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker></defs>' % MUTED)


def person(x, y, fill, label=None, size=13):
    """a small person icon (head + shoulders) centred at x, top at y"""
    out = [circle(x, y + 9, 9, fill, 'white', 0),
           '<path d="M%.1f,%.1f a15,13 0 0 1 30,0 v4 h-30 z" fill="%s"/>' % (x - 15, y + 33, fill)]
    if label:
        out.append(text(x, y + 54, label, size, INK, 'middle'))
    return '\n'.join(out)


def phone(x, y, fill=INK, label=None):
    out = ['<rect x="%.1f" y="%.1f" width="22" height="38" rx="4" fill="%s"/>' % (x - 11, y, fill),
           '<rect x="%.1f" y="%.1f" width="16" height="26" rx="1.5" fill="white" opacity="0.85"/>' % (x - 8, y + 5)]
    if label:
        out.append(text(x, y + 55, label, 13, MUTED, 'middle'))
    return '\n'.join(out)


def bank(x, y, fill=ORANGE, label=None):
    out = ['<path d="M%.1f,%.1f l22,-12 l22,12 z" fill="%s"/>' % (x - 22, y + 12, fill),
           '<rect x="%.1f" y="%.1f" width="44" height="24" fill="%s" opacity="0.25"/>' % (x - 22, y + 13, fill)]
    for k in range(4):
        out.append('<rect x="%.1f" y="%.1f" width="5" height="20" fill="%s"/>' % (x - 17 + k * 10.5, y + 15, fill))
    out.append('<rect x="%.1f" y="%.1f" width="48" height="4" fill="%s"/>' % (x - 24, y + 36, fill))
    if label:
        out.append(text(x, y + 58, label, 13, MUTED, 'middle'))
    return '\n'.join(out)


# ---------------------------------------------------------------- section 1
def fig_problem():
    """Example C (honest Nayak family) and a payout-mule ring, from testcases/ (sections 11.1, 11.3)."""
    b = [ARROW]
    # left panel: honest family
    b.append(box(10, 10, 480, 380, GREEN_L, GREEN, 12))
    b.append(text(30, 45, 'HONEST: a family sharing one phone', 17, GREEN, weight='bold'))
    for i, (n, d) in enumerate([('Babita Nayak', '1 Sep'), ('Ramesh Nayak', '9 Sep'), ('Mukesh Nayak', '11 Sep')]):
        x = 95 + i * 150
        b.append(person(x, 70, GREEN, n))
        b.append(text(x, 142, d, 13, MUTED, 'middle'))
        b.append(line(x, 150, 250, 196, GREEN, 1.5, arrow=True))
    b.append(phone(250, 200, INK, 'one phone'))
    b.append(lines(30, 300, ['• same surname, same pin code', '• each has their own SIM and bank account',
                             '• applied days apart, small amounts'], 14.5))
    b.append(text(30, 372, 'Detector score: 0.008  (no ring)', 15, GREEN, weight='bold'))
    # right panel: payout mule ring
    b.append(box(510, 10, 480, 380, RED_L, RED, 12))
    b.append(text(530, 45, 'FRAUD: a payout-mule ring', 17, RED, weight='bold'))
    names = ['Vikram', 'Bhupen', 'Shabana', 'Rajesh', 'Usha']
    for i, n in enumerate(names):
        x = 565 + i * 92
        b.append(person(x, 70, RED, n, 12.5))
        b.append(phone(x, 135, '#6b7689'))
        b.append(line(x, 176, 750, 208, RED, 1.5, arrow=True))
    b.append(bank(750, 212, ORANGE, 'one mule account'))
    b.append(lines(530, 300, ['• 11 different people, 11 different phones', '• all paid into the SAME bank account',
                              '• all within 5 hours, high amounts'], 14.5))
    b.append(text(530, 372, 'Detector score: 0.99  (ring G00850)', 15, RED, weight='bold'))
    return svg(1000, 400, '\n'.join(b))


# ---------------------------------------------------------------- section 2
def fig_system():
    b = [ARROW]

    def node(x, y, w, h, title, sub, fill, stroke):
        return box(x, y, w, h, fill, stroke, 10) + text(x + w / 2, y + 28, title, 16, INK, 'middle', 'bold') + \
            lines(x + w / 2, y + 50, sub, 13, MUTED, 'middle')
    b.append(node(20, 30, 200, 95, 'Generator', ['gen/generate.py', '14 attack families'], VIOLET_L, VIOLET))
    b.append(node(270, 10, 190, 60, 'applications.csv', ['11 columns per row'], 'white', LINE))
    b.append(node(270, 90, 190, 60, 'labels.csv', ['the answers (rings)'], 'white', LINE))
    b.append(node(510, 20, 210, 120, 'Detector', ['run.py → detector/core.py', 'person matching, groups,', 'rules, scores'], BLUE_L, BLUE))
    b.append(node(770, 10, 210, 60, 'scores.csv', ['score + ring id per row'], 'white', LINE))
    b.append(node(770, 90, 210, 60, 'reasons.csv', ['--explain: plain reasons'], 'white', LINE))
    b.append(node(380, 215, 260, 100, 'Evaluation', ['evaluate.py, run_suite.py, lofo.py,', 'bfb_checker.py: official score,', 'per family, held out'], GREEN_L, GREEN))
    b.append(node(720, 215, 260, 100, 'Ring view', ['tools/ring_view.py', 'one offline HTML screen', 'per flagged ring'], ORANGE_L, ORANGE))
    b.append(line(220, 70, 268, 45, MUTED, 1.5, arrow=True))
    b.append(line(220, 90, 268, 115, MUTED, 1.5, arrow=True))
    b.append(line(460, 42, 508, 62, MUTED, 1.5, arrow=True))
    b.append(line(720, 55, 768, 42, MUTED, 1.5, arrow=True))
    b.append(line(720, 100, 768, 118, MUTED, 1.5, arrow=True))
    b.append(line(365, 150, 460, 212, MUTED, 1.5, arrow=True))
    b.append(line(820, 70, 560, 212, MUTED, 1.5, arrow=True))
    b.append(line(875, 150, 855, 212, MUTED, 1.5, arrow=True))
    b.append(text(20, 345, 'The organisers run only the blue box, on files they generate themselves. Everything else is how we built, tested and explained it.', 13.5, MUTED))
    return svg(1000, 360, '\n'.join(b))


def fig_timeline():
    """dates from git log; one box per commit group"""
    b = [ARROW]
    days = [('13 Dec', 20, 210), ('14 Dec', 230, 940), ('15 Dec', 950, 990)]
    b.append(line(20, 70, 985, 70, LINE, 3))
    for d, x0, x1 in days:
        b.append(text(x0, 30, d, 16, MUTED, weight='bold'))
        b.append(line(x0, 40, x0, 80, LINE, 1.5))
    items = [(45, 'v0', 'first draft', BLUE), (110, 'T1', 'tests', BLUE), (175, 'T2', '7-day window', BLUE),
             (255, 'T3', 'foreign data', BLUE), (315, 'T4', 'SIM rule', BLUE), (375, 'T5', 'strangers', BLUE),
             (435, 'T6', 'merge', BLUE), (495, 'T7', 'family burst', BLUE), (555, 'T8', 'cells', BLUE),
             (615, 'T9', 'suite', BLUE), (675, 'T10', 'names', BLUE), (735, 'T11', 'district', BLUE),
             (795, 'T12', 'guard', BLUE), (855, 'T13', 'hubs', BLUE), (915, 'T14', 'name order', RED)]
    for i, (x, t, s, c) in enumerate(items):
        b.append(circle(x, 70, 11, c))
        b.append(text(x, 104 if i % 2 == 0 else 126, t, 16, INK, 'middle', 'bold'))
        b.append(text(x, 143 if i % 2 == 0 else 165, s, 14, MUTED, 'middle'))
    b.append(box(845, 180, 145, 34, RED_L, RED, 6))
    b.append(text(917, 202, 'detector FROZEN', 14.5, RED, 'middle', 'bold'))
    b.append(line(915, 151, 915, 178, RED, 1.5, dash='4 3'))
    # after freeze
    b.append(box(250, 232, 740, 84, GREEN_L, GREEN, 8))
    b.append(text(266, 258, 'After the freeze (14–15 Dec), no detector changes:', 15.5, GREEN, weight='bold'))
    b.append(text(266, 283, 'leave-one-family-out test · 3 post-freeze families + harder test set', 14.5, INK))
    b.append(text(266, 304, 'ring view · memo · deck · Team ID', 14.5, INK))
    b.append(box(10, 232, 225, 84, BLUE_L, BLUE, 8))
    b.append(text(25, 258, 'Detector-building tasks', 15.5, BLUE, weight='bold'))
    b.append(text(25, 283, 'one approved task', 14.5, INK))
    b.append(text(25, 304, 'per commit', 14.5, INK))
    return svg(1000, 326, '\n'.join(b))


# ---------------------------------------------------------------- section 3
def fig_pipeline():
    """two columns: steps 0-4 build groups (left), 5-9 score, repair and output (right)."""
    b = [ARROW]
    steps = [
        ('0', 'Clean identifiers', ['trim and lower-case the device,', 'SIM and account ids'], 'v0', 'build'),
        ('1', 'Turn names round', ['which word is the surname?', '(counted over the whole file)'], 'Task 10', 'build'),
        ('2', 'Same person?', ['date-of-birth key + name match;', 'fuzzy matches only within 7 days'], 'v0, 2, 14', 'build'),
        ('3', 'Link keys', ['device, SIM, account and person link;', 'hubs and blanks link nothing; 21-day gap'], 'Task 13', 'build'),
        ('4', 'Union-find', ['linked applications become', 'one hard group'], 'v0', 'build'),
        ('5', 'Score each group', ['busy-district check; −4 + Σ weights', '→ sigmoid; ring id G if score ≥ 0.5'], 'v0 → 12', 'score'),
        ('6', 'Soft groups', ['rows with no ring id: group by (branch,', 'pin); 4+ people; ring id S if ≥ 0.5'], 'v0', 'repair'),
        ('7', 'Merge fragments', ['flagged pieces, same week, same shape', '→ one M ring id (scores unchanged)'], 'Task 6', 'repair'),
        ('8', 'Household cells', ['cells that start together with the same', 'rare amount → re-score, ring id H'], 'Task 8', 'repair'),
        ('9', 'Final score', ['score × 0.99 + tiny amount tie-breaker', '→ scores.csv'], 'v0', 'out'),
    ]
    col = {'build': (BLUE, BLUE_L, 'BUILD GROUPS'), 'score': (VIOLET, VIOLET_L, 'SCORE'),
           'repair': (ORANGE, ORANGE_L, 'REPAIR GROUPS'), 'out': (GREEN, GREEN_L, 'OUTPUT')}
    W, bw, h, gap, y0 = 1020, 420, 84, 16, 72
    xs = (52, 548)
    spans = {}
    for i, (n, t, sub, task, g) in enumerate(steps):
        x = xs[i // 5]
        y = y0 + (i % 5) * (h + gap)
        c, cl, _ = col[g]
        spans.setdefault(g, [x, y, y + h])[2] = y + h
        b.append(box(x, y, bw, h, cl, c, 9))
        b.append(circle(x + 27, y + 30, 16, c, 'white', 0))
        b.append(text(x + 27, y + 36, n, 16, 'white', 'middle', 'bold'))
        b.append(text(x + 54, y + 30, t, 18, INK, weight='bold'))
        b.append(lines(x + 54, y + 54, sub, 15, MUTED, gap=19))
        b.append(box(x + bw - 104, y + 11, 94, 26, 'white', c, 13, 1.2))
        b.append(text(x + bw - 57, y + 29, task, 13.5, c, 'middle', 'bold'))
        if i % 5 < 4:
            b.append(line(x + bw / 2, y + h, x + bw / 2, y + h + gap - 1, MUTED, 1.5, arrow=True))
    for g, (x, ya, yb) in spans.items():
        c, cl, lab = col[g]
        bx = x - 22 if x == xs[0] else x + bw + 14
        lx = bx - 12 if x == xs[0] else bx + 22
        b.append('<rect x="%.1f" y="%.1f" width="8" height="%.1f" rx="4" fill="%s"/>' % (bx, ya, yb - ya, c))
        b.append('<text x="%.1f" y="%.1f" font-size="13.5" fill="%s" font-weight="bold" text-anchor="middle" '
                 'transform="rotate(-90 %.1f %.1f)">%s</text>' % (lx, (ya + yb) / 2, c, lx, (ya + yb) / 2, lab))
    # input above the left column, connector from step 4 to step 5, output below the right column
    b.append(box(xs[0], 8, bw, 44, GREY_L, LINE, 8))
    b.append(text(xs[0] + bw / 2, 36, 'applications.csv (5,000 rows, 11 columns)', 16, INK, 'middle', 'bold'))
    b.append(line(xs[0] + bw / 2, 52, xs[0] + bw / 2, y0 - 2, MUTED, 1.5, arrow=True))
    yl = y0 + 5 * (h + gap) - gap
    mid = (xs[0] + bw + xs[1]) / 2
    b.append('<path d="M%.1f,%.1f V%.1f H%.1f V%.1f H%.1f V%.1f" fill="none" stroke="%s" stroke-width="1.5" '
             'marker-end="url(#arr)"/>' % (xs[0] + bw / 2, yl, yl + 18, mid, 34, xs[1] + bw / 2, y0 - 2, MUTED))
    b.append(line(xs[1] + bw / 2, yl, xs[1] + bw / 2, yl + 18, MUTED, 1.5, arrow=True))
    b.append(box(xs[1], yl + 20, bw, 44, GREY_L, LINE, 8))
    b.append(text(xs[1] + bw / 2, yl + 48, 'scores.csv  (+ reasons.csv)', 16, INK, 'middle', 'bold'))
    return svg(W, yl + 72, '\n'.join(b))


# ---------------------------------------------------------------- section 4
def fig_unionfind():
    b = [ARROW]
    pos = {'A': (90, 90), 'B': (250, 60), 'C': (410, 110), 'D': (600, 70), 'E': (760, 100), 'F': (900, 85)}
    b.append(box(40, 20, 430, 140, BLUE_L, BLUE, 14, 1.2, '6 4'))
    b.append(box(560, 20, 250, 140, VIOLET_L, VIOLET, 14, 1.2, '6 4'))
    b.append(box(860, 20, 85, 140, GREY_L, LINE, 14, 1.2, '6 4'))
    b.append(line(90, 90, 250, 60, BLUE, 3))
    b.append(text(160, 58, 'same phone', 15, BLUE, 'middle'))
    b.append(line(250, 60, 410, 110, ORANGE, 3))
    b.append(text(350, 70, 'same account', 15, ORANGE, 'middle'))
    b.append(line(600, 70, 760, 100, VIOLET, 3))
    b.append(text(680, 68, 'same SIM', 15, VIOLET, 'middle'))
    for k, (x, y) in pos.items():
        b.append(circle(x, y, 22, INK))
        b.append(text(x, y + 6, k, 17, 'white', 'middle', 'bold'))
    b.append(text(255, 150, 'Group 1: A, B, C', 16, BLUE, 'middle', 'bold'))
    b.append(text(685, 150, 'Group 2: D, E', 16, VIOLET, 'middle', 'bold'))
    b.append(text(902, 150, 'Group 3', 15, MUTED, 'middle', 'bold'))
    # parent array
    b.append(text(40, 205, 'Inside union-find: each node points to a parent; the root points to itself.', 15.5, INK))
    hdr = ['node', 'A', 'B', 'C', 'D', 'E', 'F']
    par = ['parent', 'A', 'A', 'A', 'D', 'D', 'F']
    for i, (h1, p1) in enumerate(zip(hdr, par)):
        x = 40 + i * 80
        b.append(box(x, 220, 78, 30, GREY_L if i == 0 else 'white', LINE, 0, 1))
        b.append(box(x, 250, 78, 30, GREY_L if i == 0 else 'white', LINE, 0, 1))
        b.append(text(x + 39, 241, h1, 15.5, INK, 'middle', 'bold' if i == 0 else 'normal'))
        b.append(text(x + 39, 271, p1, 15.5, BLUE if i and p1 == hdr[i] else INK, 'middle', 'bold' if i == 0 or p1 == hdr[i] else 'normal'))
    b.append(lines(615, 232, ['union(A, B): B now points to A', 'union(B, C): C joins A\'s group',
                              'find(C) → A, so A and C are together,', 'though they share nothing directly'], 15, MUTED, gap=19))
    return svg(960, 300, '\n'.join(b))


def fig_sigmoid():
    """points: real groups from testcases/ (sections 6.5 and 11); numbered markers, legend on the right."""
    import math
    W, H, L, PR, T, B = 1000, 440, 70, 610, 20, 62
    def X(v): return L + (v + 9) / 18 * (PR - L)
    def Y(s): return T + (1 - s) * (H - T - B)
    b = [ARROW]
    b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" opacity="0.6"/>' % (X(0), T, PR - X(0), H - T - B, RED_L))
    for s in (0, 0.25, 0.5, 0.75, 1.0):
        b.append(line(L, Y(s), PR, Y(s), '#e6e9ef', 1))
        b.append(text(L - 10, Y(s) + 5, '%.2f' % s, 14, MUTED, 'end'))
    for v in range(-8, 9, 4):
        b.append(text(X(v), H - B + 24, '%+d' % v if v else '0', 14, MUTED, 'middle'))
    b.append(line(L, H - B, PR, H - B, MUTED, 1.2))
    b.append(text((L + PR) / 2, H - 10, 'logit  (−4.0 + sum of rule weights)', 15, INK, 'middle'))
    b.append('<text x="20" y="%.1f" font-size="15" fill="%s" text-anchor="middle" transform="rotate(-90 20 %.1f)">score</text>' % ((T + H - B) / 2, INK, (T + H - B) / 2))
    b.append(line(X(0), T, X(0), H - B, RED, 1.5, '5 4'))
    b.append(text(X(0) + 10, Y(0.12), 'ring id given', 15, RED, weight='bold'))
    b.append(text(X(0) + 10, Y(0.12) + 19, '(score ≥ 0.5)', 14, RED))
    b.append(text(X(-8.6), T + 22, 'no ring id', 15, MUTED, weight='bold'))
    b.append(text(X(-8.6), T + 41, '(score below 0.5)', 14, MUTED))
    pts = ' '.join('%.1f,%.1f' % (X(v / 10), Y(1 / (1 + math.exp(-v / 10)))) for v in range(-90, 91))
    b.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="3"/>' % (pts, BLUE))
    marks = [(-4.8, 'honest family on one phone (Example C)', '−4.8 → 0.008', GREEN),
             (-4.0, 'missed local recruiter (Example E)', '−4.0 → 0.018', AMBER),
             (-1.4, 'one honest person, 2 accounts', '−1.4 → 0.198', GREEN),
             (0.0, 'the cut-off', '0 → exactly 0.5', INK),
             (3.6, 'sleeper ring, soft stage (Example F)', '+3.6 → 0.973', RED),
             (5.9, 'device farm (Example B)', '+5.9 → 0.997', RED),
             (7.7, 'payout-mule ring (Example A)', '+7.7 → 0.99955', RED)]
    lx = 650
    b.append(text(lx, T + 22, 'Real groups from our test set', 15.5, INK, weight='bold'))
    b.append(text(lx, T + 42, 'logit → score', 14, MUTED))
    for k, (v, lab, val, c) in enumerate(marks, 1):
        x, y = X(v), Y(1 / (1 + math.exp(-v)))
        b.append(circle(x, y, 11, c, 'white', 2))
        b.append(text(x, y + 5, str(k), 13, 'white', 'middle', 'bold'))
        ly = T + 78 + (k - 1) * 46
        b.append(circle(lx + 11, ly - 5, 11, c, 'white', 0))
        b.append(text(lx + 11, ly, str(k), 13, 'white', 'middle', 'bold'))
        b.append(text(lx + 30, ly, lab, 14.5, INK))
        b.append(text(lx + 30, ly + 19, val, 14, MUTED))
    return svg(W, H, '\n'.join(b))


def fig_jaccard():
    b = [ARROW]
    def ring_row(y, members, honest, title, verdict, ok):
        b.append(text(20, y - 8, title, 14.5, INK, weight='bold'))
        for i in range(6):
            x = 40 + i * 52
            c = RED if (i + 1) in members else '#d7dce4'
            b.append(circle(x, y + 22, 18, c))
            b.append(text(x, y + 27, str(i + 1), 14, 'white', 'middle', 'bold'))
        for j in range(honest):
            x = 40 + (6 + j) * 52
            b.append(circle(x, y + 22, 18, GREEN))
            b.append(text(x, y + 27, 'H', 14, 'white', 'middle', 'bold'))
        b.append(box(470, y + 2, 510, 40, GREEN_L if ok else RED_L, GREEN if ok else RED, 8))
        b.append(text(485, y + 28, verdict, 14, GREEN if ok else RED, weight='bold'))
    b.append(text(20, 25, 'True ring: members 1–6.  Red = in our predicted ring, grey = left out, green H = honest person we added.', 13.5, MUTED))
    ring_row(70, {1, 2, 3, 4, 5, 6}, 1, 'Prediction A: all 6 members + 1 honest person', 'overlap 6 / union 7 = 0.86  →  MATCH', True)
    ring_row(160, {1, 2, 3}, 0, 'Prediction B: 3 of the 6 members', 'overlap 3 / union 6 = 0.50  →  MATCH (just)', True)
    ring_row(250, {1, 2}, 0, 'Prediction C: 2 of the 6 members (a fragment)', 'overlap 2 / union 6 = 0.33  →  NO MATCH', False)
    return svg(1000, 320, '\n'.join(b))


# ---------------------------------------------------------------- section 5
def fig_progress():
    """means of the plain suite datasets after each task (d7/d11/d23/d42 and f101/f202/f303), from the task
    write-ups: v0 values from task4 'before'; T4, T5, T6, T7 from their tables; T10 f202 90.3; T13 f202 90.6, f303
    94.2; tasks not listed left every plain dataset unchanged."""
    xs = ['T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12', 'T13', 'T14']
    d = [97.98, 97.98, 97.98, 98.45, 98.85, 98.85, 98.85, 98.85, 98.85, 98.85, 98.85, 98.85]
    f = [66.43, 74.60, 77.93, 91.93, 91.93, 91.93, 91.93, 91.83, 91.83, 91.83, 92.07, 92.07]
    W, H, L, R, T, B = 1000, 400, 70, 225, 25, 62
    def X(i): return L + i * (W - L - R) / (len(xs) - 1)
    def Y(v): return T + (100 - v) / 40 * (H - T - B)
    out = []
    for v in (60, 70, 80, 90, 100):
        out.append(line(L, Y(v), W - R, Y(v), '#eceff4', 1))
        out.append(text(L - 10, Y(v) + 5, str(v), 15, MUTED, 'end'))
    for i, xl in enumerate(xs):
        out.append(text(X(i), H - B + 23, xl, 15, MUTED, 'middle'))
    out.append(text(X(0), H - B + 42, '(= v0)', 13, MUTED, 'middle'))
    out.append(line(L, H - B, W - R, H - B, MUTED, 1.2))
    out.append(text((L + W - R) / 2, H - 4, 'after task', 15, INK, 'middle'))
    out.append('<text x="20" y="%.1f" font-size="15" fill="%s" text-anchor="middle" transform="rotate(-90 20 %.1f)">official score (mean)</text>' % ((T + H - B) / 2, INK, (T + H - B) / 2))
    for vals, c, lab in ((d, BLUE, 'default population (4 datasets)'), (f, ORANGE, 'foreign population (3 datasets)')):
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.5"/>' % (
            ' '.join('%.1f,%.1f' % (X(i), Y(v)) for i, v in enumerate(vals)), c))
        for i, v in enumerate(vals):
            out.append(circle(X(i), Y(v), 5, c, 'white', 1.5))
        out.append(text(X(len(xs) - 1) + 14, Y(vals[-1]) + 5, '%s  %s' % (format(round(vals[-1] + 1e-9, 1), '.1f'), lab.split(' (')[0]), 15, c, weight='bold'))
        out.append(text(X(len(xs) - 1) + 14, Y(vals[-1]) + 24, '(' + lab.split(' (')[1], 14, MUTED))
    for i, v, s in ((0, f[0], '66.4'), (1, f[1], '74.6'), (2, f[2], '77.9')):
        out.append(text(X(i), Y(v) + 24, s, 14.5, ORANGE, 'middle', 'bold'))
    out.append(text(X(3) + 8, Y(f[3]) + 24, '91.9', 14.5, ORANGE, 'start', 'bold'))
    out.append(text(X(1) - 4, Y(f[1]) - 34, 'SIM rule', 14, MUTED, 'middle'))
    out.append(text(X(2) - 4, Y(f[2]) - 18, 'strangers', 14, MUTED, 'middle'))
    out.append(text(X(3) - 4, Y(f[3]) - 16, 'fragment merge', 14, MUTED, 'middle'))
    return svg(W, H, '\n'.join(out))


def fig_hub():
    """real timestamps from testcases/: R17's mule account c14021..., the CSC terminal d_653afe8c..., and R7's
    phone d_a5cfe7... (kyc_rental_agent)."""
    import datetime as dt
    csc = ['09-02', '09-06', '09-14', '09-16', '09-18', '09-21', '09-22', '09-24', '10-01', '10-07', '10-09', '10-12',
           '10-12', '10-15', '10-17', '10-18', '10-23', '11-01', '11-02', '11-03', '11-09', '11-09', '11-12', '11-13',
           '11-13', '11-16', '11-21', '11-23']
    mule = ['09-16'] * 10 + ['09-17']
    kyc = ['10-06', '10-07', '10-09', '10-10', '10-11', '10-11', '10-12', '10-12']
    start = dt.date(2026, 9, 1)
    W, L, R = 1000, 270, 30
    def X(md):
        m, dd = map(int, md.split('-'))
        return L + (dt.date(2026, m, dd) - start).days / 90 * (W - L - R)
    b = []
    rows = [(80, 'Mule account (ring R17)', '11 people, busiest week 11', 'share 1.00: a burst, links', mule, RED),
            (185, 'One phone (ring R7)', '8 people, busiest week 8', 'share 1.00: a burst, links', kyc, AMBER),
            (290, 'Village-centre terminal', '28 people, busiest week 6', 'share 0.21: a HUB, links nothing', csc, GREEN)]
    for m, lab in ((9, 'Sep'), (10, 'Oct'), (11, 'Nov')):
        x = X('%02d-01' % m)
        b.append(line(x, 20, x, 335, '#e3e7ee', 1))
        b.append(text(x + 4, 355, lab, 15, MUTED))
    for y, title, s1, s2, dates, c in rows:
        b.append(text(10, y - 4, title, 16, INK, weight='bold'))
        b.append(text(10, y + 17, s1, 14, MUTED))
        b.append(text(10, y + 37, s2, 14, INK, weight='bold'))
        b.append(line(L, y + 12, W - R, y + 12, LINE, 1.2))
        seen = {}
        for dd in dates:
            k = seen.get(dd, 0)
            seen[dd] = k + 1
            b.append(circle(X(dd), y + 12 - k * 5, 5, c, 'white', 1))
    b.append(text(L, 382, 'Each dot is one application (stacked when on the same day). Window: 1 Sep – 29 Nov 2026.', 14, MUTED))
    return svg(W, 395, '\n'.join(b))


# ---------------------------------------------------------------- section 7
def fig_families():
    """grouping by the identifier that links members; outcome from report/results.md and the post-freeze suite."""
    cols = [('Shared bank account', ['payout_mule', 'mule_slow', 'id_pack_mules']),
            ('Shared phone', ['device_farm', 'device_rotation', 'kyc_rental_agent', 'household_cells']),
            ('Shared SIM', ['sim_recycler']),
            ('Same person', ['identity_reuse']),
            ('Chain of pairs', ['daisy_chain']),
            ('Several kinds', ['big_ring', 'org_sample_style', 'sim_swap_takeover']),
            ('Nothing shared', ['sleeper_branch'])]
    outcome = {'payout_mule': 'C', 'mule_slow': 'C', 'id_pack_mules': 'P', 'device_farm': 'C', 'device_rotation': 'P',
               'kyc_rental_agent': 'M', 'household_cells': 'G', 'sim_recycler': 'C', 'identity_reuse': 'C',
               'daisy_chain': 'C', 'big_ring': 'C', 'org_sample_style': 'C', 'sim_swap_takeover': 'C',
               'sleeper_branch': 'C*'}
    sty = {'C': (GREEN_L, GREEN, '✓ caught'), 'C*': (GREEN_L, GREEN, '✓ caught*'), 'P': (AMBER_L, AMBER, '◐ ranked, split'),
           'G': (AMBER_L, AMBER, '◐ partly grouped'), 'M': (RED_L, RED, '✗ missed')}
    b = []
    cw = 138
    for i, (h, fams) in enumerate(cols):
        x = 10 + i * (cw + 3)
        b.append(box(x, 10, cw, 44, BLUE_L, BLUE, 6))
        b.append(text(x + cw / 2, 37, h, 14, BLUE, 'middle', 'bold'))
        for j, fam in enumerate(fams):
            y = 64 + j * 66
            fill, stroke, lab = sty[outcome[fam]]
            b.append(box(x, y, cw, 58, fill, stroke, 6, 1.2))
            b.append(text(x + cw / 2, y + 25, fam, 13, INK, 'middle', 'bold'))
            b.append(text(x + cw / 2, y + 46, lab, 13, INK, 'middle'))
    b.append(lines(10, 348, ['✓ caught: recall ≥ 0.9 and ring recall ≥ 0.85.   ◐ ranked high, but rings are split into pieces',
                             '(ring recall 0.63 for household_cells, 0.13 or less for the others).   ✗ missed (recall 0.10–0.17).',
                             '* sleeper_branch is caught only because we wrote the soft stage for it; held out (LOFO) it is missed.'], 14, MUTED, gap=20))
    return svg(1000, 400, '\n'.join(b))


# ---------------------------------------------------------------- section 8
def fig_metric():
    """counts from run.py on testcases/ (15 Dec 2026): honest and ring rows per score band; threshold 0.0393."""
    bands = ['below 0.01', '0.01 – 0.039', '0.039 – 0.1', '0.1 – 0.5', '0.5 and above']
    honest = [3668, 952, 59, 6, 28]
    ring = [0, 36, 0, 49, 202]
    W = 1000
    x0, cw = 210, 150
    b = [ARROW]
    b.append(text(x0 + 2.5 * cw, 22, 'fraud score band', 14, INK, 'middle', 'bold'))
    for i, s in enumerate(bands):
        b.append(box(x0 + i * cw, 35, cw - 4, 34, GREY_L, LINE, 4, 1))
        b.append(text(x0 + i * cw + cw / 2 - 2, 57, s, 14.5, INK, 'middle'))
    for r, (lab, vals, c, cl, tot) in enumerate((('Honest applications', honest, GREEN, GREEN_L, 4713),
                                                 ('Ring applications', ring, RED, RED_L, 287))):
        y = 85 + r * 75
        b.append(text(10, y + 25, lab, 15.5, INK, weight='bold'))
        b.append(text(10, y + 46, '%s in total' % format(tot, ','), 14, MUTED))
        for i, v in enumerate(vals):
            b.append(box(x0 + i * cw, y, cw - 4, 60, cl if v else 'white', c if v else LINE, 4, 1))
            b.append(text(x0 + i * cw + cw / 2 - 2, y + 37, format(v, ','), 17, c if v else MUTED, 'middle', 'bold'))
    xt = x0 + 2 * cw - 2
    b.append(line(xt, 30, xt, 245, RED, 2.5, '7 4'))
    b.append(box(xt - 140, 250, 280, 28, 'white', RED, 4, 1.2))
    b.append(text(xt, 269, 'threshold 0.0393 (from honest scores)', 14, RED, 'middle', 'bold'))
    b.append(lines(10, 305, ['Above the threshold: 93 honest applications (the 2% budget, plus 13 exactly at it) and 251 of 287 ring applications.',
                             'Recall at 2% FPR = 251 / 287 = 0.875.  The 36 ring applications below it are all from kyc_rental_agent rings.',
                             'The 28 honest applications at 0.5+ are SIM-swap victims\' own earlier applications (section 8.2).'], 14.5, INK, gap=22))
    return svg(W, 375, '\n'.join(b))


def fig_evidence():
    b = [ARROW]
    steps = [(BLUE, BLUE_L, 'Our families, our honest population', '98.1 – 99.7', 'not held out: we wrote a rule for each family',
              'd7, d11, d23, d42 (fresh seeds: 98.8)'),
             (VIOLET, VIOLET_L, 'Our families, a different honest population', '90.6 – 94.2', 'foreign profile, tuned on since Task 5',
              'f101, f202, f303 (fresh seeds: 90.6)'),
             (ORANGE, ORANGE_L, 'Families never seen while setting the weights', '0 – 63 of 64 rings', 'leave-one-family-out (an upper bound)',
              'payout 61, chain 63, farm 49, identity 0, sleeper 0'),
             (RED, RED_L, 'Families designed after the freeze', '73.3 – 85.1', 'one caught, one ranked, one missed',
              'our submitted test set with them: 81.7 (baseline 17.9)')]
    for i, (c, cl, t, num, s1, s2) in enumerate(steps):
        x, y, w = 10 + i * 40, 10 + i * 94, 790
        b.append(box(x, y, w, 84, cl, c, 8))
        b.append(text(x + 16, y + 26, t, 16.5, INK, weight='bold'))
        b.append(text(x + 16, y + 49, s1, 14.5, MUTED))
        b.append(text(x + 16, y + 70, s2, 14.5, MUTED))
        b.append(text(x + w - 16, y + 50, num, 22, c, 'end', 'bold'))
    b.append(line(963, 20, 963, 375, MUTED, 2, arrow=True))
    b.append('<text x="983" y="198" font-size="14.5" fill="%s" text-anchor="middle" transform="rotate(90 983 198)">further from our own data</text>' % MUTED)
    return svg(1000, 390, '\n'.join(b))


FIGS = {'fig_problem': fig_problem, 'fig_system': fig_system, 'fig_timeline': fig_timeline,
        'fig_pipeline': fig_pipeline, 'fig_unionfind': fig_unionfind, 'fig_sigmoid': fig_sigmoid,
        'fig_jaccard': fig_jaccard, 'fig_progress': fig_progress, 'fig_hub': fig_hub,
        'fig_families': fig_families, 'fig_metric': fig_metric, 'fig_evidence': fig_evidence}

if __name__ == '__main__':
    for name, fn in FIGS.items():
        with open(os.path.join(OUT, name + '.svg'), 'w', encoding='utf-8') as f:
            f.write(fn())
    print('wrote %d figures to %s' % (len(FIGS), OUT))
