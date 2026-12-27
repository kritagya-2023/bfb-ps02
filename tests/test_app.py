"""Tests of app.py, the local analyst web app.

The app must add no fraud logic: its scores, ring ids and reasons must be exactly run.py's, and its metric exactly the
official checker's. It must refuse bad files with a message a person can act on, and answer only on localhost.
"""
import csv
import html
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app  # noqa: E402

FIX = os.path.join(ROOT, 'tests', 'fixtures')
TINY = os.path.join(FIX, 'tiny_applications.csv')
TINY_LABELS = os.path.join(FIX, 'tiny_labels.csv')
HEADER = ','.join(app.COLUMNS)
GOOD = 'A1,2026-09-01T10:00:00,Asha Rao,1990-01-01,560001,d1,s1,p1,SBIN0001234,5000,android'


def raw(path):
    with open(path, 'rb') as f:
        return f.read()


def csv_bytes(*lines):
    return ('\n'.join(lines) + '\n').encode('utf-8')


def run_py(inp):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'scores.csv')
        exp = os.path.join(d, 'explain.csv')
        subprocess.run([sys.executable, os.path.join(ROOT, 'run.py'), '--input', inp, '--output', out,
                        '--explain', exp], check=True, timeout=120)
        with open(exp, encoding='utf-8', newline='') as f:
            return list(csv.DictReader(f))


