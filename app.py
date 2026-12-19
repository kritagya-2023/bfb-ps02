#!/usr/bin/env python3
"""PS-02 analyst app: a small web page, served on this computer only, over the same detector that run.py uses.

    python app.py                 # opens http://127.0.0.1:8000 in your browser
    python app.py --port 8080 --no-browser

Four screens: Load (a CSV of applications, or our test data), Detect (score every application), Explore (the ring
view plus a search box for one application) and Evaluate (the official metric, only when an answer key is loaded).

This file has no fraud logic of its own. Scores, ring ids and reasons come from detector.core.detect, the ring view
from tools/ring_view.py and the metric from tools/bfb_checker.py and eval/evaluate.py. Standard library only. The
server listens on 127.0.0.1, so nothing is reachable from other computers and no data leaves this one. run.py is
unchanged and is still what the organisers score.
"""
import argparse
import csv
import io
import json
import math
import os
import sys
import threading
import time
import webbrowser
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'eval')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from detector.core import detect  # noqa: E402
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


# ---------------------------------------------------------------------------------------------------- the session

class Session:
    """What the user has loaded and detected. One per server: the app is for one analyst on one laptop."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clear()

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

    def load_sample(self):
        with open(SAMPLE['applications'], 'rb') as f:
            rows = parse_applications(f.read())
        with open(SAMPLE['labels'], 'rb') as f:
            labels = parse_labels(f.read(), {r['application_id'] for r in rows})
        with open(SAMPLE['families'], 'rb') as f:
            fams = parse_families(f.read())
        self.load('testcases/applications.csv (our test set)', rows, labels, fams)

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
        }

    # -- detect
    def run_detect(self):
        if not self.rows:
            raise DataError('Load some applications first.')
        t0 = time.perf_counter()
        res = detect([dict(r) for r in self.rows])            # copies: detect adds working columns to its rows
        self.seconds = time.perf_counter() - t0
        # round the score exactly as run.py writes it, so every number here matches scores.csv
        self.res = [(float('%.6f' % s), ring, why) for s, ring, why in res]
        self.ring_html = None
        return self.detect_summary()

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
        }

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
                                   'shares': what,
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
            raise DataError('Evaluation needs an answer key (labels.csv). Load one on the Load screen, or use our '
                            'test data.')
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


# ---------------------------------------------------------------------------------------------------- the server

class Handler(BaseHTTPRequestHandler):
    session = None          # set by make_server
    quiet = True
    server_version = 'PS02App/1.0'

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
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), 'application/json; charset=utf-8')

    def _local_host(self):
        # refuse requests addressed to another host name (DNS rebinding): only this computer's own names
        host = (self.headers.get('Host') or '').rsplit(':', 1)[0].strip('[]').lower()
        return host in ('127.0.0.1', 'localhost', '::1')

    def _route(self, method):
        if not self._local_host():
            return self._json(403, {'error': 'This app only answers on localhost.'})
        url = urlparse(self.path)
        q = parse_qs(url.query)
        s = self.session
        try:
            if method == 'GET' and url.path == '/':
                return self._send(200, PAGE, 'text/html; charset=utf-8')
            if method == 'GET' and url.path == '/ringview':
                with s.lock:
                    page = s.ring_view()
                return self._send(200, page or EMPTY_RING_VIEW, 'text/html; charset=utf-8')
            if method == 'GET' and url.path == '/api/state':
                with s.lock:
                    return self._json(200, {'data': s.info() if s.rows else None, 'detect': s.detect_summary(),
                                            'max_bytes': MAX_BYTES, 'max_rows': MAX_ROWS})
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
            return self._json(404, {'error': 'Not found.'})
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


def make_server(host='127.0.0.1', port=8000, session=None, quiet=True):
    """A server bound to host:port (port 0 picks a free one). Call serve_forever() on it."""
    handler = type('BoundHandler', (Handler,), {'session': session or Session(), 'quiet': quiet})
    return ThreadingHTTPServer((host, port), handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description='PS-02 analyst app on http://127.0.0.1')
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--no-browser', action='store_true', help='do not open the browser')
    ap.add_argument('--verbose', action='store_true', help='log every request')
    a = ap.parse_args(argv)
    srv = None
    for port in range(a.port, a.port + 20):          # step past a port that is already in use
        try:
            srv = make_server(port=port, quiet=not a.verbose)
            break
        except OSError:
            continue
    if srv is None:
        sys.exit('No free port between %d and %d. Try --port with another number.' % (a.port, a.port + 19))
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
color:#5b6575;margin:40px}</style></head><body>Run the detector to see the rings here.</body></html>"""

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>One Person, Many Phones · PS-02</title>
<style>
*{box-sizing:border-box}
body{margin:0;font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;color:#1d2430;
background:#f4f5f7}
header{background:#fff;border-bottom:1px solid #dde1e7;padding:14px 28px;display:flex;align-items:center;gap:28px;
flex-wrap:wrap}
header h1{font-size:18px;margin:0}header h1 span{color:#5b6575;font-weight:500}
nav{display:flex;gap:6px}
nav button{border:1px solid #dde1e7;background:#fff;border-radius:999px;padding:7px 16px;font:inherit;cursor:pointer;
color:#1d2430}
nav button b{display:inline-grid;place-content:center;width:20px;height:20px;border-radius:50%;background:#eef0f3;
font-size:12px;margin-right:6px}
nav button.on{background:#1f5fbf;border-color:#1f5fbf;color:#fff}nav button.on b{background:#fff;color:#1f5fbf}
nav button:disabled{opacity:.45;cursor:default}
#status{margin-left:auto;color:#5b6575;font-size:13px}
main{padding:24px 28px;max-width:1240px}
.screen{display:none}.screen.on{display:block}
.card{background:#fff;border:1px solid #dde1e7;border-radius:14px;padding:20px 24px;margin-bottom:18px}
h2{font-size:20px;margin:0 0 6px}h3{font-size:14px;margin:14px 0 6px;color:#5b6575;text-transform:uppercase;
letter-spacing:.04em}
p.lead{margin:0 0 14px;color:#5b6575}
.btn{border:none;background:#1f5fbf;color:#fff;border-radius:10px;padding:10px 18px;font:inherit;font-weight:600;
cursor:pointer}
.btn.big{font-size:17px;padding:14px 28px}.btn.ghost{background:#eef3fb;color:#1f5fbf}
.btn:disabled{opacity:.5;cursor:default}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:center}
label.file{display:inline-flex;align-items:center;gap:8px;border:1px dashed #9aa6b8;border-radius:10px;padding:9px 14px;
cursor:pointer;background:#fafbfc}
label.file input{display:none}
.stats{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
.stat{background:#f4f6f9;border-radius:12px;padding:12px 18px;min-width:130px}
.stat b{display:block;font-size:26px;font-variant-numeric:tabular-nums}.stat span{font-size:13px;color:#5b6575}
.stat.hero{background:#e9f1fd}.stat.hero b{font-size:40px;color:#1f5fbf}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #eef0f3;white-space:nowrap}
th{color:#5b6575;font-weight:600;background:#fafbfc}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
.err{background:#fdecea;border:1px solid #f3b8b2;color:#8a1c14;border-radius:10px;padding:10px 14px;margin-top:12px}
.ok{color:#0f7a5a;font-weight:600}
.risk-hi{color:#b3261e;font-weight:700}.risk-lo{color:#0f7a5a;font-weight:700}
a.link{color:#1f5fbf;cursor:pointer;text-decoration:underline}
.search{display:flex;gap:10px}.search input{flex:1;max-width:420px;font:inherit;padding:10px 14px;border:1px solid #c5ccd6;
border-radius:10px}
iframe{width:100%;height:78vh;border:1px solid #dde1e7;border-radius:14px;background:#fff}
ul.reasons{margin:4px 0;padding-left:20px}
.muted{color:#5b6575;font-size:13px}
.spinner{display:inline-block;width:16px;height:16px;border:3px solid #c5d6f2;border-top-color:#1f5fbf;
border-radius:50%;animation:spin .8s linear infinite;vertical-align:-3px;margin-right:8px}
@keyframes spin{to{transform:rotate(360deg)}}
</style></head>
<body>
<header><h1>One Person, Many Phones <span>· PS-02 analyst app</span></h1>
<nav id="tabs">
<button data-s="load" class="on"><b>1</b>Load</button>
<button data-s="detect" disabled><b>2</b>Detect</button>
<button data-s="explore" disabled><b>3</b>Explore</button>
<button data-s="evaluate" disabled><b>4</b>Evaluate</button>
</nav><div id="status">Runs on this computer only</div></header>
<main>

<section class="screen on" id="s-load"><div class="card">
<h2>Load applications</h2>
<p class="lead">A CSV of loan applications with the PS-02 columns. Nothing leaves this computer.</p>
<div class="row">
<button class="btn" id="use-sample">Use our test data</button>
<span class="muted">or</span>
<label class="file"><input type="file" id="file-apps" accept=".csv,text/csv">Choose applications.csv…</label>
<label class="file"><input type="file" id="file-labels" accept=".csv,text/csv">Answer key (optional)…</label>
</div>
<div id="load-msg"></div>
</div>
<div class="card" id="load-info" hidden>
<div class="stats" id="load-stats"></div>
<h3>First rows</h3><div class="scroll"><table id="load-table"></table></div>
<p><button class="btn" id="to-detect">Next: detect →</button></p>
</div></section>

<section class="screen" id="s-detect"><div class="card">
<h2>Detect rings</h2>
<p class="lead">Scores every application with the detector that <code>run.py</code> uses, and groups the applications
that belong to one ring.</p>
<button class="btn big" id="run-detect">Run detector</button>
<div id="detect-msg"></div>
</div>
<div class="card" id="detect-info" hidden>
<div class="stats" id="detect-stats"></div>
<h3>Highest-risk rings</h3><table id="detect-table"></table>
<p><button class="btn" id="to-explore">Next: explore →</button></p>
</div></section>

<section class="screen" id="s-explore">
<div class="card"><h2>Look up an application</h2>
<p class="lead">Type an application id, such as A00024, or part of a name.</p>
<form class="search" id="search"><input id="q" placeholder="A00024 or Nayak" autocomplete="off">
<button class="btn">Look up</button></form>
<div id="lookup"></div></div>
<iframe id="rings" title="Ring view" src="about:blank"></iframe>
</section>

<section class="screen" id="s-evaluate"><div class="card">
<h2>Evaluate</h2>
<p class="lead">The official PS-02 metric against the answer key, calculated now from this run:
50 × recall at 2% false positives + 25 × ring precision + 25 × ring recall.</p>
<div id="eval-msg"></div>
<div id="eval-info" hidden>
<div class="stats" id="eval-stats"></div>
<div id="eval-fam-wrap"><h3>Per attack family</h3><table id="eval-table"></table></div>
</div></div></section>

</main>
<script>
"use strict";
const $ = id => document.getElementById(id);
function el(tag, props, ...kids) {             // build DOM nodes; text always goes in as text, never as HTML
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "text") e.textContent = v; else if (k === "on") e.addEventListener("click", v);
    else if (k === "cls") e.className = v; else e.setAttribute(k, v);
  }
  for (const k of kids) if (k != null) e.append(k);
  return e;
}
function clear(e) { while (e.firstChild) e.firstChild.remove(); return e; }
function pct(x) { return (100 * x).toFixed(1) + "%"; }
function risk(s) { return el("span", {cls: s >= 0.5 ? "risk-hi" : "risk-lo", text: Math.round(100 * s) + "%"}); }
function stat(v, label, hero) { return el("div", {cls: "stat" + (hero ? " hero" : "")}, el("b", {text: v}),
  el("span", {text: label})); }
function table(t, head, rows, numeric) {
  clear(t).append(el("tr", {}, ...head.map((h, i) => el("th", {cls: numeric && numeric[i] ? "num" : "", text: h}))));
  for (const r of rows) t.append(el("tr", {}, ...r.map((c, i) => {
    const td = el("td", {cls: numeric && numeric[i] ? "num" : ""}); td.append(c == null ? "" : c); return td; })));
}
function showError(box, msg) { clear(box).append(el("div", {cls: "err", text: msg})); }
function busy(box, msg) { clear(box).append(el("p", {}, el("span", {cls: "spinner"}), msg)); }

async function api(method, path, body) {
  let r;
  try { r = await fetch(path, {method, body}); }
  catch (e) { throw new Error("The app stopped answering. Is app.py still running?"); }
  let j; try { j = await r.json(); } catch (e) { throw new Error("The app stopped answering. Is app.py still running?"); }
  if (!r.ok) throw new Error(j.error || ("Error " + r.status));
  return j;
}

let state = {data: null, detect: null, maxBytes: 30 * 1024 * 1024};
function show(name) {
  for (const b of $("tabs").children) b.classList.toggle("on", b.dataset.s === name);
  for (const s of document.querySelectorAll(".screen")) s.classList.toggle("on", s.id === "s-" + name);
  if (name === "evaluate") runEvaluate();
}
function refreshTabs() {
  const t = $("tabs").children;
  t[1].disabled = !state.data; t[2].disabled = !state.detect; t[3].disabled = !state.detect;
  $("status").textContent = state.data ? state.data.name + " · " + state.data.rows.toLocaleString() + " applications"
    : "Runs on this computer only";
}
for (const b of $("tabs").children) b.addEventListener("click", () => show(b.dataset.s));

// ---- Load
function showData(d, msg, keepDetect) {
  state.data = d;
  if (!keepDetect) { state.detect = null; $("rings").src = "about:blank"; clear($("detect-msg"));
    $("detect-info").hidden = true; }
  clear($("load-msg")); if (msg) $("load-msg").append(el("p", {cls: "ok", text: msg}));
  $("load-info").hidden = false;
  const s = clear($("load-stats"));
  s.append(stat(d.rows.toLocaleString(), "applications"), stat(d.columns.length, "columns"));
  if (d.labels) s.append(stat(d.label_rings, "labelled rings in the answer key"));
  table($("load-table"), d.columns, d.sample);
  refreshTabs();
}
$("use-sample").addEventListener("click", async () => {
  busy($("load-msg"), "Loading our test data…");
  try { showData((await api("POST", "/api/load-sample")).data, "Loaded our test set, with its answer key."); }
  catch (e) { showError($("load-msg"), e.message); }
});
async function upload(input, kind) {
  const f = input.files[0]; input.value = "";
  if (!f) return;
  if (f.size > state.maxBytes) {          // refuse here, before sending: the server would cut the upload off
    showError($("load-msg"), f.name + " is " + (f.size / 1e6).toFixed(1) + " MB; the limit is " +
      Math.round(state.maxBytes / 1048576) + " MB.");
    return;
  }
  busy($("load-msg"), "Reading " + f.name + "…");
  try {
    const j = await api("POST", "/api/upload?kind=" + kind + "&name=" + encodeURIComponent(f.name), f);
    if (kind === "labels") {
      showData(j.data, "Answer key loaded: " + j.data.labels + " ring members in " + j.data.label_rings +
        " rings.", true);
      if (state.detect) $("rings").src = "/ringview?t=" + Date.now();
    }
    else showData(j.data, "Loaded " + f.name + ".");
  } catch (e) { showError($("load-msg"), e.message); }
}
$("file-apps").addEventListener("change", e => upload(e.target, "applications"));
$("file-labels").addEventListener("change", e => upload(e.target, "labels"));
$("to-detect").addEventListener("click", () => show("detect"));

// ---- Detect
function showDetect(d) {
  state.detect = d; refreshTabs();
  $("detect-info").hidden = false;
  clear($("detect-stats")).append(stat(d.seconds.toFixed(2) + " s", "time taken", true),
    stat(d.scored.toLocaleString(), "applications scored"), stat(d.rings, "rings found"),
    stat(d.in_rings, "applications in rings"));
  table($("detect-table"), ["Ring", "Applications", "Risk"], d.top.map(r =>
    [el("a", {cls: "link", text: r.ring, on: () => openRing(r.ring)}), r.size, risk(r.score)]), [0, 1, 1]);
  $("rings").src = "/ringview?t=" + Date.now();
}
$("run-detect").addEventListener("click", async () => {
  const b = $("run-detect"); b.disabled = true; busy($("detect-msg"), "Scoring every application…");
  try { showDetect(await api("POST", "/api/detect")); clear($("detect-msg")); }
  catch (e) { showError($("detect-msg"), e.message); }
  b.disabled = false;
});
$("to-explore").addEventListener("click", () => show("explore"));

// ---- Explore
function openRing(id) {
  show("explore");
  const f = $("rings");
  try { f.contentWindow.location.hash = id; } catch (e) { f.src = "/ringview#" + encodeURIComponent(id); }
  f.scrollIntoView({behavior: "smooth"});
}
function lookupCard(m) {
  const r = m.row, box = el("div");
  box.append(el("h3", {text: r.application_id + " · " + r.name}));
  const s = el("div", {cls: "stats"});
  s.append(stat(Math.round(100 * m.score) + "%", "risk score"), stat(m.ring || "none", "ring"),
    stat(isNaN(+r.amount) || r.amount === "" ? r.amount : "₹" + (+r.amount).toLocaleString("en-IN"),
      "amount asked"), stat(r.ts.replace("T", " "), "applied"));
  if (m.label !== undefined) s.append(stat(m.label || "honest", "answer key"));
  box.append(s);
  if (m.ring) box.append(el("p", {}, "Member of ring ", el("a", {cls: "link", text: m.ring,
    on: () => openRing(m.ring)}), " with " + (m.ring_members.length - 1) + " other application(s)."));
  else box.append(el("p", {text: "Not part of any ring."}));
  if (m.reasons.length) box.append(el("h3", {text: "What the detector noticed"}),
    el("ul", {cls: "reasons"}, ...m.reasons.map(x => el("li", {text: x[0].toUpperCase() + x.slice(1)}))));
  if (m.linked.length) {
    box.append(el("h3", {text: "Applications sharing a phone, SIM or bank account (" + m.linked_total + ")"}));
    const t = el("table");
    table(t, ["Application", "Name", "Applied", "Shares", "Risk", "Ring"], m.linked.map(o => [
      el("a", {cls: "link", text: o.application_id, on: () => doLookup(o.application_id)}), o.name,
      o.ts.replace("T", " "), o.shares, risk(o.score), o.ring || "none"]));
    box.append(el("div", {cls: "scroll"}, t));
  } else box.append(el("p", {cls: "muted", text: "No other application shares its phone, SIM or bank account."}));
  box.append(el("details", {}, el("summary", {text: "All fields"}),
    el("pre", {text: JSON.stringify(r, null, 2)})));
  return box;
}
async function doLookup(q) {
  $("q").value = q;
  const box = $("lookup"); busy(box, "Looking up…");
  try {
    const j = await api("GET", "/api/lookup?q=" + encodeURIComponent(q));
    clear(box);
    if (j.match) box.append(lookupCard(j.match));
    else if (!j.matches.length) box.append(el("p", {text: "No application matches “" + q + "”."}));
    else {
      box.append(el("p", {text: j.total + " application(s) match" + (j.total > j.matches.length ?
        ", showing the first " + j.matches.length : "") + ":"}));
      const t = el("table");
      table(t, ["Application", "Name", "Applied", "Risk", "Ring"], j.matches.map(o => [
        el("a", {cls: "link", text: o.application_id, on: () => doLookup(o.application_id)}), o.name,
        o.ts.replace("T", " "), risk(o.score), o.ring || "none"]));
      box.append(el("div", {cls: "scroll"}, t));
    }
  } catch (e) { showError(box, e.message); }
}
$("search").addEventListener("submit", e => { e.preventDefault(); doLookup($("q").value); });

// ---- Evaluate
async function runEvaluate() {
  $("eval-info").hidden = true; busy($("eval-msg"), "Scoring against the answer key…");
  try {
    const j = await api("GET", "/api/evaluate");
    clear($("eval-msg")); $("eval-info").hidden = false;
    clear($("eval-stats")).append(stat(j.total.toFixed(1) + " / 100", "official score", true),
      stat(pct(j.parts.recall_at_2pct_fpr), "recall at 2% false positives (× 50)"),
      stat(pct(j.parts.ring_precision), "ring precision (× 25)"), stat(pct(j.parts.ring_recall), "ring recall (× 25)"));
    $("eval-fam-wrap").hidden = !j.families.length;
    table($("eval-table"), ["Attack family", "Rings", "Members", "Recall at 2% FP", "Ring recall"],
      j.families.map(f => [f.family, f.rings, f.members, pct(f.recall), pct(f.ring_recall)]), [0, 1, 1, 1, 1]);
  } catch (e) { showError($("eval-msg"), e.message); }
}

// pick up where the server is, if the page is reloaded
api("GET", "/api/state").then(j => {
  state.maxBytes = j.max_bytes;
  if (j.data) showData(j.data);
  if (j.detect) showDetect(j.detect);
}).catch(() => {});
</script>
</body></html>
"""

if __name__ == '__main__':
    main()
