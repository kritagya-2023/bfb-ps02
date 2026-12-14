"""Ring detector for PS-02. Standard library only, deterministic.

Pipeline
  1. Entity resolution: decide when two applications are the same *person* (fuzzy name + DOB), and treat device_id,
     sim_hash and payout_account_hash as exact identifiers.
  2. Hard graph: union-find over applications that share a device, SIM, payout account or resolved person.
  3. Soft groups: applications that share no identifier but share a bank branch (IFSC) and pin code.
  4. Score every group from structural evidence that any ring generator has to leave behind (many people behind
     one account or one phone in a short burst, one person behind many phones and accounts, chains where every
     identifier is shared exactly twice), discounted by honest explanations (same family, joint account,
     Common Service Centre web terminal, repeat borrower).
Every rule is written down in ER_RULES and SCORE_RULES below so the memo can quote them.
"""
import bisect
import datetime as dt
import math
import re
from collections import defaultdict

ER_RULES = """Two applications are the same person when the dates of birth match (or differ by one day, or have day
and month swapped) AND the surnames match after phonetic normalisation (or one is an initial of the other) AND the
first names match after normalisation (or one is an initial, or they are one edit apart). Devices, SIMs and payout
accounts are the same when their identifiers are byte-identical after trimming and lower-casing."""

ALIASES = {'md': 'mohammed', 'mohd': 'mohammed', 'mohammad': 'mohammed', 'muhammad': 'mohammed',
           'mohamed': 'mohammed', 'laxmi': 'lakshmi', 'kumari': '', 'smt': '', 'shri': '', 'sri': '', 'mr': '',
           'mrs': '', 'ms': '', 'dr': ''}


def skeleton(tok):
    t = re.sub(r'[^a-z]', '', tok.lower())
    for a, b in (('ph', 'f'), ('sh', 's'), ('kh', 'k'), ('gh', 'g'), ('th', 't'), ('dh', 'd'), ('bh', 'b'),
                 ('ch', 'c'), ('w', 'v'), ('z', 'j'), ('q', 'k'), ('x', 'ks'), ('ee', 'i'), ('oo', 'u'),
                 ('y', 'i'), ('ow', 'au')):
        t = t.replace(a, b)
    t = re.sub(r'(.)\1+', r'\1', t)
    if len(t) > 3:
        t = t.rstrip('a')
    return t[:1] + re.sub(r'[aeiou]', '', t[1:]) if t else ''


def name_tokens(name):
    toks = [ALIASES.get(x, x) for x in re.split(r'[\s.]+', name.lower()) if x]
    toks = [x for x in toks if x]
    if not toks:
        return ('', '')
    return (toks[0], toks[-1] if len(toks) > 1 else '')


def orient_names(rows):
    """(first, last) tokens per row, with each name turned the right way round using the whole file.

    Names arrive as "Ramesh Kumar", "K. Ramesh" (surname initial first), "Kumar Ramesh" (surname first) or
    "R. Kumar" (first-name initial). One name alone cannot tell these apart, but the file can: a word that is
    usually written last is a surname, one usually written first is a given name. A name is turned round when its
    first word is more surname-like than its last word (an initial counts as neutral).
    """
    toks = [[ALIASES.get(x, x) for x in re.split(r'[\s.]+', r['name'].lower()) if x] for r in rows]
    toks = [[x for x in t if x] for t in toks]
    first_n, last_n = defaultdict(int), defaultdict(int)
    for t in toks:
        if len(t) >= 2 and len(t[0]) > 1 and len(t[-1]) > 1:
            first_n[skeleton(t[0])] += 1
            last_n[skeleton(t[-1])] += 1

    def surname_like(w):
        if len(w) <= 1:
            return 0.5
        k = skeleton(w)
        return (last_n[k] + 1) / (first_n[k] + last_n[k] + 2)
    out = []
    for t in toks:
        if not t:
            out.append(('', ''))
        elif len(t) == 1:
            out.append((t[0], ''))
        elif surname_like(t[0]) > surname_like(t[-1]):
            out.append((t[-1], t[0]))
        else:
            out.append((t[0], t[-1]))
    return out


