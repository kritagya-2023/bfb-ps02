#!/usr/bin/env python3
"""PS-02 analyst app: a small web page over the same detector that run.py uses.

    python app.py                 # opens http://127.0.0.1:8000 in your browser
    python app.py --port 8080 --no-browser
    python app.py --public        # the hosted demo: every visitor gets their own session (see docs/DEPLOY.md)

Four screens: Load (a CSV of applications, or our test data), Detect (score every application), Explore (the ring
view plus a search box for one application) and Evaluate (the official metric, only when an answer key is loaded).

This file has no fraud logic of its own. Scores, ring ids and reasons come from detector.core.detect, the ring view
from tools/ring_view.py and the metric from tools/bfb_checker.py and eval/evaluate.py. Standard library only. By
default the server listens on 127.0.0.1, so nothing is reachable from other computers and no data leaves this one.
With --public it listens on every network address for a hosting service, with smaller upload limits, and keeps each
visitor's data apart, in memory only. run.py is unchanged and is still what the organisers score.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from collections import OrderedDict, defaultdict
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'eval')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from detector.core import detect, parse_ts  # noqa: E402  (parse_ts only to sort applications by time for display)
import ring_view  # noqa: E402
from bfb_checker import score_ps02  # noqa: E402
from evaluate import family_table  # noqa: E402

COLUMNS = ['application_id', 'ts', 'name', 'dob', 'pin_code', 'device_id', 'sim_hash', 'payout_account_hash', 'ifsc',
           'amount', 'channel']
LINK_COLUMNS = [('device_id', 'phone'), ('sim_hash', 'SIM'), ('payout_account_hash', 'bank account')]
SAMPLE = {
    'applications': os.path.join(ROOT, 'testcases', 'applications.csv'),
    'labels': os.path.join(ROOT, 'testcases', 'labels.csv'),
    'families': os.path.join(ROOT, 'eval', 'testcases_families.csv'),
}
MAX_BYTES = 30 * 1024 * 1024     # about 200,000 rows of this schema
MAX_ROWS = 100_000               # the detector takes about 13 s for 50,000 rows on a laptop
MAX_MATCHES = 20                 # search results shown for a name
MAX_LINKED = 50                  # applications shown as sharing a phone, SIM or account
MAX_SQUARES = 6000               # squares in the Detect screen's picture; above this, one square stands for several
MAX_CARDS = 60                   # ring cards the page may ask for
# --public (the hosted demo) runs on a small shared server: smaller files, and a session per visitor kept in memory
HOSTED_MAX_BYTES = 2 * 1024 * 1024   # about 13,000 rows of this schema
HOSTED_MAX_ROWS = 10_000
MAX_SESSIONS = 15                # visitors kept at once; the one unused longest is dropped first
SESSION_IDLE = 20 * 60           # seconds a visitor's data is kept after their last request
COOKIE = 'ps02sid'
_SAMPLE_FACTS = {}


class DataError(ValueError):
    """A problem with a file the user loaded, worded so it can be shown to them as it is."""


# ---------------------------------------------------------------------------------------------------- reading files

def _decode(data, what):
    if not data or not data.strip():
        raise DataError('The %s file is empty.' % what)
    if len(data) > MAX_BYTES:
        raise DataError('The %s file is %.1f MB; the limit is %d MB.' % (what, len(data) / 1e6, MAX_BYTES // 2 ** 20))
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise DataError('The %s file is not UTF-8 text. Save it as "CSV UTF-8" and try again.' % what)


def _read_csv(text, what):
    try:
        reader = csv.DictReader(io.StringIO(text, newline=''))
        header = list(reader.fieldnames or [])
        rows = []
        for r in reader:
            if len(rows) >= MAX_ROWS:
                raise DataError('The %s file has more than %d rows.' % (what, MAX_ROWS))
            # short rows give None, long rows put extras under the key None: keep the named columns. Values are
            # not stripped or changed, so the detector sees exactly what run.py would see.
            rows.append({k: '' if v is None else v for k, v in r.items() if k is not None})
    except csv.Error as e:
        raise DataError('The %s file is not a valid CSV (%s).' % (what, e))
    return header, rows


def parse_applications(data):
    """Bytes of an applications CSV -> list of row dicts with the 11 PS-02 columns. Raises DataError."""
    header, rows = _read_csv(_decode(data, 'applications'), 'applications')
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise DataError('The applications file is missing column(s): %s. Its first line has: %s.' % (
            ', '.join(missing), ', '.join(header)[:300] or 'nothing'))
    if not rows:
        raise DataError('The applications file has a header but no rows.')
    seen = set()
    for n, r in enumerate(rows, start=2):           # line 1 is the header
        aid = r['application_id']
        if not aid.strip():
            raise DataError('Line %d has no application_id.' % n)
        if aid in seen:
            raise DataError('application_id %s appears more than once (again on line %d).' % (aid, n))
        seen.add(aid)
        if r['amount']:
            try:
                ok = math.isfinite(float(r['amount']))
            except ValueError:
                ok = False
            if not ok:
                raise DataError('Line %d (%s): amount %r is not a number.' % (n, aid, r['amount']))
    return [{c: r[c] for c in COLUMNS} for r in rows]


def parse_labels(data, ids):
    """Bytes of an answer key (application_id,ring_id) -> {application_id: ring_id}. Every id must be loaded."""
    header, rows = _read_csv(_decode(data, 'answer key'), 'answer key')
    if 'application_id' not in header or 'ring_id' not in header:
        raise DataError('The answer key needs the columns application_id and ring_id.')
    labels = {}
    for n, r in enumerate(rows, start=2):
        aid, ring = r['application_id'], r['ring_id']
        if not aid.strip() or not ring.strip():
            raise DataError('Line %d of the answer key has an empty application_id or ring_id.' % n)
        if aid not in ids:
            raise DataError('The answer key lists %s, which is not in the loaded applications. '
                            'Load the matching applications file first.' % aid)
        if aid in labels:
            raise DataError('The answer key lists %s twice.' % aid)
        labels[aid] = ring
    if not labels:
        raise DataError('The answer key has no rows.')
    return labels


def parse_families(data):
    _, rows = _read_csv(_decode(data, 'families'), 'families')
    return {r['ring_id']: r['family'] for r in rows if r.get('ring_id') and r.get('family')}


def sample_facts():
    """Size of our test set, for the Load screen: rows, labelled rings and attack families. Read once."""
    if not _SAMPLE_FACTS:
        try:
            with open(SAMPLE['applications'], encoding='utf-8-sig', newline='') as f:
                rows = sum(1 for _ in csv.DictReader(f))
            with open(SAMPLE['labels'], encoding='utf-8-sig', newline='') as f:
                rings = len({r['ring_id'] for r in csv.DictReader(f)})
            with open(SAMPLE['families'], encoding='utf-8-sig', newline='') as f:
                families = len({r['family'] for r in csv.DictReader(f)})
            _SAMPLE_FACTS.update(rows=rows, rings=rings, families=families)
        except (OSError, KeyError, csv.Error):
            return {}
    return dict(_SAMPLE_FACTS)


def _day(ts):
    d = (ts or '').strip()[:10]
    return d if re.match(r'\d{4}-\d{2}-\d{2}$', d) else None


# ---------------------------------------------------------------------------------------------------- the session

class Session:
    """What one user has loaded and detected: the only one on a laptop, one per visitor when hosted.

    `shared` (hosted only) is a SharedSample: the test set already loaded and scored on this server, which the
    session reuses as it is instead of scoring it again for every visitor."""

    def __init__(self, shared=None):
        self.lock = threading.Lock()
        self.shared = shared
        self.clear()

    def _shared(self):
        return self.shared.get() if self.shared is not None else None

    def clear(self):
        self.name = None
        self.rows = []
        self.labels = None
        self.families = {}
        self.res = None
        self.seconds = None
        self.ring_html = None
        self.by_id = {}
        self.by_value = {}
        self.facts = {}
        self.squares = None
        self.cards = None

    # -- load
    def load(self, name, rows, labels=None, families=None):
        self.clear()
        self.name, self.rows = name, rows
        self.labels, self.families = labels, families or {}
        self.by_id = {r['application_id'].lower(): i for i, r in enumerate(rows)}
        self.by_value = {}
        for col, _ in LINK_COLUMNS:               # index of who uses each phone, SIM and account (display only)
            idx = defaultdict(list)
            for i, r in enumerate(rows):
                v = r[col].strip().lower()
                if v:
                    idx[v].append(i)
            self.by_value[col] = idx
        days = sorted(d for d in (_day(r['ts']) for r in rows) if d)
        self.facts = {                            # what the file holds, for the Load screen (display only)
            'phones': len(self.by_value['device_id']), 'sims': len(self.by_value['sim_hash']),
            'accounts': len(self.by_value['payout_account_hash']),
            'pins': len({r['pin_code'].strip() for r in rows if r['pin_code'].strip()}),
            'first': days[0] if days else None, 'last': days[-1] if days else None,
        }

    def load_sample(self):
        t = self._shared()
        if t is not None:                             # the same rows and indexes, shared read-only
            self.clear()
            for k in ('name', 'rows', 'labels', 'families', 'by_id', 'by_value', 'facts'):
                setattr(self, k, getattr(t, k))
            return
        with open(SAMPLE['applications'], 'rb') as f:
            rows = parse_applications(f.read())
        with open(SAMPLE['labels'], 'rb') as f:
            labels = parse_labels(f.read(), {r['application_id'] for r in rows})
        with open(SAMPLE['families'], 'rb') as f:
            fams = parse_families(f.read())
        self.load('Our test set', rows, labels, fams)

    def set_labels(self, labels, families=None):
        if not self.rows:
            raise DataError('Load the applications first, then their answer key.')
        self.labels, self.families = labels, families or {}
        self.ring_html = None

    def load_labels(self, data):
        if not self.rows:
            raise DataError('Load the applications first, then their answer key.')
        self.set_labels(parse_labels(data, {r['application_id'] for r in self.rows}))

    def info(self):
        return {
            'name': self.name, 'rows': len(self.rows), 'columns': COLUMNS,
            'sample': [[r[c] for c in COLUMNS] for r in self.rows[:5]],
            'labels': len(self.labels) if self.labels else 0,
            'label_rings': len(set(self.labels.values())) if self.labels else 0,
            'detected': self.res is not None,
            **self.facts,
        }

    # -- detect
    def run_detect(self):
        if not self.rows:
            raise DataError('Load some applications first.')
        t = self._shared()
        if t is not None and self.rows is t.rows:       # the test set, already scored once on this server; seconds is
            self.res, self.seconds, self.squares, self.cards = t.res, t.seconds, t.squares, t.cards   # how long it took
            self.ring_html = t.ring_html if self.labels is t.labels else None
            return self.detect_summary()
        t0 = time.perf_counter()
        res = detect([dict(r) for r in self.rows])            # copies: detect adds working columns to its rows
        self.seconds = time.perf_counter() - t0
        # round the score exactly as run.py writes it, so every number here matches scores.csv
        self.res = [(float('%.6f' % s), ring, why) for s, ring, why in res]
        self.ring_html = None
        self.cards = None
        self.squares = self._squares()
        return self.detect_summary()

    def _squares(self):
        """One square per application in time order (or per k applications in a big file), for the picture of
        where the rings are. A square is red when the detector gave one of its applications a ring id."""
        order = sorted(range(len(self.rows)), key=lambda i: (parse_ts(self.rows[i]['ts']), i))
        k = max(1, math.ceil(len(order) / MAX_SQUARES))
        sq = {'unit': k, 'ids': [], 'rings': [], 'scores': [], 'n_ring': []}
        for start in range(0, len(order), k):
            grp = order[start:start + k]
            in_ring = [self.res[i][1] for i in grp if self.res[i][1]]
            sq['ids'].append(self.rows[grp[0]]['application_id'])
            sq['rings'].append(in_ring[0] if in_ring else '')
            sq['scores'].append(max(self.res[i][0] for i in grp))
            sq['n_ring'].append(len(in_ring))
        return sq

    def detect_summary(self):
        if self.res is None:
            return None
        rings = defaultdict(list)
        for i, (_, ring, _) in enumerate(self.res):
            if ring:
                rings[ring].append(i)
        top = sorted(rings.items(), key=lambda kv: (-max(self.res[i][0] for i in kv[1]), -len(kv[1]), kv[0]))
        return {
            'seconds': round(self.seconds, 3), 'scored': len(self.res), 'rings': len(rings),
            'in_rings': sum(len(v) for v in rings.values()),
            'top': [{'ring': g, 'size': len(idx), 'score': max(self.res[i][0] for i in idx)} for g, idx in top[:10]],
            'squares': self.squares,
        }

    def ring_cards(self, limit=12):
        """The highest-risk rings with the ring view's own one-sentence description, for the Detect screen."""
        if self.res is None:
            raise DataError('Run the detector first.')
        if self.cards is None:
            norm, person, ts, _, rings = ring_view.build_rings(self.rows, self.res)
            cards = []
            for ring in rings:                         # same order and same sentence as tools/ring_view.py
                idx = ring['idx']
                shared = ring_view.shared_values(idx, norm, ring_view.KINDS)
                if not any(shared.values()) and len({person[i] for i in idx}) == len(idx):
                    shared.update(ring_view.shared_values(idx, norm, ring_view.SOFT_KINDS))   # as ring_section
                headline, people, hours, amount = ring_view.describe(ring, norm, person, ts, shared)
                cards.append({
                    'id': ring['id'], 'score': ring['score'], 'size': len(idx), 'people': people,
                    'amount': amount, 'duration': ring_view.duration(hours), 'headline': headline,
                    'links': {k: len(shared.get(k, [])) for k, _, _ in ring_view.KINDS},
                    'branch': bool(shared.get('ifsc')),
                    'first': ts[idx[0]].isoformat()[:16], 'last': ts[idx[-1]].isoformat()[:16],
                })
            self.cards = cards
        return {'total': len(self.cards), 'rings': self.cards[:max(0, min(limit, MAX_CARDS))]}

    def ring_view(self):
        if self.res is None:
            return None
        if self.ring_html is None:
            self.ring_html = ring_view.render(self.rows, self.res, self.labels, self.families or None,
                                              title='Flagged rings · %s' % self.name)
        return self.ring_html

    # -- look up
    def _card(self, i):
        r = self.rows[i]
        card = {'row': {c: r[c] for c in COLUMNS}}
        if self.res is not None:
            s, ring, why = self.res[i]
            card.update(score=s, ring=ring, reasons=[w for w in (why or '').split('; ') if w])
            card['ring_members'] = [self.rows[j]['application_id'] for j, x in enumerate(self.res)
                                    if ring and x[1] == ring]
        if self.labels is not None:
            card['label'] = self.labels.get(r['application_id'], '')
        linked = []
        for col, what in LINK_COLUMNS:
            v = r[col].strip().lower()
            for j in self.by_value.get(col, {}).get(v, []) if v else []:
                if j != i:
                    o = self.rows[j]
                    linked.append({'application_id': o['application_id'], 'name': o['name'], 'ts': o['ts'],
                                   'shares': what, 'kind': col, 'value': r[col],
                                   'score': self.res[j][0] if self.res is not None else None,
                                   'ring': self.res[j][1] if self.res is not None else None})
        card['linked'] = linked[:MAX_LINKED]
        card['linked_total'] = len(linked)
        return card

    def lookup(self, query):
        """An application id (any case) gives its card; other text searches names. Display only."""
        q = (query or '').strip()
        if not self.rows:
            raise DataError('Load some applications first.')
        if not q:
            raise DataError('Type an application id, such as A00024, or part of a name.')
        i = self.by_id.get(q.lower())
        if i is not None:
            return {'match': self._card(i)}
        words = q.lower().split()
        hits = [i for i, r in enumerate(self.rows) if all(w in r['name'].lower() for w in words)]
        return {'matches': [{'application_id': self.rows[i]['application_id'], 'name': self.rows[i]['name'],
                             'ts': self.rows[i]['ts'],
                             'score': self.res[i][0] if self.res is not None else None,
                             'ring': self.res[i][1] if self.res is not None else None} for i in hits[:MAX_MATCHES]],
                'total': len(hits)}

    # -- evaluate
    def evaluate(self):
        if self.res is None:
            raise DataError('Run the detector first.')
        if not self.labels:
            raise DataError('Nothing to mark against yet. Add an answer key on the Load screen, or use our test '
                            'data.')
        rings = defaultdict(set)
        for aid, g in self.labels.items():
            rings[g].add(aid)
        pred = [{'application_id': r['application_id'], 'fraud_score': s, 'ring_id': g}
                for r, (s, g, _) in zip(self.rows, self.res)]
        total, parts = score_ps02(dict(rings), pred)
        table = family_table(dict(rings), self.families, pred) if self.families else []
        return {'total': total, 'parts': parts, 'true_rings': len(rings), 'positives': len(self.labels),
                'families': [{'family': f, 'rings': n, 'members': m, 'recall': rec, 'ring_recall': rr}
                             for f, n, m, rec, rr in table]}