class ParseApplications(unittest.TestCase):
    def test_fixture_loads(self):
        rows = app.parse_applications(raw(TINY))
        self.assertEqual(len(rows), 20)
        self.assertEqual(list(rows[0]), app.COLUMNS)

    def test_bom_and_extra_columns(self):
        rows = app.parse_applications(b'\xef\xbb\xbf' + csv_bytes(HEADER + ',note', GOOD + ',hello'))
        self.assertEqual(rows[0]['application_id'], 'A1')
        self.assertNotIn('note', rows[0])

    def test_values_are_not_changed(self):          # the detector must see what run.py would see
        rows = app.parse_applications(csv_bytes(HEADER, GOOD.replace('Asha Rao', ' Asha  Rao ')))
        self.assertEqual(rows[0]['name'], ' Asha  Rao ')

    def assertRefused(self, data, *words):
        with self.assertRaises(app.DataError) as cm:
            app.parse_applications(data)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_empty(self):
        self.assertRefused(b'', 'empty')
        self.assertRefused(b'  \n\n', 'empty')

    def test_header_only(self):
        self.assertRefused(csv_bytes(HEADER), 'no rows')

    def test_missing_columns(self):
        self.assertRefused(csv_bytes('application_id,name', 'A1,Asha'), 'missing', 'sim_hash', 'payout_account_hash')

    def test_not_utf8(self):
        self.assertRefused(csv_bytes(HEADER, GOOD).replace(b'Asha', b'\xff\xfe\xfa'), 'UTF-8')

    def test_binary_file(self):
        self.assertRefused(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR', 'UTF-8')

    def test_duplicate_and_blank_ids(self):
        self.assertRefused(csv_bytes(HEADER, GOOD, GOOD), 'A1', 'more than once', 'line 3')
        self.assertRefused(csv_bytes(HEADER, GOOD, ',' + GOOD.split(',', 1)[1]), 'Line 3', 'no application_id')

    def test_bad_amount(self):
        for amt in ('five', 'nan', 'inf', '  '):
            self.assertRefused(csv_bytes(HEADER, GOOD.replace(',5000,', ',%s,' % amt)), 'amount', 'not a number')

    def test_blank_amount_is_allowed(self):          # run.py treats a blank amount as 0
        self.assertEqual(len(app.parse_applications(csv_bytes(HEADER, GOOD.replace(',5000,', ',,')))), 1)

    def test_short_row_becomes_blanks(self):
        rows = app.parse_applications(csv_bytes(HEADER, 'A1,2026-09-01T10:00:00,Asha Rao'))
        self.assertEqual(rows[0]['device_id'], '')
        self.assertEqual(rows[0]['channel'], '')

    def test_broken_csv(self):
        # a quote that is never closed swallows the rest of the file into one huge field
        self.assertRefused(csv_bytes(HEADER, GOOD, 'A2,"' + 'x' * 200000), 'not a valid CSV')

    def test_too_many_rows(self):
        with mock.patch.object(app, 'MAX_ROWS', 3):
            self.assertRefused(csv_bytes(HEADER, *[GOOD.replace('A1', 'A%d' % i) for i in range(4)]),
                               'more than 3 rows')
            self.assertEqual(len(app.parse_applications(csv_bytes(HEADER, *[GOOD.replace('A1', 'A%d' % i)
                                                                            for i in range(3)]))), 3)

    def test_too_many_bytes(self):
        with mock.patch.object(app, 'MAX_BYTES', 100):
            self.assertRefused(csv_bytes(HEADER, GOOD), 'limit')


class ParseLabels(unittest.TestCase):
    ids = {'A1', 'A2'}

    def test_good(self):
        self.assertEqual(app.parse_labels(csv_bytes('application_id,ring_id', 'A1,R1', 'A2,R1'), self.ids),
                         {'A1': 'R1', 'A2': 'R1'})

    def test_refused(self):
        cases = [
            (csv_bytes('id,ring', 'A1,R1'), 'columns'),
            (csv_bytes('application_id,ring_id', 'A9,R1'), 'A9'),
            (csv_bytes('application_id,ring_id', 'A1,R1', 'A1,R2'), 'twice'),
            (csv_bytes('application_id,ring_id', 'A1,'), 'empty'),
            (csv_bytes('application_id,ring_id'), 'no rows'),
        ]
        for data, word in cases:
            with self.subTest(word=word), self.assertRaises(app.DataError) as cm:
                app.parse_labels(data, self.ids)
            self.assertIn(word, str(cm.exception))


class SameAsRunPy(unittest.TestCase):
    """The app is a window on the detector: every score, ring id and reason must be run.py's."""

    def check(self, path):
        s = app.Session()
        s.load('x', app.parse_applications(raw(path)))
        s.run_detect()
        want = run_py(path)
        self.assertEqual(len(want), len(s.res))
        for r, w, (score, ring, why) in zip(s.rows, want, s.res):
            self.assertEqual(r['application_id'], w['application_id'])
            self.assertEqual('%.6f' % score, w['fraud_score'])
            self.assertEqual(ring, w['ring_id'])
            self.assertEqual(why, w['reasons'])

    def test_fixture(self):
        self.check(TINY)

    def test_test_set(self):
        self.check(app.SAMPLE['applications'])

    def test_detect_does_not_change_loaded_rows(self):
        s = app.Session()
        s.load('x', app.parse_applications(raw(TINY)))
        before = [dict(r) for r in s.rows]
        s.run_detect()
        self.assertEqual(s.rows, before)


class SessionFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = app.Session()
        cls.s.load_sample()
        cls.summary = cls.s.run_detect()

    def test_sample_loaded(self):
        info = self.s.info()
        self.assertEqual(info['rows'], 5000)
        self.assertEqual(info['labels'], 287)
        self.assertEqual(len(info['sample']), 5)

    def test_summary(self):
        d = self.summary
        self.assertEqual(d['scored'], 5000)
        self.assertEqual(d['rings'], len({g for _, g, _ in self.s.res if g}))
        self.assertGreater(d['rings'], 0)
        self.assertLessEqual(len(d['top']), 10)
        scores = [t['score'] for t in d['top']]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_evaluate_matches_official_evaluation(self):
        sys.path.insert(0, os.path.join(ROOT, 'eval'))
        import evaluate
        total, parts, table = evaluate.evaluate(os.path.join(ROOT, 'testcases'), quiet=True)
        got = self.s.evaluate()
        self.assertAlmostEqual(got['total'], total, places=9)
        self.assertEqual(got['parts'], parts)
        self.assertEqual(round(got['total'], 1), 81.7)
        # same per-family table as evaluate.py when it is given the test set's families file
        rings = {}
        for aid, g in self.s.labels.items():
            rings.setdefault(g, set()).add(aid)
        pred = [{'application_id': r['application_id'], 'fraud_score': sc, 'ring_id': g}
                for r, (sc, g, _) in zip(self.s.rows, self.s.res)]
        want = evaluate.family_table(rings, self.s.families, pred)
        self.assertEqual([(f['family'], f['rings'], f['members'], f['recall'], f['ring_recall'])
                          for f in got['families']], want)
        self.assertEqual(len(got['families']), 8)

    def test_honest_family_lookup(self):            # the Nayak family shares a phone and is not a ring
        m = self.s.lookup('a00024')['match']
        self.assertEqual(m['row']['name'], 'Babita Nayak')
        self.assertEqual(m['ring'], '')
        self.assertLess(m['score'], 0.5)
        self.assertEqual(m['label'], '')
        self.assertEqual({o['application_id'] for o in m['linked']}, {'A00459', 'A00595'})
        self.assertTrue(all(o['shares'] == 'phone' and o['ring'] == '' for o in m['linked']))

    def test_ring_member_lookup(self):
        i = next(i for i, (_, g, _) in enumerate(self.s.res) if g)
        aid, ring = self.s.rows[i]['application_id'], self.s.res[i][1]
        m = self.s.lookup(aid)['match']
        self.assertEqual(m['ring'], ring)
        self.assertIn(aid, m['ring_members'])
        self.assertEqual(len(m['ring_members']), sum(1 for _, g, _ in self.s.res if g == ring))
        self.assertTrue(m['reasons'])

    def test_name_search(self):
        r = self.s.lookup('  NAYAK ')
        self.assertNotIn('match', r)
        self.assertTrue(all('nayak' in x['name'].lower() for x in r['matches']))
        self.assertLessEqual(len(r['matches']), app.MAX_MATCHES)
        self.assertGreaterEqual(r['total'], len(r['matches']))
        self.assertEqual(self.s.lookup('Babita Nayak')['total'], 3)     # three different women of that name
        self.assertEqual(self.s.lookup('zzzz-nobody')['matches'], [])

    def test_empty_lookup_refused(self):
        with self.assertRaises(app.DataError):
            self.s.lookup('   ')

    def test_ring_view_is_the_ring_view_tool(self):
        page = self.s.ring_view()
        self.assertIn('<!DOCTYPE html>', page)
        for g in {g for _, g, _ in self.s.res if g}:
            self.assertIn('<section class="ring" id="%s">' % g, page)
        self.assertIn('Test data only', page)   # answer key shown under each ring for the test set


    def test_file_facts(self):
        info = self.s.info()
        rows = self.s.rows
        self.assertEqual(info['phones'], len({r['device_id'].strip().lower() for r in rows if r['device_id'].strip()}))
        self.assertEqual(info['accounts'], len({r['payout_account_hash'].strip().lower() for r in rows
                                                if r['payout_account_hash'].strip()}))
        self.assertEqual(info['pins'], len({r['pin_code'] for r in rows}))
        self.assertEqual((info['first'], info['last']),
                         (min(r['ts'] for r in rows)[:10], max(r['ts'] for r in rows)[:10]))

    def test_squares_one_per_application_in_time_order(self):
        sq = self.summary['squares']
        self.assertEqual(sq['unit'], 1)
        self.assertEqual(len(sq['ids']), 5000)
        order = sorted(range(5000), key=lambda i: (app.parse_ts(self.s.rows[i]['ts']), i))
        self.assertEqual(sq['ids'], [self.s.rows[i]['application_id'] for i in order])
        self.assertEqual(sum(sq['n_ring']), self.summary['in_rings'])
        by_id = {r['application_id']: x for r, x in zip(self.s.rows, self.s.res)}
        for aid, ring, score in zip(sq['ids'], sq['rings'], sq['scores']):
            self.assertEqual((ring, score), (by_id[aid][1], by_id[aid][0]))

    def test_squares_group_a_big_file(self):
        with mock.patch.object(app, 'MAX_SQUARES', 1000):
            sq = self.s._squares()
        self.assertEqual((sq['unit'], len(sq['ids'])), (5, 1000))
        self.assertEqual(sum(sq['n_ring']), self.summary['in_rings'])     # no ring member lost or counted twice
        self.assertTrue(all((n > 0) == bool(g) for n, g in zip(sq['n_ring'], sq['rings'])))

    def test_ring_cards_say_what_the_ring_view_says(self):
        cards = self.s.ring_cards(app.MAX_CARDS)
        self.assertEqual(cards['total'], self.summary['rings'])
        page = self.s.ring_view()
        heads = re.findall(r'<section class="ring" id="([^"]+)">\s*<div class="top"><div><div class="rid">[^<]*</div>'
                           r'<h2>(.*?)</h2>', page)
        self.assertEqual(len(heads), cards['total'])
        shown = cards['rings']
        self.assertEqual([c['id'] for c in shown], [g for g, _ in heads][:len(shown)])     # same order
        for c, (g, h) in zip(shown, heads):
            self.assertEqual(c['headline'], html.unescape(h))
            idx = [i for i, x in enumerate(self.s.res) if x[1] == c['id']]
            self.assertEqual(c['size'], len(idx))
            self.assertEqual(c['score'], max(self.s.res[i][0] for i in idx))
            self.assertAlmostEqual(c['amount'], sum(float(self.s.rows[i]['amount'] or 0) for i in idx))
        self.assertEqual(len(self.s.ring_cards(4)['rings']), 4)
        self.assertEqual(self.s.ring_cards(-1)['rings'], [])

    def test_lookup_names_what_is_shared(self):
        m = self.s.lookup('A00024')['match']
        for o in m['linked']:
            self.assertEqual(o['kind'], 'device_id')
            self.assertEqual(o['value'], m['row']['device_id'])


class OrderRules(unittest.TestCase):
    def test_steps_need_their_inputs(self):
        s = app.Session()
        for f in (s.run_detect, s.evaluate, lambda: s.lookup('A1'), lambda: s.set_labels({'A1': 'R1'})):
            with self.assertRaises(app.DataError):
                f()
        s.load('x', app.parse_applications(raw(TINY)))
        with self.assertRaises(app.DataError) as cm:
            s.evaluate()
        self.assertIn('detector first', str(cm.exception))
        s.run_detect()
        with self.assertRaises(app.DataError) as cm:
            s.evaluate()
        self.assertIn('answer key', str(cm.exception))
        s.set_labels(app.parse_labels(raw(TINY_LABELS), {r['application_id'] for r in s.rows}))
        self.assertIn('total', s.evaluate())
        self.assertEqual(s.evaluate()['families'], [])     # no families file for an uploaded answer key

    def test_lookup_before_detect_has_no_scores(self):
        s = app.Session()
        s.load('x', app.parse_applications(raw(TINY)))
        m = s.lookup(s.rows[0]['application_id'])['match']
        self.assertNotIn('score', m)

    def test_new_file_forgets_old_results(self):
        s = app.Session()
        s.load_sample()
        s.run_detect()
        s.load('x', app.parse_applications(raw(TINY)))
        self.assertIsNone(s.res)
        self.assertIsNone(s.labels)
        self.assertIsNone(s.ring_view())
        self.assertIsNone(s.squares)
        with self.assertRaises(app.DataError):
            s.ring_cards()


def strip_theme(page):
    """The ring view page without the one style sheet the app adds."""
    return re.sub(r'<style id="app-look">[^<]*</style>', '', page, count=1)


def added_css(page):
    return re.search(r'<style id="app-look">([^<]*)</style>', page).group(1)


def css_block(page, start):
    """The text of one CSS rule block, from `start` to its closing brace."""
    i = page.index(start)
    return page[i:page.index('}', i)]


class Looks(unittest.TestCase):
    """The night and paper looks: the page and the ring view use one set of colours, and nothing else changes."""

    @classmethod
    def setUpClass(cls):
        s = app.Session()
        s.load_sample()
        s.run_detect()
        cls.page = s.ring_view()

    def test_unknown_look_leaves_the_ring_view_alone(self):
        for t in ('', 'dark', 'NIGHT', 'night</style><script>alert(1)</script>'):
            self.assertEqual(app.themed_ring_view(self.page, t), self.page)

    def test_night_adds_one_style_sheet_and_nothing_else(self):
        out = app.themed_ring_view(self.page, 'night')
        self.assertEqual(strip_theme(out), self.page)
        self.assertEqual(out.count('</head>'), 1)
        self.assertGreater(out.index('id="app-look"'), self.page.index('</style>'))   # after the tool's own, so it wins
        self.assertIn('color-scheme:dark', added_css(out))
        for old, (_, new) in app.RING_VIEW_RECOLOUR.items():
            self.assertIn('.edge[stroke="%s"]{stroke:%s}' % (old, new), out)
            self.assertIn('rect[fill="%s"]{fill:%s}' % (old, new), out)

    def test_paper_only_moves_sim_off_purple(self):
        out = app.themed_ring_view(self.page, 'paper')
        self.assertEqual(strip_theme(out), self.page)
        self.assertNotIn('color-scheme:dark', out)
        self.assertIn('.edge[stroke="#7b3fbf"]{stroke:#0e9f8a}', out)
        self.assertEqual(re.findall(r'\.edge\[stroke="(#\w+)"\]', added_css(out)), ['#7b3fbf'])

    def test_empty_ring_view_takes_the_look_too(self):
        out = app.themed_ring_view(app.EMPTY_RING_VIEW, 'night')
        self.assertIn('Run the detector', out)
        self.assertIn('color-scheme:dark', out)

    def test_recolours_cover_every_tool_colour(self):
        rv = app.ring_view
        tool = {c for _, _, c in rv.KINDS + rv.SOFT_KINDS + rv.PERSON_KINDS}
        self.assertEqual(set(app.RING_VIEW_RECOLOUR), tool)
        for _, _, c in rv.KINDS:
            self.assertIn(c, self.page)

    def test_ring_view_and_page_use_the_same_link_colours(self):
        light = css_block(app.PAGE, ':root{')
        night = css_block(app.PAGE, ':root[data-theme="night"]{')
        for col, old in zip(('device_id', 'sim_hash', 'payout_account_hash'), [c for _, _, c in app.ring_view.KINDS]):
            paper, dark = app.RING_VIEW_RECOLOUR[old]
            self.assertEqual(re.search(r'--k-%s:(#\w+)' % col, light).group(1), paper or old)
            self.assertEqual(re.search(r'--k-%s:(#\w+)' % col, night).group(1), dark)

    def test_page_defines_every_colour_it_uses(self):
        p = app.PAGE
        used = set(re.findall(r'var\(--([\w-]+)', p)) | set(re.findall(r'cssv\("--([\w-]+)"', p))
        light = set(re.findall(r'--([\w-]+)\s*:', css_block(p, ':root{')))
        night = set(re.findall(r'--([\w-]+)\s*:', css_block(p, ':root[data-theme="night"]{')))
        self.assertEqual(used - light, set())    # a typo in a colour name would show as missing here
        self.assertEqual(night - light, set())   # the light look defines everything the night look does
        self.assertIn('<html lang="en" data-theme="night">', p)                  # night is the default look
        self.assertIn('if(t==="night"||t==="paper")document.documentElement.dataset.theme=t', p)
        self.assertIn('"/ringview?theme=" + theme()', p)                          # the ring view follows the look


class Wording(unittest.TestCase):
    """The page talks to a visitor, and what it says about our test set and the file format is true."""

    @classmethod
    def setUpClass(cls):
        cls.s = app.Session()
        cls.s.load_sample()
        cls.s.run_detect()
        cls.body = re.sub(r'<[^>]+>', ' ', app.PAGE[app.PAGE.index('<body>'):app.PAGE.index('"use strict"')])

    def test_no_implementation_details_on_the_page(self):
        for w in ('run.py', 'ring_view.py', 'standard library', 'testcases/', 'Jaccard'):
            self.assertNotIn(w, self.body)

    def test_buttons_named_in_the_video_script_are_still_there(self):
        for w in ('Use our test data', 'Go to Detect', 'Run detector', 'rings found', 'Where the rings are', 'Look up',
                  'All flagged rings', 'Open full screen', 'First rows', 'By attack family'):
            self.assertIn(w, self.body)

    def test_test_set_numbers(self):
        f = app.sample_facts()
        self.assertIn('id="n-apps">%s<' % format(f['rows'], ','), app.PAGE)
        self.assertIn('id="n-rings">%d<' % f['rings'], app.PAGE)

    def test_file_help_lists_exactly_the_columns_the_app_needs(self):
        block = app.PAGE[app.PAGE.index('const FIELDS = {'):app.PAGE.index('const field =')]
        self.assertEqual(re.findall(r'(\w+): \["', block), app.COLUMNS)

    def test_load_picture_is_a_real_ring_of_one_person_with_six_phones(self):
        idx = [i for i, x in enumerate(self.s.res) if x[1] == 'G00483']
        rows = [self.s.rows[i] for i in idx]
        names = json.loads(re.search(r'const ART = (\[.*?\]);', app.PAGE).group(1))
        self.assertEqual(sorted(names), sorted(r['name'] for r in rows))
        self.assertEqual((len(rows), len({r['device_id'] for r in rows})), (6, 6))
        self.assertEqual(len({r['dob'] for r in rows}), 1)
        self.assertEqual(len({self.s.labels.get(r['application_id']) for r in rows}), 1)    # one labelled ring
        card = next(c for c in self.s.ring_cards(app.MAX_CARDS)['rings'] if c['id'] == 'G00483')
        self.assertEqual(card['people'], 1)

    def test_everyone_flagged_has_a_reason(self):
        self.assertTrue(all(why for _, ring, why in self.s.res if ring))


class Server(unittest.TestCase):
    """The real HTTP server on a free port on 127.0.0.1."""

    def setUp(self):
        self.srv = app.make_server(port=0)
        self.port = self.srv.server_address[1]
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        c.close()
        ctype = r.getheader('Content-Type') or ''
        return r.status, (json.loads(data) if ctype.startswith('application/json') else data.decode('utf-8'))

    def test_ring_view_adds_no_history_step(self):     # else the browser's Back button leaves a blank ring view
        p = app.PAGE
        self.assertIn('$("rings").contentWindow.location.replace(url)', p)
        self.assertNotRegex(p, r'\.src\s*=[^=]')

    def test_page_is_offline_and_safe(self):
        code, page = self.req('GET', '/')
        self.assertEqual(code, 200)
        for screen in ('s-load', 's-detect', 's-explore', 's-evaluate'):
            self.assertIn('id="%s"' % screen, page)
        # nothing is fetched from the network: no link, script, image, font or fetch to an http(s) address
        # (the SVG namespace string is a name, not an address the browser loads)
        self.assertEqual(re.findall(r'(?:src|href|action)\s*=\s*["\']?\s*https?:', page), [])
        self.assertEqual(re.findall(r'url\(\s*["\']?\s*https?:|@import|fetch\(\s*["\']https?:', page), [])
        self.assertEqual(set(re.findall(r'https?://[^\s"\'<>)]+', page)), {'http://www.w3.org/2000/svg'})
        self.assertNotIn('innerHTML', page)      # file contents only ever reach the page as text
        self.assertNotIn('outerHTML', page)
        self.assertNotIn('insertAdjacentHTML', page)
        self.assertNotIn('document.write', page)

    def test_full_flow(self):
        self.assertEqual(self.req('GET', '/api/state'), (200, {
            'data': None, 'detect': None, 'max_bytes': app.MAX_BYTES, 'max_rows': app.MAX_ROWS,
            'sample': {'rows': 5000, 'rings': 40, 'families': 8}, 'hosted': False}))
        self.assertEqual(self.req('POST', '/api/detect')[0], 400)
        self.assertEqual(self.req('GET', '/api/rings')[0], 400)
        code, j = self.req('POST', '/api/load-sample')
        self.assertEqual((code, j['data']['rows']), (200, 5000))
        code, d = self.req('POST', '/api/detect')
        self.assertEqual(code, 200)
        self.assertEqual(d['scored'], 5000)
        self.assertGreater(d['seconds'], 0)
        code, page = self.req('GET', '/ringview')
        self.assertEqual(code, 200)
        self.assertIn('class="ring"', page)
        code, j = self.req('GET', '/api/lookup?q=A00459')
        self.assertEqual((code, j['match']['row']['name']), (200, 'Ramesh Nayak'))
        code, j = self.req('GET', '/api/evaluate')
        self.assertEqual((code, round(j['total'], 1)), (200, 81.7))
        code, j = self.req('GET', '/api/rings?limit=3')
        self.assertEqual((code, len(j['rings']), j['total']), (200, 3, d['rings']))
        self.assertEqual(self.req('GET', '/api/rings?limit=abc')[0], 400)
        self.assertEqual(len(self.req('GET', '/api/rings?limit=100000')[1]['rings']), min(d['rings'], app.MAX_CARDS))
        code, j = self.req('GET', '/api/state')
        self.assertTrue(j['data']['detected'])
        self.assertEqual(j['detect']['rings'], d['rings'])

    def test_upload_applications_then_labels(self):
        code, j = self.req('POST', '/api/upload?kind=applications&name=..%2F..%2Ftiny.csv', body=raw(TINY))
        self.assertEqual((code, j['data']['rows'], j['data']['name']), (200, 20, 'tiny.csv'))
        code, j = self.req('POST', '/api/upload?kind=labels', body=raw(TINY_LABELS))
        self.assertEqual((code, j['data']['labels']), (200, 13))
        self.assertEqual(self.req('POST', '/api/detect')[0], 200)
        code, j = self.req('GET', '/api/evaluate')
        self.assertEqual(code, 200)
        self.assertGreater(j['total'], 0)

    def test_bad_upload_is_explained_and_keeps_old_data(self):
        self.req('POST', '/api/load-sample')
        code, j = self.req('POST', '/api/upload?kind=applications&name=x.csv', body=b'hello,world\n1,2\n')
        self.assertEqual(code, 400)
        self.assertIn('missing column', j['error'])
        self.assertIn('Its first line has: hello, world', j['error'])
        self.assertEqual(self.req('GET', '/api/state')[1]['data']['rows'], 5000)
        code, j = self.req('POST', '/api/upload?kind=nonsense', body=raw(TINY))
        self.assertEqual(code, 400)

    def test_labels_before_applications(self):
        code, j = self.req('POST', '/api/upload?kind=labels', body=raw(TINY_LABELS))
        self.assertEqual(code, 400)
        self.assertIn('applications first', j['error'])

    def test_oversize_refused_before_reading(self):
        # claims a huge body but sends none: the server must answer 413 without waiting to read it
        code, j = self.req('POST', '/api/upload?kind=applications', body=b'',
                           headers={'Content-Length': str(app.MAX_BYTES + 1)})
        self.assertEqual(code, 413)
        self.assertIn('limit', j['error'])

    def test_unknown_path_and_other_hosts(self):
        self.assertEqual(self.req('GET', '/nope')[0], 404)
        self.assertEqual(self.req('GET', '/', headers={'Host': 'evil.example:%d' % self.port})[0], 403)
        self.assertEqual(self.req('GET', '/', headers={'Host': 'localhost:%d' % self.port})[0], 200)

    def test_ring_view_before_detect(self):
        code, page = self.req('GET', '/ringview')
        self.assertEqual(code, 200)
        self.assertIn('Run the detector', page)

    def test_ring_view_takes_the_page_look(self):
        code, page = self.req('GET', '/ringview?theme=night')
        self.assertEqual(code, 200)
        self.assertIn('Run the detector', page)
        self.assertIn('color-scheme:dark', page)
        self.req('POST', '/api/load-sample')
        self.req('POST', '/api/detect')
        code, plain = self.req('GET', '/ringview')
        self.assertEqual(plain, self.srv.RequestHandlerClass.session.ring_view())   # the tool's page, byte for byte
        for t in ('night', 'paper'):
            code, page = self.req('GET', '/ringview?theme=' + t)
            self.assertEqual((code, strip_theme(page)), (200, plain))
            self.assertIn('id="app-look"', page)
        code, page = self.req('GET', '/ringview?theme=%3Cscript%3E')
        self.assertEqual(page, plain)

    def test_listens_on_localhost_only(self):
        self.assertEqual(self.srv.server_address[0], '127.0.0.1')



class SharedSampleAndStore(unittest.TestCase):
    """Hosted mode: the test set is scored once and shared; each visitor's session is their own."""

    @classmethod
    def setUpClass(cls):
        cls.shared = app.SharedSample()
        cls.shared.warm()
        cls.plain = app.Session()
        cls.plain.load_sample()
        cls.plain.run_detect()

    def visitor(self):
        s = app.Session(self.shared)
        s.load_sample()
        s.run_detect()
        return s

    def test_shared_test_set_gives_the_same_answers(self):
        s, p = self.visitor(), self.plain
        t = self.shared.get()
        self.assertIs(s.rows, t.rows)                  # shared, not loaded or scored again
        self.assertIs(s.res, t.res)
        self.assertEqual(s.res, p.res)
        a, b = s.detect_summary(), p.detect_summary()
        a.pop('seconds'), b.pop('seconds')
        self.assertEqual(a, b)
        self.assertEqual(s.ring_cards(60), p.ring_cards(60))
        self.assertEqual(s.ring_view(), p.ring_view())
        self.assertEqual(s.lookup('A00024'), p.lookup('A00024'))
        self.assertEqual(s.evaluate(), p.evaluate())
        self.assertEqual(s.info(), p.info())

    def test_visitors_cannot_change_each_other(self):
        a, b = self.visitor(), self.visitor()
        t = self.shared.get()
        view = t.ring_view()
        b.load('x', app.parse_applications(raw(TINY)))
        b.run_detect()
        self.assertEqual(a.info()['rows'], 5000)
        self.assertEqual(len(t.rows), 5000)
        # a new answer key for one visitor redraws only their ring view
        a.set_labels({'A00024': 'R1'})
        self.assertIsNot(a.ring_view(), view)
        self.assertIs(t.ring_view(), view)
        self.assertEqual(self.visitor().ring_view(), view)

    def test_before_warm_up_a_session_does_the_work_itself(self):
        s = app.Session(app.SharedSample())            # not warmed yet
        s.load_sample()
        s.run_detect()
        self.assertEqual(s.res, self.plain.res)

    def test_store_keeps_visitors_apart(self):
        st = app.SessionStore(limit=3, idle=100)
        a, sa, new_a = st.get(None, now=0)
        b, sb, new_b = st.get(None, now=1)
        self.assertTrue(new_a and new_b)
        self.assertNotEqual(a, b)
        self.assertIsNot(sa, sb)
        self.assertEqual(st.get(a, now=2)[:3], (a, sa, False))
        c, sc, new = st.get('made-up-id', now=3)         # an unknown id gets a fresh session and id
        self.assertTrue(new)
        self.assertNotEqual(c, 'made-up-id')
        self.assertGreaterEqual(len(a), 20)              # long random ids, not guessable
        st.get(None, now=4)                              # a 4th visitor: b, unused longest, is dropped
        self.assertEqual(len(st), 3)
        self.assertFalse(st.get(a, now=5)[2])            # a was used more recently, so it is kept
        self.assertTrue(st.get(b, now=6)[2])

    def test_store_forgets_idle_visitors(self):
        st = app.SessionStore(limit=10, idle=100)
        a, _, _ = st.get(None, now=0)
        self.assertFalse(st.get(a, now=99)[2])
        self.assertTrue(st.get(a, now=300)[2])

    def test_hosted_limits(self):
        with mock.patch.object(app, 'MAX_BYTES', app.MAX_BYTES), mock.patch.object(app, 'MAX_ROWS', app.MAX_ROWS):
            app.use_hosted_limits()
            self.assertEqual((app.MAX_BYTES, app.MAX_ROWS), (app.HOSTED_MAX_BYTES, app.HOSTED_MAX_ROWS))
            rows = [GOOD.replace('A1,', 'A%d,' % i, 1) for i in range(app.HOSTED_MAX_ROWS + 1)]
            with self.assertRaises(app.DataError) as cm:
                app.parse_applications(csv_bytes(HEADER, *rows))
            self.assertIn('more than %d rows' % app.HOSTED_MAX_ROWS, str(cm.exception))
        self.assertEqual(app.MAX_ROWS, 100_000)          # the laptop limits are back


class HostedServer(unittest.TestCase):
    """The real server in hosted mode, on a free port on 127.0.0.1."""

    @classmethod
    def setUpClass(cls):
        cls.shared = app.SharedSample()
        cls.shared.warm()

    def setUp(self):
        self.store = app.SessionStore(shared=self.shared)
        self.srv = app.make_server(port=0, store=self.store)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def req(self, method, path, cookie=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        h = dict(headers or {})
        if cookie:
            h['Cookie'] = cookie
        c.request(method, path, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        body = json.loads(data) if (r.getheader('Content-Type') or '').startswith('application/json') else data.decode()
        return r.status, body, r.getheader('Set-Cookie')

    def visitor(self):
        code, j, set_cookie = self.req('GET', '/api/state')
        self.assertEqual(code, 200)
        self.assertRegex(set_cookie, r'^ps02sid=[\w-]{20,}; Path=/; HttpOnly; SameSite=Lax$')
        return set_cookie.split(';')[0], j

    def test_each_visitor_has_their_own_data(self):
        a, j = self.visitor()
        self.assertEqual((j['hosted'], j['keep_minutes'], j['data']), (True, 20, None))
        b, _ = self.visitor()
        self.assertNotEqual(a, b)
        self.assertEqual(self.req('POST', '/api/load-sample', a)[0], 200)
        code, d, again = self.req('POST', '/api/detect', a)
        self.assertEqual((code, d['rings'], again), (200, 39, None))   # a known visitor gets no new cookie
        self.assertEqual(round(self.req('GET', '/api/evaluate', a)[1]['total'], 1), 81.7)
        self.assertEqual(self.req('GET', '/api/state', b)[1]['data'], None)
        self.assertEqual(self.req('POST', '/api/detect', b)[0], 400)
        self.assertIn('Run the detector', self.req('GET', '/ringview', b)[1])
        self.assertIn('class="ring"', self.req('GET', '/ringview?theme=night', a)[1])

    def test_any_host_name_is_answered(self):
        code, page, _ = self.req('GET', '/', headers={'Host': 'ps02.onrender.com'})
        self.assertEqual(code, 200)
        self.assertIn('Online demo', page)

    def test_health_check_and_unknown_paths_make_no_session(self):
        self.assertEqual(self.req('GET', '/healthz')[:3], (200, 'ok', None))
        self.assertEqual(self.req('GET', '/nope')[0], 404)
        self.assertEqual(self.req('GET', '/')[2], None)
        self.assertEqual(len(self.store), 0)

    def test_cookie_marked_secure_behind_https_and_bad_cookies_ignored(self):
        _, _, c = self.req('GET', '/api/state', headers={'X-Forwarded-Proto': 'https'})
        self.assertTrue(c.endswith('; Secure'))
        code, j, c = self.req('GET', '/api/state', cookie='ps02sid="unclosed; other=\x00')
        self.assertEqual((code, j['data']), (200, None))
        self.assertTrue(c.startswith('ps02sid='))


class PublicCommand(unittest.TestCase):
    """python app.py --public, as the hosting service starts it: port from $PORT, hosted limits."""

    def test_public_mode_starts_on_port_from_environment(self):
        import socket
        import time
        with socket.socket() as sk:
            sk.bind(('127.0.0.1', 0))
            port = sk.getsockname()[1]
        env = dict(os.environ, PORT=str(port))
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'app.py'), '--public'], env=env, cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            j = None
            for _ in range(100):
                try:
                    c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                    c.request('GET', '/api/state')
                    j = json.loads(c.getresponse().read())
                    c.close()
                    break
                except OSError:
                    time.sleep(0.1)
            self.assertIsNotNone(j, 'the server did not start')
            self.assertEqual((j['hosted'], j['max_bytes'], j['max_rows']),
                             (True, app.HOSTED_MAX_BYTES, app.HOSTED_MAX_ROWS))
        finally:
            p.terminate()
            out = p.communicate(timeout=10)[0]
        self.assertIn('listening on port %d' % port, out)

if __name__ == '__main__':
    unittest.main()