def surname_set(names):
    """Distinct surnames among (first, last) pairs; an initial ("C.") joins a full surname with that first letter."""
    full = {skeleton(t[1]) for t in names if len(t[1]) > 1}
    # Task 12: compare the initial with the surname as written, not with its skeleton ("yadav" -> "idv")
    first_letters = {t[1][0] for t in names if len(t[1]) > 1}
    out = set(full)
    for t in names:
        if len(t[1]) == 1 and t[1] not in first_letters:
            out.add(t[1])
        elif not t[1]:
            out.add('')
    return out


def name_of(r):
    """(first, last) of a row: the file-oriented tokens when detect() has set them, else name_tokens()."""
    return r.get('_name_tok') or name_tokens(r['name'])


def edit1(a, b):
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def tok_match(a, b):
    if not a or not b:
        return True
    if len(a) == 1 or len(b) == 1:
        return a[0] == b[0]
    sa, sb = skeleton(a), skeleton(b)
    return sa == sb or edit1(sa, sb) or edit1(a, b)


def same_order_person(p, q):
    return tok_match(p[0], q[0]) and tok_match(p[1], q[1]) and (p[0] or p[1]) and (q[0] or q[1])


def same_person(p, q):
    """Two (first, last) name pairs that can belong to one person. Task 14: also when one of them is written the
    other way round ("Yadav Ramesh", "Y. Ramesh" against "Ramesh Yadav"); resolve_people still requires a matching
    DOB, and a fuzzy match still requires the two applications to be close in time."""
    return same_order_person(p, q) or same_order_person(p, (q[1], q[0]))


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, i):
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[max(a, b)] = min(a, b)


def parse_ts(s):
    try:
        return dt.datetime.fromisoformat(s.strip().replace('Z', '+00:00')).replace(tzinfo=None)
    except ValueError:
        return dt.datetime(2000, 1, 1)


def parse_date(s):
    try:
        return dt.date.fromisoformat(s.strip()[:10])
    except ValueError:
        return None


def dob_keys(d):
    """Blocking keys: the DOB itself, its neighbours and its day/month swap."""
    if d is None:
        return []
    keys = {d, d + dt.timedelta(days=1), d - dt.timedelta(days=1)}
    if d.day <= 12:
        try:
            keys.add(d.replace(month=d.day, day=d.month))
        except ValueError:
            pass
    return sorted(keys)


FUZZY_WINDOW_DAYS = 7


def resolve_people(rows):
    """Return person id per row (union of rows judged to be the same person).

    An exact match (same first and last name after normalisation, same DOB) always links two rows. A fuzzy match
    (spelling variant, initial, or DOB one day off / day-month swapped) links them only when the two applications
    were made within FUZZY_WINDOW_DAYS of each other: two loose resemblances weeks apart are more likely two
    different people (bug B3: "Shabana Nayak 1992-02-18" vs "Sabina Nayak 1992-02-17", 27 days apart).
    """
    n = len(rows)
    uf = UF(n)
    toks = [name_tokens(r['name']) for r in rows]
    dobs = [parse_date(r['dob']) for r in rows]
    ts = [parse_ts(r.get('ts', '')) for r in rows]
    window = FUZZY_WINDOW_DAYS * 86400
    block = defaultdict(list)
    for i, d in enumerate(dobs):
        if d is not None:
            block[d].append(i)
    for i in range(n):
        for k in dob_keys(dobs[i]):
            for j in block.get(k, ()):
                if j <= i or not same_person(toks[i], toks[j]):
                    continue
                exact = toks[i] == toks[j] and dobs[i] == dobs[j]
                if exact or abs((ts[i] - ts[j]).total_seconds()) <= window:
                    uf.union(i, j)
    return [uf.find(i) for i in range(n)]


def sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))