class SharedSample:
    """The test set loaded and scored once per hosted server, then shared read-only by every visitor's session.
    A small free server can take many seconds to score it, and the answer is the same for everyone. Sessions never
    change what they share: every step replaces a session's attributes instead of changing them in place."""

    def __init__(self):
        self.ready = threading.Event()
        self.session = None

    def warm(self):
        s = Session()
        s.load_sample()
        s.run_detect()
        s.ring_cards()
        s.ring_view()
        self.session = s
        self.ready.set()

    def get(self):
        return self.session if self.ready.is_set() else None


class SessionStore:
    """One Session per visitor (hosted mode), found by a random id in a cookie. Kept in memory only: at most
    `limit` sessions, the one unused longest dropped first, and none kept `idle` seconds after its last use."""

    def __init__(self, limit=MAX_SESSIONS, idle=SESSION_IDLE, shared=None):
        self.limit, self.idle, self.shared = limit, idle, shared
        self.lock = threading.Lock()
        self.items = OrderedDict()                    # id -> [Session, last used], least recently used first

    def get(self, sid, now=None):
        """(id, session, new): the visitor's session, or a new one under a new id if theirs is unknown or gone."""
        now = time.monotonic() if now is None else now
        with self.lock:
            for k in [k for k, (_, t) in self.items.items() if now - t > self.idle]:
                del self.items[k]
            if sid in self.items:
                self.items.move_to_end(sid)
                self.items[sid][1] = now
                return sid, self.items[sid][0], False
            sid = secrets.token_urlsafe(18)
            s = Session(self.shared)
            self.items[sid] = [s, now]
            while len(self.items) > self.limit:
                self.items.popitem(last=False)
            return sid, s, True

    def __len__(self):
        return len(self.items)


def use_hosted_limits():
    """Smaller files for the hosted demo: the detector shares a small CPU with every visitor."""
    global MAX_BYTES, MAX_ROWS
    MAX_BYTES, MAX_ROWS = HOSTED_MAX_BYTES, HOSTED_MAX_ROWS


# ---------------------------------------------------------------------------------------------------- the server

class Handler(BaseHTTPRequestHandler):
    session = None          # set by make_server: the one session on a laptop
    store = None            # or, hosted: a SessionStore with one session per visitor
    quiet = True
    server_version = 'PS02App/1.0'
    ROUTES = {('GET', '/ringview'), ('GET', '/api/state'), ('GET', '/api/rings'), ('GET', '/api/lookup'),
              ('GET', '/api/evaluate'), ('POST', '/api/load-sample'), ('POST', '/api/upload'), ('POST', '/api/detect')}

    def log_message(self, fmt, *args):
        if not self.quiet:
            super().log_message(fmt, *args)

    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if getattr(self, 'new_cookie', None):
            self.send_header('Set-Cookie', self.new_cookie)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), 'application/json; charset=utf-8')

    def _local_host(self):
        # refuse requests addressed to another host name (DNS rebinding): only this computer's own names
        host = (self.headers.get('Host') or '').rsplit(':', 1)[0].strip('[]').lower()
        return host in ('127.0.0.1', 'localhost', '::1')

    def _session(self):
        """The laptop's one session, or (hosted) this visitor's, from the cookie; a new visitor gets a cookie."""
        if self.store is None:
            return self.session
        try:
            jar = SimpleCookie(self.headers.get('Cookie') or '')
        except CookieError:
            jar = SimpleCookie()
        sid, s, new = self.store.get(jar[COOKIE].value if COOKIE in jar else None)
        if new:
            secure = '; Secure' if self.headers.get('X-Forwarded-Proto', '').lower() == 'https' else ''
            self.new_cookie = '%s=%s; Path=/; HttpOnly; SameSite=Lax%s' % (COOKIE, sid, secure)
        return s

    def _route(self, method):
        self.new_cookie = None
        if self.store is None and not self._local_host():
            return self._json(403, {'error': 'This app only answers on localhost.'})
        url = urlparse(self.path)
        q = parse_qs(url.query)
        try:
            if method == 'GET' and url.path == '/':
                return self._send(200, PAGE, 'text/html; charset=utf-8')
            if method == 'GET' and url.path == '/healthz':          # for the hosting service's health check
                return self._send(200, 'ok', 'text/plain; charset=utf-8')
            if (method, url.path) not in self.ROUTES:
                return self._json(404, {'error': 'Not found.'})
            s = self._session()
            if method == 'GET' and url.path == '/ringview':
                with s.lock:
                    page = s.ring_view()
                page = themed_ring_view(page or EMPTY_RING_VIEW, q.get('theme', [''])[0])
                return self._send(200, page, 'text/html; charset=utf-8')
            if method == 'GET' and url.path == '/api/state':
                with s.lock:
                    return self._json(200, {'data': s.info() if s.rows else None, 'detect': s.detect_summary(),
                                            'max_bytes': MAX_BYTES, 'max_rows': MAX_ROWS, 'sample': sample_facts(),
                                            'hosted': self.store is not None,
                                            **({'keep_minutes': self.store.idle // 60} if self.store else {})})
            if method == 'GET' and url.path == '/api/rings':
                try:
                    limit = int(q.get('limit', ['12'])[0])
                except ValueError:
                    raise DataError('limit must be a number.')
                with s.lock:
                    return self._json(200, s.ring_cards(limit))
            if method == 'GET' and url.path == '/api/lookup':
                with s.lock:
                    return self._json(200, s.lookup(q.get('q', [''])[0]))
            if method == 'GET' and url.path == '/api/evaluate':
                with s.lock:
                    return self._json(200, s.evaluate())
            if method == 'POST' and url.path == '/api/load-sample':
                self._body()
                with s.lock:
                    s.load_sample()
                    return self._json(200, {'data': s.info()})
            if method == 'POST' and url.path == '/api/upload':
                kind = q.get('kind', ['applications'])[0]
                name = os.path.basename(q.get('name', ['uploaded.csv'])[0])[:120] or 'uploaded.csv'
                data = self._body()
                with s.lock:
                    if kind == 'applications':
                        s.load(name, parse_applications(data))
                    elif kind == 'labels':
                        s.load_labels(data)
                    else:
                        raise DataError('Unknown upload kind %r.' % kind)
                    return self._json(200, {'data': s.info()})
            if method == 'POST' and url.path == '/api/detect':
                self._body()
                with s.lock:
                    return self._json(200, s.run_detect())
        except TooLarge as e:
            self.close_connection = True
            return self._json(413, {'error': str(e)})
        except DataError as e:
            return self._json(400, {'error': str(e)})
        except Exception as e:                       # show the real cause on the page and in the terminal
            sys.stderr.write('app.py: %s %s failed: %r\n' % (method, self.path, e))
            return self._json(500, {'error': 'Something went wrong: %s' % e})

    def _body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise DataError('Bad Content-Length.')
        if n > MAX_BYTES:
            raise TooLarge('The file is %.1f MB; the limit is %d MB.' % (n / 1e6, MAX_BYTES // 2 ** 20))
        return self.rfile.read(n) if n > 0 else b''

    def do_GET(self):
        self._route('GET')

    def do_POST(self):
        self._route('POST')


class TooLarge(DataError):
    pass


def make_server(host='127.0.0.1', port=8000, session=None, quiet=True, store=None):
    """A server bound to host:port (port 0 picks a free one). Call serve_forever() on it. With a SessionStore
    (hosted) every visitor gets their own session and any host name is answered; without one, the single
    session is the laptop's and only localhost is answered."""
    attrs = {'session': session or Session(), 'quiet': quiet}
    if store is not None:
        attrs.update(store=store, session=None, timeout=60)   # timeout: drop connections that stall mid-request
    handler = type('BoundHandler', (Handler,), attrs)
    return ThreadingHTTPServer((host, port), handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description='PS-02 analyst app on http://127.0.0.1')
    ap.add_argument('--port', type=int, default=None, help='default 8000, or $PORT with --public')
    ap.add_argument('--no-browser', action='store_true', help='do not open the browser')
    ap.add_argument('--verbose', action='store_true', help='log every request')
    ap.add_argument('--public', action='store_true',
                    help='hosted demo: listen on every address, one session per visitor, smaller files')
    a = ap.parse_args(argv)
    if a.public:
        use_hosted_limits()
        port = a.port if a.port is not None else int(os.environ.get('PORT') or 8000)
        shared = SharedSample()
        srv = make_server('0.0.0.0', port, quiet=not a.verbose, store=SessionStore(shared=shared))
        threading.Thread(target=shared.warm, daemon=True).start()   # score the test set once, after the port opens
        print('PS-02 app (hosted demo) listening on port %d' % port, flush=True)
    else:
        srv = None
        first = a.port if a.port is not None else 8000
        for port in range(first, first + 20):          # step past a port that is already in use
            try:
                srv = make_server(port=port, quiet=not a.verbose)
                break
            except OSError:
                continue
        if srv is None:
            sys.exit('No free port between %d and %d. Try --port with another number.' % (first, first + 19))
        url = 'http://127.0.0.1:%d/' % srv.server_address[1]
        print('PS-02 app running at %s  (press Ctrl+C to stop)' % url, flush=True)
        if not a.no_browser:
            threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nstopped')
    finally:
        srv.server_close()


# ---------------------------------------------------------------------------------------------------- the page
# One self-contained page: no external fonts, scripts or images. Every value from a file is put on the page with
# textContent, never as HTML, so a name like <script> shows as text.

EMPTY_RING_VIEW = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font:15px system-ui,sans-serif;
color:#5b6575;margin:40px}</style></head><body>Nothing here yet. Run the detector and the rings will show up.</body></html>"""

# The ring view comes from tools/ring_view.py unchanged. Inside the app it gets one extra style sheet so it matches
# the page's look: the link colours of the app's own charts (checked with the dataviz palette validator; the tool's
# purple for SIM is too close to its blue for colour-blind readers), and on the night look, dark surfaces.
RING_VIEW_RECOLOUR = {   # tool colour -> (paper look, night look); None keeps the tool's colour
    '#1f5fbf': (None, '#338ced'),         # phone
    '#7b3fbf': ('#0e9f8a', '#00a888'),    # SIM
    '#c0561a': (None, '#e76624'),         # bank account
    '#0f7a5a': (None, '#34b37a'),         # bank branch (rings with only a branch and pin code in common)
    '#0f5f6b': (None, '#12a8bc'),         # same person
}
RING_VIEW_NIGHT_CSS = """:root{color-scheme:dark}body{color:#e6eaf7;background:#0c1536}
nav{background:#0f1a3f;border-right-color:rgba(255,255,255,.08)}nav h1{color:#eef1fb}nav p,.legend{color:#9ba6c8}
nav a{border-top-color:rgba(255,255,255,.06);color:#d5dbef}nav a:hover{background:rgba(255,255,255,.05)}
nav a b{color:#ff8a8f}.ring{background:#131d42;border-color:rgba(255,255,255,.09)}.rid{color:#9ba6c8}h2{color:#eef1fb}
.risk{color:#ff8a8f;background:conic-gradient(#ff5c63 calc(var(--r)*1%),rgba(255,255,255,.1) 0)}
.risk::before{background:#131d42}.risk span,.chip span,.why h3,.more,.empty{color:#9ba6c8}
.chip{background:rgba(255,255,255,.05)}.pic{border-top-color:rgba(255,255,255,.08)}
svg text{fill:#dfe4f5}.colhead,.when,.meta{fill:#9ba6c8}.pid{fill:#7d89ad}.band{fill:rgba(255,255,255,.035)}
.dot{fill:#dfe4f5}.edge{opacity:.9}.node{fill:#0b0b0b}
.act{background:rgba(251,179,21,.1);border-color:rgba(251,179,21,.35);color:#f6dfaa}
.truth{color:#9ba6c8;border-top-color:rgba(255,255,255,.12)}
"""
# on a phone the list of rings sits above the open ring instead of beside it
RING_VIEW_PHONE_CSS = """@media (max-width:760px){body{display:block}nav{width:auto;height:auto;max-height:230px;
border-right:0}main{padding:14px 12px}.ring{padding:16px 14px}}
"""


def themed_ring_view(page, theme):
    """The ring view page with the app's look added for theme 'paper' or 'night'; any other theme leaves it as is."""
    if theme not in ('paper', 'night'):
        return page
    night = theme == 'night'
    css = [RING_VIEW_PHONE_CSS] + ([RING_VIEW_NIGHT_CSS] if night else [])
    for old, pair in RING_VIEW_RECOLOUR.items():
        new = pair[1] if night else pair[0]
        if new:   # lines, labels and the legend; dark text on the brighter fill
            css.append('.edge[stroke="%s"]{stroke:%s}rect[fill="%s"]{fill:%s}rect[fill="%s"]+.node{fill:#0b0b0b}'
                       '.legend i[style*="%s"]{background:%s!important}' % (old, new, old, new, old, old, new))
    return page.replace('</head>', '<style id="app-look">\n%s\n</style></head>' % '\n'.join(css), 1)

PAGE = r"""<!DOCTYPE html>
<html lang="en" data-theme="night"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<script>try{var t=localStorage.getItem("ps02-theme");if(t==="night"||t==="paper")document.documentElement.dataset.theme=t}catch(e){}</script>
<title>One Person, Many Phones · PS-02</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Ccircle cx='16' cy='16' r='15' fill='%230b1530'/%3E%3Ccircle cx='16' cy='16' r='10' fill='none' stroke='%23ff8a8f' stroke-width='1.5' stroke-dasharray='2 2'/%3E%3Ccircle cx='16' cy='16' r='5' fill='%23e5484d'/%3E%3C/svg%3E">
<style>
:root{color-scheme:light;
--navy:#0b1530;--navy2:#16245a;--font:Inter,"Inter var",system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",Arial,sans-serif;
--mono:ui-monospace,"SF Mono","JetBrains Mono",Menlo,Consolas,monospace;
/* "paper": light, on a banknote-style background */
--bg:#f3f5f9;--card:#fff;--card-solid:#fff;--surface2:#f8f9fc;--surface2-solid:#f8f9fc;--surface3:#f2f4f8;--input:#fff;
--ink:#14203b;--ink2:#3a4352;--muted:#5b6575;--faint:#8a93a3;--line:#e4e7ee;--line2:#eef0f4;
--brand:#4f5bd5;--brand-hover:#3b46b8;--brand-ink:#3b46b8;--brand-soft:#eef0fd;--brand-soft2:#e2e5fb;--brand-line:#c9cff5;
--red:#e5484d;--red-ink:#b3261e;--red-soft:#fdecec;--err-ink:#7d1712;--err-line:#f5c2c0;
--good:#0aac23;--good-ink:#006c10;--good-soft:#e7f6ea;--ok-line:#bfe6c6;--info-line:#d9ddfa;
--feature-bg:linear-gradient(160deg,#fff 55%,#f2f3ff);--drop-bg:#fafbfe;--drop-line:#c8cee0;
--hero-bg:linear-gradient(135deg,#16245a,#0b1530);--row-hover:#fafbff;
--sq-on:#e5484d;--sq-off:#dde2ea;--sq-hl:#14203b;--track:#e4e7fb;--gauge-track:#edf0f5;--seg-miss:#eceef2;
/* chart colours checked with the dataviz palette validator on this surface */
--k-device_id:#1f5fbf;--k-sim_hash:#0e9f8a;--k-payout_account_hash:#c0561a;
--s1:#4f5bd5;--s2:#0e9f8a;--s3:#f47230;--s1-ink:#fff;--s2-ink:#0b0b0b;--s3-ink:#0b0b0b;
--node-bg:#fff;--node-stroke:#d9dee8;--graph-bg:#fcfcfe;--graph-dot:rgba(20,32,59,.06);
--tip:#0b1530;--tip-ink:#fff;--tip-muted:rgba(255,255,255,.72);
--g1:rgba(79,91,213,.13);--g2:rgba(14,159,138,.13);--g3:rgba(229,72,77,.11);--gmark:rgba(79,91,213,.07);
--glow:radial-gradient(56vw 46vw at 100% 48%,rgba(229,72,77,.06),transparent 64%),radial-gradient(50vw 42vw at 0% 100%,rgba(79,91,213,.08),transparent 62%);
--shadow:0 1px 2px rgba(16,24,40,.05),0 10px 28px -16px rgba(16,24,40,.18)}
/* "night": like the deck's cover */
:root[data-theme="night"]{color-scheme:dark;
--bg:#0a1230;--card:rgba(19,29,66,.80);--card-solid:#131d42;--surface2:rgba(255,255,255,.04);--surface2-solid:#18234c;
--surface3:rgba(255,255,255,.07);--input:rgba(255,255,255,.05);
--ink:#eef1fb;--ink2:#cdd3ea;--muted:#9ba6c8;--faint:#76829f;--line:rgba(255,255,255,.10);--line2:rgba(255,255,255,.065);
--brand:#5c68f0;--brand-hover:#6e7aff;--brand-ink:#b4bbff;--brand-soft:rgba(110,122,255,.16);--brand-soft2:rgba(110,122,255,.26);
--brand-line:rgba(143,152,255,.45);
--red:#ff5c63;--red-ink:#ff9ea2;--red-soft:rgba(255,92,99,.13);--err-ink:#ffc2c4;--err-line:rgba(255,92,99,.35);
--good-ink:#62dd7c;--good-soft:rgba(10,172,35,.15);--ok-line:rgba(98,221,124,.3);--info-line:rgba(143,152,255,.3);
--feature-bg:linear-gradient(160deg,rgba(19,29,66,.85) 50%,rgba(70,40,90,.55));--drop-bg:rgba(255,255,255,.03);
--drop-line:rgba(255,255,255,.22);
--hero-bg:linear-gradient(135deg,rgba(229,72,77,.42),rgba(79,91,213,.38));--row-hover:rgba(255,255,255,.03);
--sq-on:#ff5c63;--sq-off:#222d57;--sq-hl:#ffffff;--track:rgba(255,255,255,.09);--gauge-track:rgba(255,255,255,.10);
--seg-miss:rgba(255,255,255,.08);
--k-device_id:#338ced;--k-sim_hash:#00a888;--k-payout_account_hash:#e76624;
--s1:#7c86ff;--s2:#00a888;--s3:#e76624;--s1-ink:#0b0b0b;--s2-ink:#0b0b0b;--s3-ink:#0b0b0b;
--node-bg:#16214b;--node-stroke:rgba(255,255,255,.16);--graph-bg:rgba(8,14,38,.55);--graph-dot:rgba(255,255,255,.05);
--tip:#eef1fb;--tip-ink:#0b1530;--tip-muted:#4a5573;
--g1:rgba(255,138,143,.14);--g2:rgba(45,212,191,.12);--g3:rgba(143,152,255,.16);--gmark:rgba(255,255,255,.05);
--glow:radial-gradient(56vw 46vw at 100% 48%,rgba(229,72,77,.13),transparent 64%),radial-gradient(50vw 42vw at 0% 100%,rgba(79,91,213,.24),transparent 62%),radial-gradient(42vw 26vw at 45% 0%,rgba(45,212,191,.05),transparent 70%);
--shadow:inset 0 1px 0 rgba(255,255,255,.05),0 18px 40px -24px rgba(0,0,0,.85)}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{scroll-behavior:smooth}
body{margin:0;font:15px/1.5 var(--font);color:var(--ink);background:var(--bg);-webkit-font-smoothing:antialiased;
display:flex;flex-direction:column;min-height:100vh}
body>main{flex:1;width:100%}
body>footer{width:100%}
button,input{font:inherit;color:inherit}
code,.mono{font-family:var(--mono);font-size:.92em}
.ico{flex:none;vertical-align:middle}
.wrap{max-width:1280px;margin:0 auto;padding-left:32px;padding-right:32px;position:relative}

/* header */
.top{position:relative;color:#fff;overflow:hidden;
background:radial-gradient(900px 340px at 88% -30%,rgba(229,72,77,.30),transparent 65%),
radial-gradient(800px 380px at 0% 130%,rgba(79,91,213,.45),transparent 60%),
linear-gradient(135deg,var(--navy),var(--navy2))}
.top::before{content:"";position:absolute;inset:0;pointer-events:none;
background-image:radial-gradient(rgba(255,255,255,.08) 1px,transparent 1.2px);background-size:22px 22px;
-webkit-mask-image:linear-gradient(to bottom,#000,transparent 85%);mask-image:linear-gradient(to bottom,#000,transparent 85%)}
.bar{display:flex;align-items:center;gap:16px;padding-top:20px}
.brand{display:flex;align-items:center;gap:14px}
.logo{width:46px;height:46px;flex:none}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:#ff8a8f}
.name{font-size:22px;font-weight:800;letter-spacing:-.02em;line-height:1.2}
.tchips{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
.tchip{display:inline-flex;align-items:center;gap:7px;font-size:12.5px;font-weight:500;color:rgba(255,255,255,.88);
background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);padding:6px 12px;border-radius:999px}
.tchip .dot{width:7px;height:7px;border-radius:50%;background:#2dd4bf;box-shadow:0 0 0 3px rgba(45,212,191,.25)}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;padding-top:22px}
.step{appearance:none;border:0;background:transparent;cursor:pointer;text-align:left;display:flex;gap:12px;
align-items:center;padding:14px 16px 16px;border-radius:14px 14px 0 0;color:#fff;transition:background .2s;min-width:0}
.step:hover:not(:disabled):not(.on){background:rgba(255,255,255,.07)}
.step .num{width:32px;height:32px;border-radius:50%;display:grid;place-content:center;font-weight:700;font-size:13.5px;
border:1.5px solid rgba(255,255,255,.38);flex:none;transition:all .2s}
.step .tx{min-width:0}
.step .t{display:block;font-weight:650;font-size:15px}
.step .s{display:block;font-size:12.5px;color:rgba(255,255,255,.64);white-space:nowrap;overflow:hidden;
text-overflow:ellipsis}
.step.done .num{background:#2dd4bf;border-color:#2dd4bf;color:var(--navy)}
.step.on{background:var(--bg);color:var(--ink)}
.step.on .s{color:var(--muted)}
.step.on .num{background:var(--brand);border-color:var(--brand);color:#fff;box-shadow:0 0 0 4px rgba(79,91,213,.18)}
.step:disabled{cursor:default;opacity:.42}
.step:focus-visible,.btn:focus-visible,.rc:focus-visible,.seg .blk:focus-visible{outline:3px solid #8f98ff;
outline-offset:2px}

/* layout */
main{padding-top:30px;padding-bottom:36px}
.screen{display:none}
.screen.on{display:block;animation:fade .35s ease}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.head{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;margin-bottom:22px}
.head h2{font-size:34px;line-height:1.16;letter-spacing:-.02em;margin:0;font-weight:750}
.head h2{text-wrap:balance}
.head p{margin:8px 0 0;color:var(--muted);max-width:740px;font-size:16px}
.kicker{font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--brand-ink);margin-bottom:6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:24px;
margin-bottom:18px}
:root[data-theme="night"] .card,:root[data-theme="night"] .rc,:root[data-theme="night"] .kpi{-webkit-backdrop-filter:blur(8px);
backdrop-filter:blur(8px)}
.card.flush{padding:0;overflow:hidden}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-bottom:18px}
.grid2 .card{margin-bottom:0}
h3{font-size:17px;margin:0;letter-spacing:-.01em;font-weight:700}
h4{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:24px 0 10px}
.muted{color:var(--muted)}.small{font-size:13px}
.chead{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:16px}
.chead p{margin:4px 0 0;font-size:13.5px}
.chead.pad{padding:22px 24px 16px;margin:0;border-bottom:1px solid var(--line2)}
.sechead{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:30px 0 14px}

/* buttons and messages */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:9px;border:0;border-radius:12px;padding:11px 18px;
font-weight:650;cursor:pointer;background:var(--brand);color:#fff;text-decoration:none;white-space:nowrap;
box-shadow:0 1px 2px rgba(16,24,40,.12),inset 0 1px 0 rgba(255,255,255,.18);
transition:transform .15s,box-shadow .15s,background .15s}
.btn:hover:not(:disabled):not(.disabled){background:var(--brand-hover);transform:translateY(-1px);
box-shadow:0 8px 20px -8px rgba(79,91,213,.7)}
.btn.lg{padding:15px 26px;font-size:16.5px;border-radius:14px}
.btn.ghost{background:var(--brand-soft);color:var(--brand-ink);box-shadow:none}
.btn.ghost:hover:not(:disabled):not(.disabled){background:var(--brand-soft2);box-shadow:none}
.btn.sm{padding:8px 13px;font-size:13.5px;border-radius:10px}
.btn:disabled,.btn.disabled{opacity:.5;cursor:default}
.btn input[type=file]{display:none}
.spin{width:16px;height:16px;border:2.5px solid rgba(255,255,255,.4);border-top-color:#fff;border-radius:50%;
animation:spin .7s linear infinite;flex:none}
@keyframes spin{to{transform:rotate(360deg)}}
.msg{display:flex;gap:10px;align-items:flex-start;border-radius:14px;padding:12px 16px;margin:0 0 18px;font-size:14px}
.msg .ico{margin-top:1px}
.msg.err{background:var(--red-soft);color:var(--err-ink);border:1px solid var(--err-line)}
.msg.ok{background:var(--good-soft);color:var(--good-ink);border:1px solid var(--ok-line)}
.msg.info{background:var(--brand-soft);color:var(--brand-ink);border:1px solid var(--info-line)}
.badge{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:700;border-radius:999px;
padding:5px 11px;white-space:nowrap}
.badge.good{background:var(--good-soft);color:var(--good-ink)}
.badge.bad,.risk{background:var(--red-soft);color:var(--red-ink)}
.risk{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;font-weight:700;border-radius:999px;
padding:4px 10px;white-space:nowrap}

/* load */
.grid2.start{grid-template-columns:1.3fr 1fr}
.feature{position:relative;overflow:hidden;background:var(--feature-bg);display:flex;align-items:center;gap:20px;padding:30px}
.ftext{flex:1 1 280px;min-width:0;position:relative;z-index:1}
.art{flex:0 1 340px;min-width:0;margin:0;text-align:center;position:relative;z-index:1}
.art svg{display:block;width:100%;height:auto;overflow:visible}
.art text{fill:var(--ink2);font-family:var(--font)}
.art figcaption{font-size:13.5px;font-weight:650;color:var(--ink);margin-top:6px}
.adisc{fill:var(--card-solid);stroke:var(--k-device_id);stroke-width:1.5}
.aphone .ico{color:var(--k-device_id)}
.aline{stroke:var(--red);stroke-width:1.8;stroke-dasharray:1;opacity:.75;animation:draw .7s ease both}
.ahalo{fill:var(--red-soft);stroke:var(--red);stroke-width:1.2;stroke-dasharray:3 4}
.aman{fill:var(--red)}.acore .ico{color:#fff}
.aphone{animation:fade .5s ease both}
.acore{transform-origin:170px 142px;animation:pop .6s 1.35s cubic-bezier(.3,1.5,.5,1) both}
@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes pop{from{opacity:0;transform:scale(.4)}to{opacity:1;transform:none}}
.ibadge{width:46px;height:46px;border-radius:14px;display:grid;place-content:center;background:var(--brand-soft);
color:var(--brand);margin-bottom:14px;flex:none}
.ibadge.ok{background:var(--good-soft);color:var(--good-ink);margin:0}
.feature h3{font-size:22px}
.feature p{color:var(--muted);margin:10px 0 24px;font-size:16.5px;line-height:1.55}
.feature p b{color:var(--ink)}
.upcard{display:flex;flex-direction:column}
.upcard .drop{flex:1}
.drop{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:4px;
border:2px dashed var(--drop-line);border-radius:16px;padding:26px 20px;cursor:pointer;background:var(--drop-bg);
transition:all .15s;min-height:178px}
.drop:hover,.drop.over{border-color:var(--brand);background:var(--brand-soft)}
.drop .ibadge{margin-bottom:8px}
.drop input{display:none}
.dt{font-weight:650;font-size:16px}
.ds{font-size:13px;color:var(--muted)}
.ds u{color:var(--brand-ink);text-decoration-thickness:1.5px;text-underline-offset:2px}
.safe{display:inline-flex;align-items:center;gap:6px;margin-top:10px;color:var(--good-ink)}
.help{margin-top:14px}.help p{font-size:13.5px;color:var(--muted);margin:8px 0}
.help dl{display:grid;grid-template-columns:auto 1fr;gap:5px 14px;margin:10px 0;font-size:13px}
.help dt{font-family:var(--mono);font-size:12.5px;color:var(--ink2)}.help dd{margin:0;color:var(--muted)}
.motto{font-weight:600;color:var(--muted)}
.keyrow{display:flex;align-items:center;gap:12px;margin-top:14px;padding:12px 14px;border:1px solid var(--line);
border-radius:14px}
.keyrow>.ico{color:var(--muted)}
.keyrow .grow{flex:1;font-size:13.5px}
.dhead{display:flex;align-items:center;gap:14px;margin-bottom:18px}
.dname{font-weight:700;font-size:17px}
.dhead .badge{margin-left:auto}
.cta{display:flex;align-items:center;justify-content:flex-end;gap:16px;margin-top:20px}

/* figures */
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-bottom:18px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px;position:relative;
box-shadow:var(--shadow)}
.card .kpi{background:var(--surface2);border-color:var(--line2);box-shadow:none}
.kpi .v{font-size:28px;font-weight:750;letter-spacing:-.02em;line-height:1.15}
.kpi .l{font-size:13px;color:var(--muted);margin-top:3px}
.kpi .kic{position:absolute;right:16px;top:16px;color:var(--faint)}
.kpi .kic.red{color:var(--red)}
.kpi.hero{background:var(--hero-bg);border:0;color:#fff;overflow:hidden}
.kpi.hero .v{font-size:56px;line-height:1;letter-spacing:-.03em}
.kpi.hero .l{color:rgba(255,255,255,.74);font-size:14px;margin-top:8px}
.kpi.hero::after{content:"";position:absolute;right:-34px;bottom:-46px;width:150px;height:150px;border-radius:50%;
border:1.5px dashed rgba(255,138,143,.6);box-shadow:0 0 0 20px rgba(229,72,77,.09)}
.k4{grid-template-columns:1.25fr 1fr 1fr 1fr}
.k3{grid-template-columns:repeat(3,1fr)}

/* tables */
.tablewrap{overflow:auto;border:1px solid var(--line2);border-radius:12px}
.tablewrap.short{max-height:320px}
table{border-collapse:collapse;width:100%;font-size:13px}
th{position:sticky;top:0;background:var(--surface2-solid);color:var(--muted);font-weight:650;font-size:11.5px;text-transform:uppercase;
letter-spacing:.05em;text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:9px 12px;border-bottom:1px solid var(--line2);white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover td{background:var(--row-hover)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.mono{font-family:var(--mono);font-size:12.5px;color:var(--ink2)}
#load-table th{text-transform:none;letter-spacing:0;font-size:12px}
#load-table th,#load-table td{padding:8px 10px}
a.link{color:var(--brand-ink);font-weight:600;cursor:pointer;text-decoration:none;font-family:var(--mono);font-size:12.5px}
a.link:hover{text-decoration:underline}
details summary{cursor:pointer;color:var(--brand-ink);font-weight:600;font-size:13.5px;width:max-content}
details[open] summary{margin-bottom:10px}

/* detect */
.empty{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:20px;min-height:340px}
.empty .big{width:104px;height:104px;box-shadow:0 0 0 26px var(--brand-soft),0 0 0 54px var(--surface2);margin:44px 0 40px;border-radius:50%;display:grid;place-content:center;background:var(--brand-soft);
color:var(--brand-ink);flex:none;border:1.5px dashed var(--brand-line)}
.empty b{font-size:21px;display:block;margin-bottom:2px}
.legend{display:flex;gap:18px;font-size:13px;color:var(--ink2);flex-wrap:wrap}
.legend span{display:inline-flex;align-items:center;gap:7px;white-space:nowrap}
.legend b{font-variant-numeric:tabular-nums}
.sw{width:11px;height:11px;border-radius:3px;display:inline-block;flex:none}
.wf{position:relative}
#waffle{display:block;touch-action:none}
.axis{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted);margin-top:10px}
.axis .mid{display:inline-flex;align-items:center;gap:6px;color:var(--faint)}
.rings{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.rings .msg{grid-column:1/-1}
.rc{appearance:none;text-align:left;cursor:pointer;background:var(--card);border:1px solid var(--line);border-radius:16px;
padding:16px 18px;display:flex;flex-direction:column;gap:12px;box-shadow:var(--shadow);
transition:transform .15s,box-shadow .15s,border-color .15s}
.rc:hover{transform:translateY(-3px);border-color:var(--brand-line);box-shadow:0 16px 32px -18px rgba(20,32,59,.45)}
.rc-top{display:flex;justify-content:space-between;align-items:center;gap:10px}
.rid{font-family:var(--mono);font-size:12px;color:var(--muted);letter-spacing:.04em}
.rc-h{font-weight:650;font-size:15px;line-height:1.42;color:var(--ink)}
.rc-links{display:flex;gap:6px;flex-wrap:wrap}
.chip{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;color:var(--ink2);background:var(--surface3);
border-radius:999px;padding:4px 10px 4px 8px;white-space:nowrap}
.rc-foot{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:12.5px;color:var(--muted);
border-top:1px solid var(--line2);padding-top:10px;margin-top:auto}
.rc-go{display:inline-flex;align-items:center;gap:4px;color:var(--brand-ink);font-weight:650}

/* explore */
.search{display:flex;align-items:center;gap:12px;border:1.5px solid var(--line);border-radius:14px;padding:6px 6px 6px 16px;
background:var(--input);transition:border-color .15s,box-shadow .15s}
.search:focus-within{border-color:var(--brand);box-shadow:0 0 0 4px rgba(79,91,213,.12)}
.search>.ico{color:var(--faint)}
.search input{flex:1;border:0;outline:0;font-size:16.5px;padding:9px 0;background:transparent;min-width:0}
kbd{font-family:var(--mono);font-size:12px;border:1px solid var(--line);border-bottom-width:2px;border-radius:6px;
padding:1px 7px;color:var(--muted)}
.lk-head{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.avatar{width:60px;height:60px;border-radius:50%;display:grid;place-content:center;font-weight:750;font-size:21px;flex:none;
background:var(--brand-soft);color:var(--brand-ink)}
.lk.bad .avatar{background:var(--red-soft);color:var(--red-ink)}
.lk.okay .avatar{background:var(--good-soft);color:var(--good-ink)}
.lk-name{font-size:24px;font-weight:750;letter-spacing:-.02em;line-height:1.2}
.lk-meta{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13.5px;color:var(--muted);margin-top:6px;align-items:center}
.pill{font-family:var(--mono);font-size:12.5px;background:var(--surface3);border-radius:7px;padding:2px 8px;color:var(--ink2)}
.lk-right{margin-left:auto;display:flex;align-items:center;gap:16px}
.gauge{width:78px;height:78px;border-radius:50%;display:grid;place-content:center;position:relative;flex:none}
.gauge::before{content:"";position:absolute;inset:8px;border-radius:50%;background:var(--card-solid)}
.gauge b{position:relative;font-size:20px;text-align:center;line-height:1}
.gauge small{position:relative;display:block;font-size:10px;color:var(--muted);font-weight:700;text-align:center;
margin-top:3px;text-transform:uppercase;letter-spacing:.08em}
.verdict{display:flex;gap:11px;align-items:center;border-radius:14px;padding:12px 16px;min-width:240px}
.verdict b{display:block;font-size:15.5px}
.verdict span{display:block;font-size:13px}
.verdict.bad{background:var(--red-soft);color:var(--red-ink)}
.verdict.ok{background:var(--good-soft);color:var(--good-ink)}
.truth{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;color:var(--muted);border:1px dashed var(--line);
border-radius:8px;padding:3px 9px;margin-top:14px}
.lk-sec{margin-top:24px}
.lk-sec h4{margin-top:0}
.reasons{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.reasons li{display:flex;gap:10px;align-items:flex-start;background:var(--surface2);border-radius:12px;padding:10px 14px}
.reasons li .ico{margin-top:2px}
.lk.bad .reasons .ico{color:var(--red)}
.lk.okay .reasons .ico{color:var(--faint)}
.graphbox{border:1px solid var(--line2);border-radius:14px;padding:16px;background:
radial-gradient(var(--graph-dot) 1px,transparent 1.2px) 0 0/18px 18px,var(--graph-bg)}
.graph{display:block;width:100%;max-width:1000px;height:auto;margin:0 auto}
.graph text{font-family:var(--font)}
.graph .mono{font-family:var(--mono)}
.graph .node{cursor:pointer}
.graph .node:hover .box{stroke:var(--brand);stroke-width:2}
.graph .box{fill:var(--node-bg);stroke:var(--node-stroke);stroke-width:1.2}
.graph .self .box{stroke:var(--brand);stroke-width:2}
.graph .t1{fill:var(--ink)}.graph .t2{fill:var(--muted)}
.fields{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px 18px;font-size:13px;
margin-top:6px}
.fields span{display:block;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.06em}
.fields b{font-family:var(--mono);font-weight:500;font-size:12.5px;word-break:break-all}
iframe{display:block;width:100%;height:80vh;border:0;background:var(--bg)}

/* evaluate */
.score-top{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:20px;flex-wrap:wrap}
.hero-n{font-size:76px;font-weight:800;letter-spacing:-.045em;line-height:1}
.hero-n .of{font-size:26px;font-weight:650;color:var(--faint);letter-spacing:-.01em;margin-left:8px}
.formula{font-size:13.5px;color:var(--ink2);background:var(--surface2);border:1px solid var(--line2);border-radius:12px;
padding:10px 14px}
.formula i{font-style:normal;color:var(--faint);margin:0 5px}
.seg{display:flex;gap:2px;height:28px}
.seg .blk{border-radius:4px;display:flex;align-items:center;padding:0 10px;font-size:13px;font-weight:700;min-width:0;
cursor:default;transition:filter .15s}
.seg .blk:hover,.seg .blk:focus{filter:brightness(1.08)}
.seg-legend{display:flex;flex-wrap:wrap;gap:8px 22px;margin-top:12px;font-size:13px;color:var(--ink2)}
.seg-legend span{display:inline-flex;align-items:center;gap:7px}
.part .top2{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:650;color:var(--ink2)}
.part .v{font-size:32px;margin-top:8px}
.part .pts{margin-top:10px;padding-top:10px;border-top:1px solid var(--line2);font-size:13px;color:var(--ink2)}
.part .pts b{font-variant-numeric:tabular-nums}
.meters{display:grid;grid-template-columns:minmax(190px,1.2fr) minmax(150px,.8fr) 1fr 1fr}
.meters>div{padding:12px 10px;border-bottom:1px solid var(--line2);display:flex;align-items:center;gap:12px;min-width:0}
.meters>div:nth-last-child(-n+4){border-bottom:0}
.meters .mh{font-size:11.5px;font-weight:650;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);
padding-top:0;border-bottom:1px solid var(--line)}
.fname b{display:block;font-weight:650}
.meter{flex:1;height:8px;border-radius:999px;background:var(--track);overflow:hidden}
.meter i{display:block;height:100%;border-radius:999px;background:var(--brand);width:0;
transition:width .9s cubic-bezier(.2,.7,.2,1)}
.ml{display:none}
.mv{width:46px;text-align:right;font-variant-numeric:tabular-nums;font-weight:650;font-size:13.5px}

/* the banknote-style background: guilloché, the fine line pattern printed on notes and cheques */
#bgfx{position:fixed;inset:0;z-index:-1;pointer-events:none;overflow:hidden;background:var(--glow)}
#bgfx svg,.hfx svg{display:block}
.gl{fill:none;stroke-width:.8}.g1{stroke:var(--g1)}.g2{stroke:var(--g2)}.g3{stroke:var(--g3)}
.gmark{fill:var(--gmark);font-weight:800;font-family:var(--font)}
.hfx{position:absolute;right:-170px;top:-300px;width:780px;height:780px;pointer-events:none}
.hfx .gl{stroke:rgba(255,255,255,.075)}.hfx .g3{stroke:rgba(255,138,143,.16)}
.top>.wrap{z-index:1}
.tbtn{cursor:pointer}.tbtn:hover{background:rgba(255,255,255,.16)}
/* misc */
#tip{position:fixed;z-index:50;pointer-events:none;background:var(--tip);color:var(--tip-ink);border-radius:10px;padding:8px 11px;
font-size:12.5px;line-height:1.45;box-shadow:0 10px 30px -10px rgba(0,0,0,.5);max-width:300px}
#tip span{color:var(--tip-muted)}
footer{color:var(--faint);font-size:12.5px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;
padding-top:16px;padding-bottom:30px;border-top:1px solid var(--line)}
@media (max-width:1020px){.grid2,.grid2.start,.k3,.k4,.rings{grid-template-columns:1fr}.steps{grid-template-columns:repeat(2,1fr)}
.tchips{display:none}.meters{grid-template-columns:1fr 1fr}.lk-right{margin-left:0}}
@media (max-width:640px){.wrap{padding-left:16px;padding-right:16px}
.bar{padding-top:16px}.eyebrow{font-size:10px;letter-spacing:.1em}.name{font-size:20px}.logo{width:42px;height:42px}
.tchips{display:flex}.tchip:not(.tbtn){display:none}
.steps{grid-template-columns:repeat(4,1fr);gap:2px;padding-top:16px}
.step{flex-direction:column;align-items:center;gap:6px;padding:10px 2px 12px}.step .s{display:none}.step .t{font-size:13px}
.head,.chead{flex-direction:column;align-items:stretch;gap:14px}.head h2{font-size:26px}
.card{padding:18px}.card.flush{padding:0}.feature{flex-direction:column;align-items:stretch;padding:22px}
.ftext{flex:none}.art{flex:none;width:100%;max-width:320px;margin:0 auto}.feature .btn.lg{width:100%}
.kpis:not(.k3){grid-template-columns:1fr 1fr}.k4 .hero,.k4 .kpi:last-child,.kpis:not(.k3):not(.k4) .kpi:last-child:nth-child(odd){grid-column:1/-1}.kpi{padding:14px}.kpi .v{font-size:24px}.kpi .l{font-size:12.5px}
.dhead{flex-wrap:wrap}.dhead .badge{margin-left:0}.empty{min-height:300px}
.lk-right{width:100%}.verdict{min-width:0;flex:1}.graphbox{overflow-x:auto}.graph{min-width:760px}
.sechead{flex-direction:column;align-items:stretch}.search{padding-left:12px}kbd{display:none}
.hero-n{font-size:64px}.meters .mh{display:none}.meters{grid-template-columns:1fr 1fr}
.meters>div{border-bottom:0;padding:4px 6px;flex-wrap:wrap;gap:4px 8px}.ml{display:block;width:100%;font-size:12px;color:var(--muted)}.meters>.fname{padding-top:16px}.meters>.small{padding-top:16px;justify-content:flex-end}
.meters>div:nth-child(4n){border-bottom:1px solid var(--line2);padding-bottom:16px}
.meters>div:nth-child(4n+3){border-bottom:1px solid var(--line2);padding-bottom:16px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}html{scroll-behavior:auto}}
</style></head>
<body>
<div id="bgfx" aria-hidden="true"></div>
<header class="top">
<div class="hfx" id="hfx" aria-hidden="true"></div>
<div class="wrap bar">
<div class="brand">
<svg class="logo" viewBox="0 0 44 44" aria-hidden="true">
<circle cx="22" cy="22" r="21" fill="rgba(255,255,255,.06)" stroke="rgba(255,255,255,.18)"/>
<circle cx="22" cy="22" r="14" fill="none" stroke="#ff8a8f" stroke-width="1.3" stroke-dasharray="2.5 2.5" opacity=".75"/>
<g stroke="#ff8a8f" stroke-width="1.4" opacity=".9"><line x1="22" y1="22" x2="22" y2="8"/><line x1="22" y1="22" x2="34.1" y2="15"/>
<line x1="22" y1="22" x2="34.1" y2="29"/><line x1="22" y1="22" x2="22" y2="36"/><line x1="22" y1="22" x2="9.9" y2="29"/>
<line x1="22" y1="22" x2="9.9" y2="15"/></g>
<g fill="#0b1530" stroke="#ff8a8f" stroke-width="1.6"><circle cx="22" cy="8" r="2.6"/><circle cx="34.1" cy="15" r="2.6"/>
<circle cx="34.1" cy="29" r="2.6"/><circle cx="22" cy="36" r="2.6"/><circle cx="9.9" cy="29" r="2.6"/>
<circle cx="9.9" cy="15" r="2.6"/></g>
<circle cx="22" cy="22" r="5.6" fill="#e5484d"/>
</svg>
<div><div class="eyebrow">Fraud-ring detection for instant loans</div><div class="name">One Person, Many Phones</div></div>
</div>
<div class="tchips">
<span class="tchip"><span class="dot"></span><span id="mode-text">Online demo</span></span>
<span class="tchip team">Team kpn_balance · PS-02</span>
<button class="tchip tbtn" id="theme-btn" type="button"></button>
</div>
</div>
<nav class="wrap steps" id="tabs" role="tablist">
<button class="step on" data-s="load" data-n="1" role="tab"><span class="num">1</span><span class="tx"><span class="t">Load</span>
<span class="s">Start here</span></span></button>
<button class="step" data-s="detect" data-n="2" role="tab" disabled><span class="num">2</span><span class="tx">
<span class="t">Detect</span><span class="s">Find the rings</span></span></button>
<button class="step" data-s="explore" data-n="3" role="tab" disabled><span class="num">3</span><span class="tx">
<span class="t">Explore</span><span class="s">Meet the rings</span></span></button>
<button class="step" data-s="evaluate" data-n="4" role="tab" disabled><span class="num">4</span><span class="tx">
<span class="t">Evaluate</span><span class="s">Check the score</span></span></button>
</nav>
</header>

<main class="wrap">

<section class="screen on" id="s-load">
<div class="head"><div><div class="kicker">Load applications</div><h2>Fifty applications. Fifty names. One person?</h2>
<p>Let's find out.</p></div></div>
<div class="grid2 start">
<div class="card feature">
<div class="ftext">
<div class="ibadge" data-icon="db" data-size="22"></div>
<h3>Our test set</h3>
<p><b id="n-apps">5,000</b> loan applications. <b id="n-rings">40</b> fraud rings hiding among honest families.
Can you spot them?</p>
<button class="btn lg" id="use-sample"><span data-icon="play" data-size="18"></span>Use our test data</button>
</div>
<figure class="art"><div id="art"></div><figcaption>Six applications. Six phones. One person.</figcaption></figure>
</div>
<div class="card upcard">
<label class="drop" id="drop"><input type="file" id="file-apps" accept=".csv,text/csv">
<span class="ibadge" data-icon="upload" data-size="22"></span>
<span class="dt">Try your own file</span>
<span class="ds">Drop it here or <u>browse your computer</u></span>
<span class="ds safe"><span data-icon="lock" data-size="14"></span><span id="privacy">Your file is never saved.</span></span>
</label>
<div class="keyrow"><span data-icon="key" data-size="18"></span>
<div class="grow"><b>Know the answers?</b> <span class="muted">Add them to see the score.</span></div>
<label class="btn ghost sm disabled" id="labels-btn" title="Load applications first"><input type="file" id="file-labels"
accept=".csv,text/csv" disabled>Add answer key</label></div>
<details class="help"><summary>What file do I need?</summary>
<p>A CSV saved as UTF-8, up to <span id="max-mb">30</span> MB, with one application per row and these 11 columns:</p>
<dl id="file-cols"></dl>
<p>The answer key is optional: a CSV with the columns <code>application_id</code> and <code>ring_id</code>, listing only
the applications that belong to a ring.</p>
<p id="keep-note"></p></details>
</div>
</div>
<div id="load-msg"></div>
<div class="card" id="load-info" hidden>
<div class="dhead"><div class="ibadge ok" data-icon="file" data-size="22"></div>
<div><div class="dname" id="d-name"></div><div class="muted small" id="d-sub"></div></div>
<span class="badge good"><span data-icon="check" data-size="14"></span>Loaded</span></div>
<div class="kpis" id="load-stats"></div>
<h4>First rows</h4>
<div class="tablewrap"><table id="load-table"></table></div>
<div class="cta"><span class="muted small">Ready? Let's see who is connected.</span>
<button class="btn" id="to-detect">Go to Detect<span data-icon="arrow" data-size="16"></span></button></div>
</div>
</section>

<section class="screen" id="s-detect">
<div class="head"><div><div class="kicker">Detect rings</div><h2>Names are easy to change. Bank accounts are harder.</h2>
<p>We follow what people share: phones, SIMs and bank accounts.</p></div>
<button class="btn lg" id="run-detect"><span data-icon="play" data-size="18"></span>Run detector</button></div>
<div id="detect-msg"></div>
<div class="card empty" id="detect-empty"><div class="big" data-icon="target" data-size="30"></div>
<div><b id="detect-empty-t">The applications are waiting.</b><span class="muted">Press Run detector to see which ones belong together.</span>
</div></div>
<div id="detect-info" hidden>
<div class="kpis k4">
<div class="kpi hero"><div class="v" id="k-rings">0</div><div class="l">rings found</div></div>
<div class="kpi"><span class="kic" data-icon="clock" data-size="18"></span><div class="v" id="k-time">0</div>
<div class="l">to score every application</div></div>
<div class="kpi"><span class="kic" data-icon="users" data-size="18"></span><div class="v" id="k-scored">0</div>
<div class="l">applications scored</div></div>
<div class="kpi"><span class="kic red" data-icon="alert" data-size="18"></span><div class="v" id="k-inrings">0</div>
<div class="l" id="k-inrings-l">applications in rings</div></div>
</div>
<div class="card">
<div class="chead"><div><h3>Where the rings are</h3><p class="muted" id="waffle-cap"></p></div>
<div class="legend"><span><i class="sw" style="background:var(--sq-on)"></i>In a ring <b id="lg-in"></b></span>
<span><i class="sw" style="background:var(--sq-off)"></i>Not in a ring <b id="lg-out"></b></span></div></div>
<div class="wf"><canvas id="waffle" aria-label="Every application as a square; red squares are in a flagged ring"></canvas></div>
<div class="axis"><span id="ax-first"></span><span class="mid">arrival order<span data-icon="arrow" data-size="14"></span></span>
<span id="ax-last"></span></div>
<details class="lk-sec" id="members-box"><summary id="members-sum">View ring members as a table</summary>
<div class="tablewrap short"><table id="members-table"></table></div></details>
</div>
<div class="sechead"><div><h3>Highest-risk rings</h3><p class="muted small" style="margin:4px 0 0">Open one to see who
is in it and what gave them away.</p></div>
<button class="btn ghost" id="see-all"><span>See all <span id="all-n"></span> rings</span><span data-icon="arrow"
data-size="16"></span></button></div>
<div class="rings" id="ring-cards"></div>
</div>
</section>

<section class="screen" id="s-explore">
<div class="head"><div><div class="kicker">Explore</div><h2>Families share phones too.</h2>
<p>So we never flag anyone without a reason you can read. Look someone up, or open a ring.</p></div></div>
<div class="card">
<form class="search" id="search"><span data-icon="search" data-size="20"></span>
<input id="q" placeholder="Try A00024 or Nayak" autocomplete="off" aria-label="Application id or name">
<kbd title="Press / to search">/</kbd><button class="btn">Look up</button></form>
</div>
<div id="lookup"></div>
<div class="card flush">
<div class="chead pad"><div><h3>All flagged rings</h3><p class="muted">Highest risk first: who is in it, what they
share and what to do next.</p></div>
<a class="btn ghost sm" id="rv-full" href="/ringview" target="_blank" rel="noopener">Open full screen<span data-icon="ext" data-size="15"></span></a></div>
<iframe id="rings" title="Ring view" src="about:blank"></iframe>
</div>
</section>

<section class="screen" id="s-evaluate">
<div class="head"><div><div class="kicker">Evaluate</div><h2>So, did we catch them?</h2>
<p>We mark our own work with the official PS-02 score. The detector never sees the answer key.</p></div></div>
<div id="eval-msg"></div>
<div id="eval-info" hidden>
<div class="card">
<div class="score-top"><div><div class="hero-n"><span id="e-total">0</span><span class="of">/ 100</span></div>
<div class="muted" style="margin-top:8px">official PS-02 score · <span id="e-name"></span></div></div>
<div class="formula">50 × members caught <i>+</i> 25 × ring precision <i>+</i> 25 × ring recall</div></div>
<div class="seg" id="seg"></div>
<div class="seg-legend" id="seg-legend"></div>
</div>
<div class="kpis k3" id="e-parts"></div>
<div class="card" id="fam-card"><div class="chead"><div><h3>By attack family</h3>
<p class="muted">Every ring has its own trick. Here is how we did against each one, misses included.</p>
<details class="help"><summary>How is this counted?</summary><p>Members caught: the share of ring members scored above the
line where only 2% of honest applications would be flagged. Rings recovered: the share of rings we found as one group that
overlaps the real ring by at least half.</p></details></div></div>
<div class="meters" id="fam"></div></div>
</div>
</section>

</main>
<footer class="wrap"><span>Team kpn_balance · PS-02 One Person, Many Phones</span>
<span class="motto">Fast loans for the honest many. A closed door for the few.</span></footer>
<div id="tip" role="tooltip" hidden></div>

<script>
"use strict";
const $ = id => document.getElementById(id);
const SVGNS = "http://www.w3.org/2000/svg";
const RM = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const GOOD = "#0aac23", CRIT = "#dc3c3d";      // status colours: the same in both themes
// theme colours live in CSS variables (checked with the dataviz palette validator for each theme's surface)
const LOCAL = ["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
const FIELDS = {   // the 11 PS-02 columns: a heading for tables, and what to put in the file
  application_id: ["Application", "a different id for every application"],
  ts: ["Applied", "date and time, like 2026-09-01T10:00:00"],
  name: ["Name", "the applicant's name"], dob: ["Born", "date of birth, like 1990-01-31"],
  pin_code: ["Pin code", "6-digit pin code"], device_id: ["Phone", "id of the phone used"],
  sim_hash: ["SIM", "id of the SIM card"], payout_account_hash: ["Bank account", "id of the account the loan is paid into"],
  ifsc: ["Branch", "the bank branch's IFSC code"], amount: ["Amount", "rupees asked for"],
  channel: ["Channel", "how they applied, such as android or web"],
};
const field = c => FIELDS[c] ? FIELDS[c][0] : c;
const KIND = {
  device_id: {one: "phone", many: "phones", icon: "phone", col: "var(--k-device_id)"},
  sim_hash: {one: "SIM", many: "SIMs", icon: "sim", col: "var(--k-sim_hash)"},
  payout_account_hash: {one: "bank account", many: "bank accounts", icon: "bank", col: "var(--k-payout_account_hash)"},
};
const cssv = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const ICONS = {
  phone: [["rect", {x: 7, y: 2.5, width: 10, height: 19, rx: 2.2}], ["path", {d: "M11 18.5h2"}]],
  sim: [["path", {d: "M7 2.5h7l5 5v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-15a2 2 0 0 1 2-2z"}],
        ["rect", {x: 8.5, y: 11, width: 7, height: 7, rx: 1.2}]],
  lock: [["rect", {x: 5, y: 10.5, width: 14, height: 10, rx: 2.4}], ["path", {d: "M8 10.5V7.5a4 4 0 0 1 8 0v3"}]],
  bank: [["path", {d: "M3 9.5 12 4l9 5.5"}], ["path", {d: "M5 10v8M9.7 10v8M14.3 10v8M19 10v8"}], ["path", {d: "M3 21h18"}]],
  user: [["circle", {cx: 12, cy: 8, r: 4}], ["path", {d: "M4.5 21c.8-4 4-6 7.5-6s6.7 2 7.5 6"}]],
  users: [["circle", {cx: 9, cy: 8, r: 3.5}], ["path", {d: "M2.5 20c.7-3.6 3.4-5.5 6.5-5.5s5.8 1.9 6.5 5.5"}],
          ["path", {d: "M16 4.6a3.5 3.5 0 0 1 0 6.8M18.5 14.8c1.6.8 2.7 2.5 3 5.2"}]],
  search: [["circle", {cx: 11, cy: 11, r: 7}], ["path", {d: "M20.5 20.5 16 16"}]],
  upload: [["path", {d: "M12 15V4M7 9l5-5 5 5"}], ["path", {d: "M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"}]],
  play: [["path", {d: "M7 4.5v15l12.5-7.5z", fill: "currentColor"}]],
  check: [["path", {d: "M5 12.5l4.5 4.5L19 7.5"}]],
  alert: [["path", {d: "M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"}],
          ["path", {d: "M12 9.5v4.5M12 17.5h.01"}]],
  info: [["circle", {cx: 12, cy: 12, r: 9}], ["path", {d: "M12 11v5M12 7.5h.01"}]],
  arrow: [["path", {d: "M5 12h14M13 6l6 6-6 6"}]],
  file: [["path", {d: "M14 2.5H6.5a2 2 0 0 0-2 2v15a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V8z"}], ["path", {d: "M14 2.5V8h5.5"}],
         ["path", {d: "M8.5 13h7M8.5 17h7"}]],
  db: [["ellipse", {cx: 12, cy: 5.5, rx: 8, ry: 3}], ["path", {d: "M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13"}],
       ["path", {d: "M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"}]],
  clock: [["circle", {cx: 12, cy: 12, r: 9}], ["path", {d: "M12 7v5l3.2 2"}]],
  key: [["circle", {cx: 7.5, cy: 15.5, r: 4}], ["path", {d: "m10.4 12.6 9.1-9.1M16.5 6.5l3 3M14.5 8.5l2 2"}]],
  ext: [["path", {d: "M14 4h6v6M20 4l-9 9"}], ["path", {d: "M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"}]],
  target: [["circle", {cx: 12, cy: 12, r: 9}], ["circle", {cx: 12, cy: 12, r: 5}],
           ["circle", {cx: 12, cy: 12, r: 1.3, fill: "currentColor"}]],
  dot: [["circle", {cx: 12, cy: 12, r: 3.5, fill: "currentColor"}]],
  sun: [["circle", {cx: 12, cy: 12, r: 4}],
        ["path", {d: "M12 2.5v2M12 19.5v2M4.6 4.6 6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"}]],
  moon: [["path", {d: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"}]],
};

// ---- small helpers: every value from a file goes on the page as text, never as HTML
function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null) continue;
    if (k === "text") e.textContent = v;
    else if (k === "on") e.addEventListener("click", v);
    else if (k === "cls") e.className = v;
    else e.setAttribute(k, v);
  }
  for (const k of kids) if (k != null && k !== false) e.append(k);
  return e;
}
function sv(tag, attrs, ...kids) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v != null) e.setAttribute(k, v);
  for (const k of kids) if (k != null) e.append(k);
  return e;
}
function icon(name, size, extra) {
  const s = sv("svg", Object.assign({viewBox: "0 0 24 24", width: size || 18, height: size || 18, fill: "none",
    stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true", class: "ico"}, extra || {}));
  for (const [t, a] of ICONS[name]) s.append(sv(t, a));
  return s;
}
function clear(e) { while (e.firstChild) e.firstChild.remove(); return e; }
const nf = new Intl.NumberFormat("en-IN");
const fmt = n => nf.format(n);
function rupees(x) { x = Math.round(x); return x >= 100000 ? "₹" + (x / 100000).toFixed(1) + " lakh" : "₹" + nf.format(x); }
function day(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? (+m[3]) + " " + MONTHS[+m[2] - 1] + " " + m[1] : (iso || "");
}
function when(iso) { const t = /T(\d{2}:\d{2})/.exec(iso || ""); return day(iso) + (t ? ", " + t[1] : ""); }
function pct(x, d) { return (100 * x).toFixed(d == null ? 1 : d) + "%"; }
function short(v) { return v && v.length > 14 ? v.slice(0, 7) + "…" + v.slice(-4) : (v || ""); }
function trunc(s, n) { s = s || ""; return s.length > n ? s.slice(0, n - 1) + "…" : s; }
function initials(name) {
  const w = (name || "?").trim().split(/\s+/);
  return ((w[0] || "?").charAt(0) + (w.length > 1 ? w[w.length - 1].charAt(0) : "")).toUpperCase();
}
function human(f) {
  return f.split("_").map((w, i) => ["kyc", "sim", "id"].includes(w) ? w.toUpperCase()
    : i ? w : w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
}
function countUp(node, to, f) {
  if (RM) { node.textContent = f(to); return; }
  const t0 = performance.now(), dur = 900;
  const tick = t => {
    const p = Math.min(1, (t - t0) / dur);
    node.textContent = f(p < 1 ? to * (1 - Math.pow(1 - p, 3)) : to);
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
function table(t, head, rows, cls) {
  clear(t);
  t.append(el("thead", {}, el("tr", {}, ...head.map((h, i) => el("th", {cls: cls && cls[i] === "num" ? "num" : null,
    text: h})))));
  const body = el("tbody");
  for (const r of rows) body.append(el("tr", {}, ...r.map((c, i) => {
    const td = el("td", {cls: cls ? cls[i] || null : null}); td.append(c == null ? "" : c); return td; })));
  t.append(body);
}
function msg(box, kind, text) {
  clear(box).append(el("div", {cls: "msg " + kind, role: kind === "err" ? "alert" : "status"},
    icon(kind === "err" ? "alert" : kind === "ok" ? "check" : "info", 18), el("div", {text})));
}
function busy(b, text) { b.disabled = true; b._kids = [...b.childNodes]; clear(b).append(el("span", {cls: "spin"}), text); }
function idle(b, kids) { b.disabled = false; clear(b); for (const k of kids || b._kids) b.append(k); }
const tip = $("tip");
function showTip(x, y, lines) {
  clear(tip);
  for (const [strong, weak] of lines) tip.append(el("div", {}, el("b", {text: strong}), weak ? el("span", {text: " " + weak}) : null));
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  let left = x + 14, top = y + 16;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  tip.style.left = left + "px"; tip.style.top = top + "px";
}
function hideTip() { tip.hidden = true; }
function link(text, fn) { return el("a", {cls: "link", text, href: "#", on: e => { e.preventDefault(); fn(); }}); }

async function api(method, path, body) {
  const down = LOCAL ? "The app stopped answering. Is app.py still running?"
    : "We lost the connection. Wait a few seconds, then try again.";
  let r, j;
  try { r = await fetch(path, {method, body}); } catch (e) { throw new Error(down); }
  try { j = await r.json(); } catch (e) { throw new Error(down); }
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}

// ---- steps
const state = {data: null, detect: null, eval: null, maxBytes: 30 * 1048576};
const tabs = {};
for (const b of $("tabs").children) { tabs[b.dataset.s] = b; b.addEventListener("click", () => show(b.dataset.s)); }
function setStep(b, sub, done) {
  b.querySelector(".s").textContent = sub;
  b.classList.toggle("done", done);
  const num = clear(b.querySelector(".num"));
  if (done) num.append(icon("check", 16, {"stroke-width": 3})); else num.textContent = b.dataset.n;
}
function refreshSteps() {
  const d = state.data, det = state.detect;
  tabs.detect.disabled = !d; tabs.explore.disabled = !det; tabs.evaluate.disabled = !det;
  setStep(tabs.load, d ? fmt(d.rows) + " applications" : "Start here", !!d);
  setStep(tabs.detect, det ? det.rings + " rings in " + det.seconds.toFixed(2) + " s" : "Find the rings", !!det);
  setStep(tabs.explore, "Meet the rings", false);
  setStep(tabs.evaluate, state.eval ? state.eval.total.toFixed(1) + " / 100"
    : d && !d.labels ? "Needs an answer key" : "Check the score", !!state.eval);
}
function show(name, keepScroll) {
  for (const [k, b] of Object.entries(tabs)) { b.classList.toggle("on", k === name); b.setAttribute("aria-selected", k === name); }
  for (const s of document.querySelectorAll(".screen")) s.classList.toggle("on", s.id === "s-" + name);
  if (!keepScroll) window.scrollTo({top: 0, behavior: "auto"});
  if (name === "detect" && state.detect) requestAnimationFrame(() => drawWaffle(state.detect.squares, false));
  if (name === "evaluate") runEvaluate();
  hideTip();
}

// ---- 1. Load
function kpi(v, l) { return el("div", {cls: "kpi"}, el("div", {cls: "v", text: v}), el("div", {cls: "l", text: l})); }
function resetDetect() {
  state.detect = null; state.eval = null; WF = null;
  setRings("about:blank"); clear($("detect-msg")); clear($("lookup")); clear($("ring-cards"));
  $("detect-info").hidden = true; $("detect-empty").hidden = false;
  idle($("run-detect"), [icon("play", 18), "Run detector"]);
}
function showData(d, text, keepDetect) {
  state.data = d;
  if (!keepDetect) resetDetect();
  if (text) msg($("load-msg"), "ok", text);
  $("load-info").hidden = false;
  $("d-name").textContent = d.name;
  $("d-sub").textContent = d.first ? day(d.first) + " to " + day(d.last) : "";
  const k = clear($("load-stats"));
  k.append(kpi(fmt(d.rows), "applications"), kpi(fmt(d.phones), "different phones"),
    kpi(fmt(d.accounts), "bank accounts"), kpi(fmt(d.pins), "pin codes"));
  if (d.labels) k.append(kpi(fmt(d.label_rings), "rings in the answer key"));
  const hashy = c => c === "device_id" || c === "sim_hash" || c === "payout_account_hash";
  table($("load-table"), d.columns.map(field), d.sample.map(r => r.map((v, i) => hashy(d.columns[i]) ?
    el("span", {title: v, text: short(v)}) : d.columns[i] === "ts" ? v.replace("T", " ").slice(0, 16) : v)),
    d.columns.map(c => c === "application_id" || hashy(c) ? "mono" : c === "amount" ? "num" : ""));
  $("labels-btn").classList.remove("disabled"); $("labels-btn").removeAttribute("title");
  $("file-labels").disabled = false;
  $("detect-empty-t").textContent = fmt(d.rows) + " application" + (d.rows === 1 ? " is" : "s are") + " waiting.";
  refreshSteps();
}
function toData() { clear($("load-msg")); $("load-info").scrollIntoView({behavior: RM ? "auto" : "smooth", block: "nearest"}); }
$("use-sample").addEventListener("click", async e => {
  const b = e.currentTarget; busy(b, "Loading…");
  try { showData((await api("POST", "/api/load-sample")).data); toData(); }
  catch (err) { msg($("load-msg"), "err", err.message); }
  idle(b);
});
async function uploadFile(f, kind) {
  if (!f) return;
  if (f.size > state.maxBytes) {       // refuse here, before sending: the server would cut the upload off
    msg($("load-msg"), "err", f.name + " is " + (f.size / 1e6).toFixed(1) + " MB; the limit is " +
      Math.round(state.maxBytes / 1048576) + " MB.");
    return;
  }
  msg($("load-msg"), "info", "Reading " + f.name + "…");
  try {
    const j = await api("POST", "/api/upload?kind=" + kind + "&name=" + encodeURIComponent(f.name), f);
    if (kind === "labels") {
      state.eval = null;
      showData(j.data, "Answer key loaded: " + fmt(j.data.labels) + " ring members in " + fmt(j.data.label_rings) +
        " rings.", true);
      if (state.detect) setRings(ringSrc());
    } else { showData(j.data); toData(); }
  } catch (err) { msg($("load-msg"), "err", err.message); }
}
$("file-apps").addEventListener("change", e => { const f = e.target.files[0]; e.target.value = ""; uploadFile(f, "applications"); });
$("file-labels").addEventListener("change", e => { const f = e.target.files[0]; e.target.value = ""; uploadFile(f, "labels"); });
const drop = $("drop");
for (const t of ["dragenter", "dragover"]) drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); });
for (const t of ["dragleave", "drop"]) drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); });
drop.addEventListener("drop", e => uploadFile(e.dataTransfer.files[0], "applications"));
for (const t of ["dragover", "drop"]) window.addEventListener(t, e => e.preventDefault());   // a missed drop must not open the file
$("to-detect").addEventListener("click", () => show("detect"));

// ---- 2. Detect
$("run-detect").addEventListener("click", async () => {
  const b = $("run-detect");
  busy(b, "Scoring " + fmt(state.data.rows) + " applications…"); clear($("detect-msg"));
  try { const d = await api("POST", "/api/detect"); state.eval = null; showDetect(d, true); }
  catch (err) { msg($("detect-msg"), "err", err.message); }
  idle(b, [icon("play", 18), state.detect ? "Run again" : "Run detector"]);
});
function showDetect(d, animate) {
  state.detect = d; refreshSteps();
  $("detect-empty").hidden = true; $("detect-info").hidden = false;
  countUp($("k-rings"), d.rings, v => fmt(Math.round(v)));
  countUp($("k-time"), d.seconds, v => v.toFixed(2) + " s");
  countUp($("k-scored"), d.scored, v => fmt(Math.round(v)));
  countUp($("k-inrings"), d.in_rings, v => fmt(Math.round(v)));
  $("k-inrings-l").textContent = "applications in rings (" + pct(d.in_rings / Math.max(1, d.scored)) + ")";
  $("lg-in").textContent = fmt(d.in_rings); $("lg-out").textContent = fmt(d.scored - d.in_rings);
  const sq = d.squares;
  $("waffle-cap").textContent = sq.unit === 1
    ? "Every square is one application. Red ones are in a ring. Pick any square to see who it is."
    : "Every square is " + sq.unit + " applications. Red means at least one of them is in a ring. Pick a square to " +
      "look up its first one.";
  $("ax-first").textContent = state.data && state.data.first ? day(state.data.first) : "";
  $("ax-last").textContent = state.data && state.data.last ? day(state.data.last) : "";
  const members = [];
  sq.ids.forEach((id, i) => { if (sq.n_ring[i] && sq.unit === 1) members.push(i); });
  $("members-box").hidden = sq.unit !== 1;
  $("members-sum").textContent = "View the " + fmt(members.length) + " ring members as a table";
  table($("members-table"), ["Application", "Ring", "Risk score"], members.map(i => [
    link(sq.ids[i], () => lookupFrom(sq.ids[i])), sq.rings[i], pct(sq.scores[i], 0)]), ["", "mono", "num"]);
  requestAnimationFrame(() => drawWaffle(sq, animate));
  loadRingCards();
  setRings(ringSrc());
}

// the picture of every application: drawn on a canvas, one square each
let WF = null;
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x, y, w, h, r); else ctx.rect(x, y, w, h);
}
function paintCell(i, hl) {
  const {ctx, cols, step, cell, sq} = WF;
  const x = (i % cols) * step + 1, y = Math.floor(i / cols) * step + 1;
  ctx.clearRect(x - 1, y - 1, cell + 2, cell + 2);
  ctx.fillStyle = sq.n_ring[i] ? WF.on : WF.off;
  roundRect(ctx, x, y, cell, cell, 1.6); ctx.fill();
  if (hl) { ctx.strokeStyle = WF.hl; ctx.lineWidth = 1.6; roundRect(ctx, x - .3, y - .3, cell + .6, cell + .6, 2); ctx.stroke(); }
}
function drawWaffle(sq, animate) {
  const cv = $("waffle"), width = cv.parentElement.clientWidth;
  if (!width) return;
  const n = sq.ids.length, cell = 7, step = 9;
  const cols = Math.max(10, Math.floor((width - 2) / step)), rows = Math.ceil(n / cols), H = rows * step + 1;
  const dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(width * dpr); cv.height = Math.round(H * dpr);
  cv.style.width = width + "px"; cv.style.height = H + "px";
  const ctx = cv.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const run = (WF && WF.run || 0) + 1;
  WF = {sq, cols, step, cell, n, ctx, hover: -1, run, on: cssv("--sq-on"), off: cssv("--sq-off"), hl: cssv("--sq-hl")};
  if (!animate || RM) { for (let i = 0; i < n; i++) paintCell(i, false); return; }
  const t0 = performance.now(), dur = 1100;
  let done = 0;
  const frame = t => {
    if (!WF || WF.run !== run) return;
    const p = Math.min(1, (t - t0) / dur), k = p < 1 ? Math.floor(n * (1 - Math.pow(1 - p, 2))) : n;
    for (let i = done; i < k; i++) paintCell(i, false);
    done = k;
    if (p < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
function cellAt(e) {
  if (!WF) return -1;
  const r = $("waffle").getBoundingClientRect();
  const c = Math.floor((e.clientX - r.left) / WF.step), row = Math.floor((e.clientY - r.top) / WF.step);
  const i = row * WF.cols + c;
  return c < 0 || c >= WF.cols || row < 0 || i >= WF.n ? -1 : i;
}
function unhover() { if (WF && WF.hover >= 0) paintCell(WF.hover, false); if (WF) WF.hover = -1; hideTip(); }
$("waffle").addEventListener("mousemove", e => {
  const i = cellAt(e);
  if (i < 0) { unhover(); e.currentTarget.style.cursor = "default"; return; }
  if (i !== WF.hover) { if (WF.hover >= 0) paintCell(WF.hover, false); WF.hover = i; paintCell(i, true); }
  e.currentTarget.style.cursor = "pointer";
  const s = WF.sq;
  showTip(e.clientX, e.clientY, s.unit === 1
    ? [[s.ids[i], s.rings[i] ? "· in ring " + s.rings[i] : "· not in a ring"], [pct(s.scores[i], 0), "risk score"]]
    : [[fmt(s.n_ring[i]) + " of " + s.unit, "applications in a ring"], ["From " + s.ids[i], ""]]);
});
$("waffle").addEventListener("mouseleave", unhover);
$("waffle").addEventListener("click", e => { const i = cellAt(e); if (i >= 0) lookupFrom(WF.sq.ids[i]); });
let resizeT;
window.addEventListener("resize", () => {
  clearTimeout(resizeT);
  resizeT = setTimeout(() => {
    drawBackdrop();
    if (state.detect && $("s-detect").classList.contains("on")) drawWaffle(state.detect.squares, false);
  }, 150);
});

// ring cards
function riskPill(score) { return el("span", {cls: "risk"}, icon("alert", 13), Math.round(100 * score) + "% risk"); }
function ringCard(r) {
  const links = el("div", {cls: "rc-links"});
  for (const [k, n] of Object.entries(r.links)) if (n) links.append(el("span", {cls: "chip"},
    icon(KIND[k].icon, 14, {style: "color:" + KIND[k].col}), n + " shared " + (n === 1 ? KIND[k].one : KIND[k].many)));
  if (r.branch) links.append(el("span", {cls: "chip"}, icon("bank", 14), "same bank branch"));
  if (r.people === 1) links.append(el("span", {cls: "chip"}, icon("user", 14), "one identity, used again"));
  return el("button", {cls: "rc", type: "button", "aria-label": "Open ring " + r.id, on: () => openRing(r.id)},
    el("div", {cls: "rc-top"}, el("span", {cls: "rid", text: "RING " + r.id}), riskPill(r.score)),
    el("div", {cls: "rc-h", text: r.headline}), links,
    el("div", {cls: "rc-foot"}, el("span", {text: rupees(r.amount) + " asked · from " + day(r.first)}),
      el("span", {cls: "rc-go"}, "Open", icon("arrow", 14))));
}
async function loadRingCards() {
  const box = $("ring-cards");
  msg(box, "info", "Getting to know the rings…");
  try {
    const j = await api("GET", "/api/rings?limit=9");
    clear(box);
    $("all-n").textContent = j.total;
    $("see-all").hidden = !j.total;
    for (const r of j.rings) box.append(ringCard(r));
    if (!j.rings.length) msg(box, "info", "No rings in this file. Everyone here looks like themselves.");
  } catch (err) { msg(box, "err", err.message); }
}
$("see-all").addEventListener("click", () => { show("explore"); $("rings").scrollIntoView({behavior: RM ? "auto" : "smooth"}); });

// ---- 3. Explore
function openRing(id) {
  show("explore", true);
  const f = $("rings");
  try { f.contentWindow.location.hash = id; } catch (e) { setRings(ringSrc(id)); }
  f.scrollIntoView({behavior: RM ? "auto" : "smooth"});
}
function lookupFrom(id) { show("explore"); doLookup(id); }
function gauge(score, bad) {
  const p = Math.round(100 * score);
  return el("div", {cls: "gauge", style: "background:conic-gradient(" + (bad ? CRIT : GOOD) + " " + p + "%,var(--gauge-track) 0)"},
    el("b", {text: p + "%"}), el("small", {text: "risk"}));
}
function curve(x1, y1, x2, y2, col) {
  const dx = (x2 - x1) / 2;
  return sv("path", {d: "M" + x1 + " " + y1 + " C" + (x1 + dx) + " " + y1 + " " + (x2 - dx) + " " + y2 + " " + x2 + " " + y2,
    style: "stroke:" + col, "stroke-opacity": .6});
}
function appNode(x, y, w, a, self) {
  const h = 48, bad = !!a.ring;
  const g = sv("g", {class: self ? "self" : "node", transform: "translate(" + x + "," + (y - h / 2) + ")"});
  g.append(sv("rect", {class: "box", width: w, height: h, rx: 12}));
  g.append(sv("circle", {cx: 21, cy: h / 2, r: 6, fill: bad ? CRIT : GOOD}));
  g.append(sv("text", {x: 37, y: 20, "font-size": 13.5, "font-weight": 650, class: "t1"}, trunc(a.name || "(no name)", 26)));
  const sub = sv("text", {x: 37, y: 37, "font-size": 11.5, class: "t2"});
  sub.append(sv("tspan", {class: "mono"}, a.application_id),
    " · " + (a.score == null ? "" : Math.round(100 * a.score) + "% · ") + (bad ? "in ring " + a.ring : "not flagged"));
  g.append(sub);
  if (!self) { g.append(sv("title", {}, "Look up " + a.application_id)); g.addEventListener("click", () => doLookup(a.application_id)); }
  return g;
}
function idNode(x, y, w, gr) {
  const k = KIND[gr.kind], h = 42;
  const g = sv("g", {transform: "translate(" + x + "," + (y - h / 2) + ")"});
  g.append(sv("rect", {width: w, height: h, rx: 21, style: "fill:" + k.col + ";stroke:" + k.col, "fill-opacity": .12,
    "stroke-opacity": .7, "stroke-width": 1.3}));
  g.append(icon(k.icon, 18, {x: 13, y: 12, style: "color:" + k.col}));
  g.append(sv("text", {x: 40, y: 18, "font-size": 12.5, "font-weight": 700, class: "t1"},
    k.one.charAt(0).toUpperCase() + k.one.slice(1) + " · used by " + (gr.apps.size + 1)));
  g.append(sv("text", {x: 40, y: 33, "font-size": 11, class: "t2 mono"}, short(gr.value)));
  return g;
}
function linkGraph(m) {
  const groups = [], gi = new Map(), apps = [], ai = new Map();
  for (const o of m.linked) {
    const key = o.kind + "|" + o.value;
    if (!gi.has(key)) { gi.set(key, groups.length); groups.push({kind: o.kind, value: o.value, apps: new Set()}); }
    groups[gi.get(key)].apps.add(o.application_id);
    if (!ai.has(o.application_id)) { ai.set(o.application_id, apps.length); apps.push(o); }
  }
  const MAXA = 8, shown = apps.slice(0, MAXA), rowH = 62;
  const H = Math.max(groups.length, shown.length, 1) * rowH + 10, WD = 1000, cy = H / 2;
  const xA = 4, wA = 260, xI = 380, wI = 240, xO = 736, wO = 260;
  const yI = i => cy + (i - (groups.length - 1) / 2) * rowH, yO = j => cy + (j - (shown.length - 1) / 2) * rowH;
  const svg = sv("svg", {viewBox: "0 0 " + WD + " " + H, width: WD, height: H, class: "graph", role: "img",
    "aria-label": "This application, the phones, SIMs and bank accounts it shares, and who shares them"});
  const edges = sv("g", {fill: "none", "stroke-width": 2, "stroke-linecap": "round"});
  groups.forEach((gr, i) => {
    edges.append(curve(xA + wA, cy, xI, yI(i), KIND[gr.kind].col));
    for (const id of gr.apps) { const j = ai.get(id); if (j < MAXA) edges.append(curve(xI + wI, yI(i), xO, yO(j), KIND[gr.kind].col)); }
  });
  svg.append(edges);
  svg.append(appNode(xA, cy, wA, {name: m.row.name, application_id: m.row.application_id, score: m.score, ring: m.ring}, true));
  groups.forEach((gr, i) => svg.append(idNode(xI, yI(i), wI, gr)));
  shown.forEach((a, j) => svg.append(appNode(xO, yO(j), wO, a, false)));
  return {svg, more: apps.length - shown.length, total: apps.length};
}
function lookupCard(m) {
  const r = m.row, bad = !!m.ring, scored = m.score != null;
  const card = el("div", {cls: "card lk " + (scored ? bad ? "bad" : "okay" : "")});
  const amount = r.amount && !isNaN(+r.amount) ? rupees(+r.amount) : r.amount;
  const head = el("div", {cls: "lk-head"}, el("div", {cls: "avatar", text: initials(r.name)}),
    el("div", {}, el("div", {cls: "lk-name", text: r.name || "(no name)"}),
      el("div", {cls: "lk-meta"}, el("span", {cls: "pill", text: r.application_id}), el("span", {text: when(r.ts)}),
        el("span", {text: "pin " + r.pin_code}), el("span", {text: amount + " asked"}), el("span", {text: r.channel}))));
  if (scored) head.append(el("div", {cls: "lk-right"}, gauge(m.score, bad), bad
    ? el("div", {cls: "verdict bad"}, icon("alert", 22), el("div", {}, el("b", {text: "Flagged"}),
        el("span", {text: "In ring " + m.ring + " with " + (m.ring_members.length - 1) + " other application" +
          (m.ring_members.length === 2 ? "" : "s")})))
    : el("div", {cls: "verdict ok"}, icon("check", 22), el("div", {}, el("b", {text: "Not flagged"}),
        el("span", {text: "Not part of any ring"})))));
  card.append(head);
  if (m.label !== undefined) card.append(el("div", {cls: "truth"}, icon("key", 14),
    "Answer key: " + (m.label ? "ring " + m.label : "honest")));
  if (bad) card.append(el("div", {cls: "lk-sec"}, el("button", {cls: "btn ghost sm", type: "button",
    on: () => openRing(m.ring)}, "Open ring " + m.ring, icon("arrow", 15))));
  if (m.reasons && m.reasons.length) card.append(el("div", {cls: "lk-sec"},
    el("h4", {text: bad ? "Why it was flagged" : "What we noticed (not enough to flag it)"}),
    el("ul", {cls: "reasons"}, ...m.reasons.map(x => el("li", {}, icon(bad ? "alert" : "dot", 16),
      el("span", {text: x.charAt(0).toUpperCase() + x.slice(1)}))))));
  const sec = el("div", {cls: "lk-sec"});
  if (m.linked.length) {
    const g = linkGraph(m);
    sec.append(el("h4", {text: "Shares a phone, SIM or bank account with " + m.linked_total + " other application" +
      (m.linked_total === 1 ? "" : "s")}), el("div", {cls: "graphbox"}, g.svg));
    if (g.more > 0) sec.append(el("p", {cls: "muted small", text: "and " + g.more + " more in the table below"}));
    const t = el("table");
    table(t, ["Application", "Name", "Applied", "Shares", "Risk", "Ring"], m.linked.map(o => [
      link(o.application_id, () => doLookup(o.application_id)), o.name, when(o.ts), o.shares,
      o.score == null ? "" : pct(o.score, 0), o.ring || "none"]), ["", "", "", "", "num", "mono"]);
    sec.append(el("details", {cls: "lk-sec"}, el("summary", {text: "View as a table"}), el("div", {cls: "tablewrap"}, t)));
  } else sec.append(el("h4", {text: "Connections"}),
    el("p", {cls: "muted", text: "Nobody else here uses this phone, SIM or bank account."}));
  card.append(sec);
  card.append(el("details", {cls: "lk-sec"}, el("summary", {text: "All fields"}), el("div", {cls: "fields"},
    ...Object.entries(r).map(([k, v]) => el("div", {}, el("span", {text: field(k)}), el("b", {text: v || "none"}))))));
  return card;
}
function matchList(j, q) {
  const t = el("table");
  table(t, ["Application", "Name", "Applied", "Risk", "Ring"], j.matches.map(o => [
    link(o.application_id, () => doLookup(o.application_id)), o.name, when(o.ts),
    o.score == null ? "" : pct(o.score, 0), o.ring || "none"]), ["", "", "", "num", "mono"]);
  return el("div", {cls: "card"}, el("div", {cls: "chead"}, el("div", {}, el("h3", {text: fmt(j.total) +
    " application" + (j.total === 1 ? "" : "s") + " match “" + q + "”"}), el("p", {cls: "muted", text:
    j.total > j.matches.length ? "Showing the first " + j.matches.length + ". Click one to look it up." : "Click one to look it up."}))),
    el("div", {cls: "tablewrap"}, t));
}
async function doLookup(q) {
  q = (q || "").trim(); $("q").value = q;
  const box = $("lookup");
  if (!q) { msg(box, "info", "Who are you looking for? Type a name or an application id."); return; }
  try {
    const j = await api("GET", "/api/lookup?q=" + encodeURIComponent(q));
    clear(box);
    if (j.match) box.append(lookupCard(j.match));
    else if (!j.matches.length) msg(box, "info", "Nobody called “" + q + "” in this file. Try another name or an application id.");
    else box.append(matchList(j, q));
    box.scrollIntoView({behavior: RM ? "auto" : "smooth", block: "nearest"});
  } catch (err) { msg(box, "err", err.message); }
}
$("search").addEventListener("submit", e => { e.preventDefault(); doLookup($("q").value); });
document.addEventListener("keydown", e => {
  if (e.key === "/" && $("s-explore").classList.contains("on") && document.activeElement !== $("q")) {
    e.preventDefault(); $("q").focus();
  }
});

// ---- 4. Evaluate
function meterCell(v, what) {
  const fill = el("i");
  requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = (100 * v) + "%"; }));
  return el("div", {}, el("span", {cls: "ml", text: what}), el("div", {cls: "meter", role: "meter", "aria-label": what, "aria-valuenow": Math.round(100 * v),
    "aria-valuemin": 0, "aria-valuemax": 100}, fill), el("span", {cls: "mv", text: pct(v, 0)}));
}
function renderEval(j) {
  $("eval-info").hidden = false;
  $("e-name").textContent = state.data ? state.data.name : "";
  countUp($("e-total"), j.total, v => v.toFixed(1));
  const parts = [   // colours checked with the dataviz palette validator (neighbours in a stack, light surface)
    {name: "Members caught", what: "of ring members caught while flagging only 2% of honest applications",
     w: 50, v: j.parts.recall_at_2pct_fpr, col: "var(--s1)", fg: "var(--s1-ink)"},
    {name: "Ring precision", what: "of the rings we report are real rings", w: 25, v: j.parts.ring_precision,
     col: "var(--s2)", fg: "var(--s2-ink)"},
    {name: "Ring recall", what: "of the real rings we found", w: 25, v: j.parts.ring_recall, col: "var(--s3)", fg: "var(--s3-ink)"},
  ];
  const seg = clear($("seg")), legend = clear($("seg-legend")), tiles = clear($("e-parts"));
  const missed = Math.max(0, 100 - j.total);
  const blocks = parts.map(p => ({label: p.name, pts: p.w * p.v, of: p.w, col: p.col, fg: p.fg}))
    .concat([{label: "Points missed", pts: missed, col: "var(--seg-miss)", fg: "var(--muted)"}]);
  for (const b of blocks) {
    if (b.pts <= 0) continue;               // a part at zero draws nothing
    const desc = b.label + ": " + b.pts.toFixed(1) + (b.of ? " of " + b.of : "") + " points";
    const blk = el("div", {cls: "blk", tabindex: 0, "aria-label": desc,
      style: "flex:" + b.pts + " 1 0;background:" + b.col + ";color:" + b.fg},
      b.pts >= 7 ? el("span", {text: b.pts.toFixed(1)}) : null);
    blk.addEventListener("pointermove", e => showTip(e.clientX, e.clientY, [[b.pts.toFixed(1) + " points", b.label]]));
    blk.addEventListener("pointerleave", hideTip);
    seg.append(blk);
    legend.append(el("span", {}, el("i", {cls: "sw", style: "background:" + b.col}), b.label +
      (b.of ? " (out of " + b.of + ")" : "")));
  }
  for (const p of parts) tiles.append(el("div", {cls: "kpi part"},
    el("div", {cls: "top2"}, el("i", {cls: "sw", style: "background:" + p.col}), p.name),
    el("div", {cls: "v", text: pct(p.v)}), el("div", {cls: "l", text: p.what}),
    el("div", {cls: "pts"}, "× " + p.w + " = ", el("b", {text: (p.w * p.v).toFixed(1)}), " points")));
  const fam = clear($("fam"));
  $("fam-card").hidden = !j.families.length;
  for (const h of ["Attack family", "Size", "Members caught", "Rings recovered"]) fam.append(el("div", {cls: "mh", text: h}));
  for (const f of j.families) {
    fam.append(el("div", {cls: "fname"}, el("b", {text: human(f.family)})));
    fam.append(el("div", {cls: "small muted", text: f.rings + " rings · " + f.members + " applications"}));
    fam.append(meterCell(f.recall, "Members caught"), meterCell(f.ring_recall, "Rings recovered"));
  }
}
async function runEvaluate() {
  if (!state.detect) return;
  try {
    const j = await api("GET", "/api/evaluate");
    clear($("eval-msg")); state.eval = j; refreshSteps(); renderEval(j);
  } catch (err) { $("eval-info").hidden = true; msg($("eval-msg"), "info", err.message); }
}

// ---- theme and background
// replace(), not .src: setting .src adds a browser history step, so pressing Back would blank the ring view
function setRings(url) { $("rings").contentWindow.location.replace(url); }
function ringSrc(hash) {
  return "/ringview?theme=" + theme() + "&t=" + Date.now() + (hash ? "#" + encodeURIComponent(hash) : "");
}
function theme() { return document.documentElement.dataset.theme === "paper" ? "paper" : "night"; }
function setTheme(t, save) {
  document.documentElement.dataset.theme = t;
  if (save) { try { localStorage.setItem("ps02-theme", t); } catch (e) { /* private window: not remembered */ } }
  const b = clear($("theme-btn")), other = t === "night" ? "paper" : "night";
  b.append(icon(other === "paper" ? "sun" : "moon", 14), other === "paper" ? "Light" : "Night");
  b.setAttribute("aria-label", "Switch to the " + (other === "paper" ? "light" : "night") + " look");
  $("rv-full").href = "/ringview?theme=" + t;
  if (state.detect) {
    let hash = "";
    try { hash = $("rings").contentWindow.location.hash.slice(1); } catch (e) { /* not loaded yet */ }
    setRings(ringSrc(decodeURIComponent(hash)));
    if ($("s-detect").classList.contains("on")) drawWaffle(state.detect.squares, false);
  }
}
$("theme-btn").addEventListener("click", () => setTheme(theme() === "night" ? "paper" : "night", true));

// guilloché: braids of wavy circles and waves, as printed on banknotes and cheques to make forgery hard
function wavyRing(cx, cy, R0, A, n, phase) {
  let d = "";
  for (let i = 0, pts = 4 * n + 120; i <= pts; i++) {
    const t = i / pts * 2 * Math.PI, r = R0 + A * Math.sin(n * t + phase);
    d += (i ? "L" : "M") + (cx + r * Math.cos(t)).toFixed(1) + " " + (cy + r * Math.sin(t)).toFixed(1);
  }
  return d + "Z";
}
function rosette(g, cx, cy, s, mark) {
  const bands = [[300, 24, 40, 9, "g1"], [236, 18, 30, 8, "g2"], [172, 26, 20, 8, "g3"], [104, 20, 12, 7, "g2"]];
  for (const [R0, A, n, K, cls] of bands) {
    for (let k = 0; k < K; k++) g.append(sv("path", {d: wavyRing(cx, cy, R0 * s, A * s, n, k * 2 * Math.PI / K), class: "gl " + cls}));
  }
  if (mark) g.append(sv("text", {x: cx, y: cy, class: "gmark", "font-size": Math.round(110 * s), "text-anchor": "middle",
    "dominant-baseline": "central"}, "₹"));
}
function waves(g, x0, x1, y0, A, lambda, K, cls) {
  for (let k = 0; k < K; k++) {
    let d = "";
    for (let x = x0, i = 0; x <= x1; x += 5, i++) {
      const env = .55 + .45 * Math.sin((x - x0) / (lambda * 7) * 2 * Math.PI);
      d += (i ? "L" : "M") + x.toFixed(1) + " " + (y0 + A * env * Math.sin(x / lambda * 2 * Math.PI + k * 2 * Math.PI / K)).toFixed(1);
    }
    g.append(sv("path", {d, class: "gl " + cls}));
  }
}
function drawBackdrop() {
  const W = innerWidth, H = innerHeight, s = Math.max(.75, Math.min(1.25, W / 1500));
  const svg = sv("svg", {width: W, height: H, viewBox: "0 0 " + W + " " + H}), g = sv("g");
  rosette(g, W * .93, H * .52, s, true);
  rosette(g, W * .02, H * .98, s * .8, false);
  waves(g, -20, W + 20, H * .86, 22, 70, 8, "g2");
  waves(g, -20, W + 20, H * .86, 34, 140, 6, "g1");
  svg.append(g);
  clear($("bgfx")).append(svg);
  const hs = sv("svg", {width: 780, height: 780, viewBox: "0 0 780 780"}), hg = sv("g");
  rosette(hg, 390, 390, 1.15, false);
  hs.append(hg);
  clear($("hfx")).append(hs);
}

// the picture on the Load screen: ring G00483 of our test set, one person who applied from six phones
const ART = ["Jyothi Behera", "Joti Behera", "JYOTI BEHERA", "Jyothi Behera", "JOTI BEHERA", "Jyothi Behera"];
function drawArt() {
  const W = 340, H = 286, cx = 170, cy = 142;
  const spot = [[170, 44], [284, 86], [284, 192], [170, 240], [56, 192], [56, 86]];
  const svg = sv("svg", {viewBox: "0 0 " + W + " " + H, role: "img",
    "aria-label": "Six phones, each with a differently written name, all linked to one person"});
  spot.forEach(([x, y], i) => svg.append(sv("path", {d: "M" + x + " " + y + "L" + cx + " " + cy, class: "aline", pathLength: 1,
    style: "animation-delay:" + (.5 + i * .16) + "s"})));
  spot.forEach(([x, y], i) => {
    const g = sv("g", {class: "aphone", style: "animation-delay:" + i * .1 + "s"});
    g.append(sv("circle", {cx: x, cy: y, r: 21, class: "adisc"}), icon("phone", 21, {x: x - 10.5, y: y - 10.5}),
      sv("text", {x, y: i ? y + 37 : y - 29, "text-anchor": "middle", "font-size": 12, "font-weight": 600}, ART[i]));
    svg.append(g);
  });
  const c = sv("g", {class: "acore"});
  c.append(sv("circle", {cx, cy, r: 41, class: "ahalo"}), sv("circle", {cx, cy, r: 30, class: "aman"}),
    icon("user", 30, {x: cx - 15, y: cy - 16}));
  svg.append(c);
  clear($("art")).append(svg);
}

// ---- start: theme, background and icons, then pick up where the server is (the page may have been reloaded)
setTheme(theme(), false);
drawBackdrop();
drawArt();
for (const [c, [, what]] of Object.entries(FIELDS)) $("file-cols").append(el("dt", {text: c}), el("dd", {text: what}));
for (const e of document.querySelectorAll("[data-icon]")) e.prepend(icon(e.dataset.icon, +e.dataset.size || 16));
api("GET", "/api/state").then(j => {
  state.maxBytes = j.max_bytes || state.maxBytes;
  if (j.hosted) $("keep-note").textContent = "Your file is held in memory for your visit only, and dropped " +
    j.keep_minutes + " minutes after you stop using the page.";
  else {
    $("mode-text").textContent = "Runs on this computer";
    $("privacy").textContent = "Your file never leaves this computer.";
  }
  $("max-mb").textContent = Math.round(state.maxBytes / 1048576);
  const s = j.sample || {};
  if (s.rows) { $("n-apps").textContent = fmt(s.rows); $("n-rings").textContent = fmt(s.rings); }
  if (j.data) showData(j.data);
  if (j.detect) showDetect(j.detect, false);
  refreshSteps();
}).catch(err => msg($("load-msg"), "err", err.message));
</script>
</body></html>
"""

if __name__ == '__main__':
    main()