SCORE_RULES = [
    # (feature, weight, plain-language reason shown in the ring view)
    ('base', -4.0, ''),
    ('acct_multi_people', 2.6, 'several different people are paid into the same bank account'),
    ('acct_extra_people', 0.8, ''),
    ('acct_multi_ifsc', 3.0, 'one bank account appears under different branch codes'),
    ('joint_account', -2.4, 'looks like a joint account of one household (same surname and pin)'),
    ('burst_people', 3.0, 'three or more different people applied through shared details within 3 days'),
    ('device_multi_people', 1.0, 'several different people applied from one phone'),
    ('rapid_fire', 1.5, 'different people applied minutes apart through the same details'),
    ('family_device', -1.8, 'looks like one family sharing a phone (same surname and pin, applied far apart)'),
    ('csc_terminal', -3.0, 'looks like a shared public web terminal used over many weeks'),
    ('family_burst', -1.8, 'looks like one household applying together from one phone (same surname, pin)'),
    ('strangers_on_phone', 1.5, 'unrelated people used the same phone within a few days'),
    ('local_shared_phone', -2.5, 'looks like a phone shared within one district (own SIMs and accounts)'),
    ('sim_multi_people', 1.0, 'several different people applied with one SIM (one mobile number)'),
    ('family_sim', -1.8, 'looks like one family sharing a mobile number (same surname and pin, applied far apart)'),
    ('person_multi_kit', 2.6, 'the same person applied with several different bank accounts'),
    ('person_burst', 1.5, 'the same person applied three or more times within a day'),
    ('person_many_accts', 1.0, ''),
    ('chain', 2.0, 'every phone, SIM and account is reused exactly twice, in a chain'),
    ('high_amount', 0.8, 'the amounts asked for are unusually high'),
    ('scattered_pins', 0.6, 'the people involved live in unrelated pin codes'),
    ('name_variants', 1.2, 'the same name is spelt in several different ways'),
]
W = {k: w for k, w, _ in SCORE_RULES}
WHY = {k: s for k, _, s in SCORE_RULES}

SOFT_RULES = [
    ('soft_base', -5.5, ''),
    ('soft_people', 0.55, 'several unrelated people share one bank branch and one pin code'),
    ('soft_high_amount', 2.0, 'they all ask for close to the maximum amount'),
    ('soft_same_channel', 0.5, ''),
    ('soft_dob_year', 1.2, 'their dates of birth cluster in one year'),
    ('soft_regular', 1.0, 'they applied at regular intervals'),
]
W.update({k: w for k, w, _ in SOFT_RULES})
WHY.update({k: s for k, _, s in SOFT_RULES})


STRANGER_WINDOW_DAYS = 3
FAMILY_MAX_PEOPLE = 4           # Task 7: largest household that applies together from one phone
BUSY_DISTRICT_PHONES = 2        # Task 12: other local stranger phones active at once that withdraw the discount


def strangers_on_phone(idx, rows, person, ts):
    """True if some phone (not a web terminal) was used by >= 2 people with >= 2 surnames within the window."""
    by_dev = defaultdict(list)
    for i in idx:
        by_dev[rows[i]['device_id']].append(i)
    window = STRANGER_WINDOW_DAYS * 86400
    for ii in by_dev.values():
        if len(ii) < 2 or sum(rows[i]['channel'] == 'web' for i in ii) / len(ii) >= 0.7:
            continue
        ii.sort(key=lambda i: (ts[i], i))
        for a in range(len(ii)):
            win = [i for i in ii[a:] if (ts[i] - ts[ii[a]]).total_seconds() <= window]
            if (len({person[i] for i in win}) >= 2
                    and len(surname_set([name_of(rows[i]) for i in win])) >= 2):
                return True
    return False


def busy_districts(comps, rows, person, ts):
    """Task 12: roots of groups that are 'local stranger phones' (strangers_on_phone, every pin in one 3-digit
    district) while at least BUSY_DISTRICT_PHONES other such phones in the same district are active over
    overlapping days. One helper's phone in a district is common; a pool of phones used by strangers from one
    district at the same time is how a phone-rotation ring with local addresses looks."""
    by_district = defaultdict(list)
    for root, idx in sorted(comps.items()):
        if len(idx) < 2:
            continue
        districts = {rows[i]['pin_code'][:3] for i in idx}
        if len(districts) == 1 and strangers_on_phone(idx, rows, person, ts):
            t = [ts[i] for i in idx]
            by_district[districts.pop()].append((root, min(t), max(t)))
    busy = set()
    for phones in by_district.values():
        for root, t0, t1 in phones:
            if sum(1 for r2, u0, u1 in phones if r2 != root and u0 <= t1 and u1 >= t0) >= BUSY_DISTRICT_PHONES:
                busy.add(root)
    return busy


def group_features(idx, rows, person, ts, amt_q90, busy_district=False):
    f = defaultdict(float)
    people = sorted({person[i] for i in idx})
    n_people = len(people)
    by_acct, by_dev, by_sim, by_person_acct, by_person_dev, acct_ifsc = (defaultdict(set) for _ in range(6))
    for i in idx:
        r = rows[i]
        by_acct[r['payout_account_hash']].add(person[i])
        by_dev[r['device_id']].add(person[i])
        by_sim[r['sim_hash']].add(person[i])
        by_person_acct[person[i]].add(r['payout_account_hash'])
        by_person_dev[person[i]].add(r['device_id'])
        acct_ifsc[r['payout_account_hash']].add(r['ifsc'].upper())
    times = sorted(ts[i] for i in idx)
    span_h = (times[-1] - times[0]).total_seconds() / 3600 if len(times) > 1 else 0.0
    pins = {rows[i]['pin_code'] for i in idx}
    surnames = surname_set([name_of(rows[i]) for i in idx])
    web = sum(rows[i]['channel'] == 'web' for i in idx) / len(idx)

    max_acct_people = max(len(v) for v in by_acct.values())
    if max_acct_people >= 2:
        f['acct_multi_people'] = 1
        f['acct_extra_people'] = min(max_acct_people - 2, 4)
        if max_acct_people == 2 and len(surnames) == 1 and len(pins) == 1:
            f['joint_account'] = 1
    if any(len(v) > 1 for v in acct_ifsc.values()):
        f['acct_multi_ifsc'] = 1
    if n_people >= 3 and span_h <= 72:
        f['burst_people'] = 1
    if n_people >= 2 and len(idx) >= 3:
        secs = [t.timestamp() for t in times]
        if any(secs[j + 2] - secs[j] <= 2 * 3600 for j in range(len(secs) - 2)):
            f['rapid_fire'] = 1
    max_dev_people = max(len(v) for v in by_dev.values())
    if max_dev_people >= 2:
        f['device_multi_people'] = 1
        if len(surnames) == 1 and len(pins) == 1 and span_h > 72:
            f['family_device'] = 1
        if web >= 0.7 and span_h > 24 * 14:
            f['csc_terminal'] = 1
    # Task 7: the burst counterpart of family_device. A household of 3-4 (one surname, one pin) applying together
    # from one phone, each person once and into their own account, with no shared SIM. Larger groups, shared accounts
    # or shared SIMs keep the full burst weight.
    if (f.get('burst_people') and max_dev_people >= 2 and max(len(v) for v in by_sim.values()) < 2
            and n_people <= FAMILY_MAX_PEOPLE and len(surnames) == 1 and len(pins) == 1 and max_acct_people < 2
            and len(idx) == n_people):
        f['family_burst'] = 1
    # Task 5 (phone rotation): two or more different people with different surnames on one phone within
    # STRANGER_WINDOW_DAYS. Public web terminals are left to csc_terminal; a family shares a surname.
    if max_dev_people >= 2 and strangers_on_phone(idx, rows, person, ts):
        f['strangers_on_phone'] = 1
    # Task 4: the SIM counterpart of the device rule above (no CSC discount: a public web terminal has no shared SIM)
    max_sim_people = max(len(v) for v in by_sim.values())
    if max_sim_people >= 2:
        f['sim_multi_people'] = 1
        if len(surnames) == 1 and len(pins) == 1 and span_h > 72:
            f['family_sim'] = 1
    # Task 11: unrelated people on one phone who all live in one district (same 3-digit pin prefix), each applying
    # once with their own SIM and account: a household with a married-in member, or a local agent helping neighbours.
    # A phone is in one place, so people from scattered districts on it stay suspicious (strangers_on_phone).
    # Task 12: no discount while the district is busy with other such phones at the same time (busy_districts).
    if (f.get('strangers_on_phone') and n_people >= 3 and len({p[:3] for p in pins}) == 1 and len(idx) == n_people
            and max_acct_people < 2 and max_sim_people < 2 and not busy_district):
        f['local_shared_phone'] = 1
    multi_kit = any(len(by_person_acct[p]) >= 3 or (len(by_person_acct[p]) >= 2 and len(by_person_dev[p]) >= 2)
                    for p in people)
    if multi_kit:
        f['person_multi_kit'] = 1
        f['person_many_accts'] = min(max(len(v) for v in by_person_acct.values()) - 2, 3)
    if len(idx) >= 4 and n_people >= 4:
        deg = defaultdict(int)
        for i in idx:
            for k in ('device_id', 'sim_hash', 'payout_account_hash'):
                deg[(k, rows[i][k])] += 1
        shared = [v for v in deg.values() if v > 1]
        if shared and max(shared) == 2 and len(shared) >= len(idx) - 1:
            f['chain'] = 1
    by_p_times = defaultdict(list)
    for i in idx:
        by_p_times[person[i]].append(ts[i].timestamp())
    for v in by_p_times.values():
        v.sort()
        if any(v[j + 2] - v[j] <= 86400 for j in range(len(v) - 2)):
            f['person_burst'] = 1
    amts = sorted(float(rows[i]['amount'] or 0) for i in idx)
    if amts[len(amts) // 2] >= amt_q90:
        f['high_amount'] = 1
    if n_people >= 3 and len({p[:3] for p in pins}) >= max(3, 0.6 * n_people):
        f['scattered_pins'] = 1
    if n_people == 1 and len({rows[i]['name'].strip().lower() for i in idx}) >= 3:
        f['name_variants'] = 1
    return f


def soft_features(idx, rows, person, ts, amt_q90):
    f = defaultdict(float)
    people = {person[i] for i in idx}
    f['soft_people'] = min(len(people), 10)
    amts = sorted(float(rows[i]['amount'] or 0) for i in idx)
    if amts[len(amts) // 2] >= amt_q90:
        f['soft_high_amount'] = 1
    if len({rows[i]['channel'] for i in idx}) == 1:
        f['soft_same_channel'] = 1
    years = defaultdict(int)
    for i in idx:
        d = parse_date(rows[i]['dob'])
        if d:
            years[d.year] += 1
    if years and max(years.values()) >= 0.6 * len(idx):
        f['soft_dob_year'] = 1
    times = sorted(ts[i] for i in idx)
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    if len(gaps) >= 3:
        m = sum(gaps) / len(gaps)
        sd = math.sqrt(sum((g - m) ** 2 for g in gaps) / len(gaps))
        if m > 0 and sd / m < 0.6:
            f['soft_regular'] = 1
    return f


def logit(f, base):
    return W[base] + sum(W[k] * v for k, v in f.items())


# ---------------------------------------------------------------- Task 6: ring reconstruction (approach B)
# A ring whose members never share an identifier across sub-groups (e.g. a mule ring paying into 3-4 accounts) is
# split by union-find into several *fragments*. Two fragments that are each already flagged (score >= 0.5) are given
# one ring id when they are active at the same time AND look alike. This changes ring ids only, never scores.
MERGE_MAX_SPAN_H = 168          # both fragments active for at most 7 days
MERGE_MIN_OVERLAP = 0.6         # overlap of the two activity windows, as a share of the shorter one
MERGE_RATIOS = {'size': (0.5, 2), 'span': (0.5, 2), 'gap': (0.4, 2.5), 'amount': (0.33, 3)}
MERGE_MAX_WEB_DIFF = 0.5


def fragment_profile(idx, rows, person, ts):
    """Activity window, linking identifier types and shape of one hard component (>= 2 applications)."""
    t = sorted(ts[i] for i in idx)
    link = set()
    for key, code in (('payout_account_hash', 'a'), ('device_id', 'd'), ('sim_hash', 's')):
        g = defaultdict(set)
        for i in idx:
            g[rows[i][key]].add(person[i])
        if any(len(v) > 1 for v in g.values()):
            link.add(code)
    gaps = [(b - a).total_seconds() for a, b in zip(t, t[1:])]
    amts = sorted(float(rows[i]['amount'] or 0) for i in idx)
    return {'t0': t[0], 't1': t[-1], 'link': link, 'n': len(idx), 'gap': sum(gaps) / len(gaps),
            'amt': amts[len(amts) // 2], 'web': sum(rows[i]['channel'] == 'web' for i in idx) / len(idx)}


def _span_h(f):
    return max(1.0, (f['t1'] - f['t0']).total_seconds() / 3600)


def fragments_belong_together(a, b):
    """Approach B: co-burst (same window, same kind of shared identifier) plus a matching shape fingerprint."""
    def within(x, lim):
        return lim[0] <= x <= lim[1]
    overlap = max(0.0, (min(a['t1'], b['t1']) - max(a['t0'], b['t0'])).total_seconds() / 3600)
    return (_span_h(a) <= MERGE_MAX_SPAN_H and _span_h(b) <= MERGE_MAX_SPAN_H and bool(a['link'] & b['link'])
            and overlap / min(_span_h(a), _span_h(b)) >= MERGE_MIN_OVERLAP
            and within(a['n'] / b['n'], MERGE_RATIOS['size'])
            and within(_span_h(a) / _span_h(b), MERGE_RATIOS['span'])
            and within(max(a['gap'], 60) / max(b['gap'], 60), MERGE_RATIOS['gap'])
            and within(max(a['amt'], 1) / max(b['amt'], 1), MERGE_RATIOS['amount'])
            and abs(a['web'] - b['web']) <= MERGE_MAX_WEB_DIFF)


def merge_flagged_fragments(flagged, rows, person, ts):
    """flagged: {root: idx} of hard components scoring >= 0.5. Returns lists of row indices to share one ring id."""
    keys = sorted(flagged)
    prof = {k: fragment_profile(flagged[k], rows, person, ts) for k in keys}
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    for x in range(len(keys)):
        for y in range(x + 1, len(keys)):
            if fragments_belong_together(prof[keys[x]], prof[keys[y]]):
                parent[find(keys[y])] = find(keys[x])
    groups = defaultdict(list)
    for k in keys:
        groups[find(k)].append(k)
    return [sorted(i for k in g for i in flagged[k]) for g in groups.values() if len(g) > 1]


# ---------------------------------------------------------------- Task 8: rings built from household-sized cells
# One household on one phone is discounted by family_burst (Task 7). A ring can hide behind that by splitting into
# several such "cells". Cells are linked when they started within a day of each other, all their amounts fall in one
# narrow band, that band is uncommon in this file, and their channel mix matches. Linked cells are then scored as one
# group by the ordinary rules, and get one ring id only if that group scores >= 0.5.
HOUSEHOLD_LINK_START_H = 24       # first applications of the two cells at most this far apart
HOUSEHOLD_LINK_AMOUNT_BAND = 1.35  # largest / smallest amount over both cells
HOUSEHOLD_LINK_RARITY = 1e-3      # share of all applications in that amount band, to the power (members - 1)
HOUSEHOLD_LINK_MAX_WEB_DIFF = 0.5
WHY_HOUSEHOLD_LINK = 'several household-like groups applied within a day asking for the same uncommon amount'


def household_cells_linked(a, b, all_amts):
    """a, b: profiles of two household cells (t0, amounts, n, web)."""
    if abs((a['t0'] - b['t0']).total_seconds()) > HOUSEHOLD_LINK_START_H * 3600:
        return False
    lo, hi = min(a['amts'][0], b['amts'][0]), max(a['amts'][-1], b['amts'][-1])
    if hi / max(lo, 1) > HOUSEHOLD_LINK_AMOUNT_BAND or abs(a['web'] - b['web']) > HOUSEHOLD_LINK_MAX_WEB_DIFF:
        return False
    share = (bisect.bisect_right(all_amts, hi) - bisect.bisect_left(all_amts, lo)) / len(all_amts)
    return share ** (a['n'] + b['n'] - 1) <= HOUSEHOLD_LINK_RARITY


def link_household_cells(cells, rows, ts, all_amts):
    """cells: list of row-index lists. Returns row-index lists of linked cells (2 or more cells each)."""
    prof = [{'t0': min(ts[i] for i in idx), 'amts': sorted(float(rows[i]['amount'] or 0) for i in idx), 'n': len(idx),
             'web': sum(rows[i]['channel'] == 'web' for i in idx) / len(idx)} for idx in cells]
    parent = list(range(len(cells)))

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    for x in range(len(cells)):
        for y in range(x + 1, len(cells)):
            if household_cells_linked(prof[x], prof[y], all_amts):
                parent[find(y)] = find(x)
    groups = defaultdict(list)
    for x in range(len(cells)):
        groups[find(x)].append(x)
    return [sorted(i for c in g for i in cells[c]) for g in groups.values() if len(g) > 1]


HUB_MIN_PEOPLE = 5      # Task 13: an identifier used by this many people may be a public / placeholder value ...
HUB_WINDOW_DAYS = 7     # ... if its busiest week holds
HUB_MAX_SHARE = 0.5     # less than this share of them (rings come in bursts; public terminals do not)
LINK_GAP_DAYS = 21      # Task 13: a shared identifier silent for longer than this no longer links applications


def hub_identifiers(rows, person, ts):
    """Task 13: device / SIM / account values that do not identify a group: used by >= HUB_MIN_PEOPLE different
    people, fewer than HUB_MAX_SHARE of whom appear in any HUB_WINDOW_DAYS window. A cyber-cafe terminal, a
    placeholder id ("0000", "NA") or a web channel with no real SIM looks like this; every ring identifier in our
    generators is used in a burst (busiest week >= 57% of its people, honest hubs <= 43%)."""
    by = defaultdict(list)
    for i, r in enumerate(rows):
        for key in (('d', r['device_id']), ('s', r['sim_hash']), ('a', r['payout_account_hash'])):
            by[key].append(i)
    hubs = set()
    for key, idx in by.items():
        people = {person[i] for i in idx}
        if len(people) < HUB_MIN_PEOPLE:
            continue
        ev = sorted((ts[i], person[i]) for i in idx)
        busiest, lo = 0, 0
        for hi in range(len(ev)):
            while (ev[hi][0] - ev[lo][0]).days >= HUB_WINDOW_DAYS:
                lo += 1
            busiest = max(busiest, len({p for _, p in ev[lo:hi + 1]}))
        if busiest < HUB_MAX_SHARE * len(people):
            hubs.add(key)
    return hubs


def link_keys(rows, person, ts):
    """(row, key) pairs that union-find joins on. Task 13: blank and hub identifiers (hub_identifiers) link nothing,
    and a device / SIM / account starts a new key after a silence of more than LINK_GAP_DAYS (a second-hand phone,
    or a ring member's family using the same phone weeks later). The resolved person always links."""
    hubs = hub_identifiers(rows, person, ts)
    last, seg = {}, defaultdict(int)
    out = []
    for i in sorted(range(len(rows)), key=lambda i: (ts[i], i)):
        r = rows[i]
        for key in (('d', r['device_id']), ('s', r['sim_hash']), ('a', r['payout_account_hash'])):
            if not key[1] or key in hubs:
                continue
            if key in last and (ts[i] - last[key]).total_seconds() > LINK_GAP_DAYS * 86400:
                seg[key] += 1
            last[key] = ts[i]
            out.append((i, key + (seg[key],)))
        out.append((i, ('p', person[i])))
    return out


def detect(rows):
    """Return list of (fraud_score, ring_id, reasons) aligned with rows."""
    n = len(rows)
    for r in rows:
        for k in ('device_id', 'sim_hash', 'payout_account_hash'):
            r[k] = (r.get(k) or '').strip().lower()
    # Task 10: surnames for the household and stranger rules come from file-oriented names (see orient_names);
    # person resolution keeps comparing names as written
    for r, t in zip(rows, orient_names(rows)):
        r['_name_tok'] = t
    person = resolve_people(rows)
    ts = [parse_ts(r['ts']) for r in rows]
    amts = sorted(float(r['amount'] or 0) for r in rows)
    amt_q90 = amts[int(0.9 * (n - 1))] if amts else 0

    uf = UF(n)
    first_row = {}
    for i, key in link_keys(rows, person, ts):
        if key in first_row:
            uf.union(i, first_row[key])
        else:
            first_row[key] = i
    comps = defaultdict(list)
    for i in range(n):
        comps[uf.find(i)].append(i)

    score = [0.0] * n
    ring = [''] * n
    why = [''] * n
    flagged = {}
    cells = []
    busy = busy_districts(comps, rows, person, ts)
    for root, idx in sorted(comps.items()):
        if len(idx) < 2:
            continue
        f = group_features(idx, rows, person, ts, amt_q90, busy_district=root in busy)
        s = sigmoid(logit(f, 'base'))
        reasons = '; '.join(WHY[k] for k in sorted(f, key=lambda k: -W[k] * f[k]) if f[k] and WHY[k] and W[k] > 0)
        for i in idx:
            score[i] = s
            why[i] = reasons
            if s >= 0.5:
                ring[i] = 'G%05d' % (root + 1)
        if s >= 0.5:
            flagged[root] = idx
        elif f.get('family_burst') and logit(f, 'base') - W['family_burst'] >= 0:
            cells.append(idx)   # Task 7 household that would be flagged without the household discount

    # soft groups among applications not already in a confident hard group
    soft = defaultdict(list)
    for i, r in enumerate(rows):
        if not ring[i]:
            soft[(r['ifsc'].upper(), r['pin_code'])].append(i)
    for (ifsc, pin), idx in sorted(soft.items()):
        if len({person[i] for i in idx}) < 4:
            continue
        f = soft_features(idx, rows, person, ts, amt_q90)
        s = sigmoid(logit(f, 'soft_base'))
        reasons = '; '.join(WHY[k] for k in f if f[k] and WHY[k])
        for i in idx:
            if s > score[i]:
                score[i] = s
                why[i] = reasons
                ring[i] = 'S%05d' % (min(idx) + 1) if s >= 0.5 else ''

    # Task 6: one ring id for flagged fragments that belong together (ring ids only; scores are not touched)
    for idx in merge_flagged_fragments(flagged, rows, person, ts):
        for i in idx:
            ring[i] = 'M%05d' % (idx[0] + 1)

    # Task 8: households that applied together within a day with matching, uncommon amounts are scored as one group
    all_amts = sorted(float(r['amount'] or 0) for r in rows)
    for idx in link_household_cells(cells, rows, ts, all_amts):
        f = group_features(idx, rows, person, ts, amt_q90)
        s = sigmoid(logit(f, 'base'))
        if s < 0.5:
            continue
        reasons = '; '.join([WHY_HOUSEHOLD_LINK] + [WHY[k] for k in sorted(f, key=lambda k: -W[k] * f[k])
                                                    if f[k] and WHY[k] and W[k] > 0])
        for i in idx:
            if s > score[i]:
                score[i] = s
                why[i] = reasons
            ring[i] = 'H%05d' % (idx[0] + 1)

    # tiny deterministic tie-breaker so the 2% FPR threshold is not decided by ties
    out = []
    for i, r in enumerate(rows):
        tb = 0.001 * min(float(r['amount'] or 0), 50000) / 50000
        out.append((min(1.0, round(score[i] * 0.99 + tb, 6)), ring[i], why[i]))
    return out
