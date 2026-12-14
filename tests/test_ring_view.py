"""The analyst ring view (tools/ring_view.py): one self-contained page, a screen for every flagged ring, nothing
fetched from the network, the same bytes every time, and scores taken from the detector unchanged."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import ring_view  # noqa: E402
from detector.core import detect  # noqa: E402


def app(i, dev, acc, name, pin, hour, sim=None):
    return {'application_id': 'A%02d' % i, 'ts': '2026-10-01T%02d:%02d:00' % (hour, i), 'name': name,
            'dob': '19%02d-02-%02d' % (60 + i, i + 1), 'pin_code': pin, 'device_id': dev,
            'sim_hash': sim or 's%d' % i, 'payout_account_hash': acc, 'ifsc': 'SBIN0%06d' % (1000 + i),
            'amount': '45000', 'channel': 'android'}


def mule_file():
    names = ['Ravi Das', 'Anil Bora', 'Geeta Ali', 'Sunil Nath', 'Rekha Sahu', 'Imran Khan']
    pins = ['781010', '841020', '226030', '752040', '462050', '302060']
    rows = [app(i, 'dev%d' % i, 'MULE', n, p, 9 + i) for i, (n, p) in enumerate(zip(names, pins))]
    rows += [app(20 + i, 'bg%d' % i, 'own%d' % i, 'Person%d Bg%d' % (i, i), '1100%02d' % i, 10) for i in range(30)]
    return rows


class TestRingView(unittest.TestCase):
    def setUp(self):
        self.rows = mule_file()
        self.res = detect([dict(r) for r in self.rows])

    def test_every_flagged_ring_gets_a_screen(self):
        page = ring_view.render(self.rows, self.res)
        rings = {g for _, g, _ in self.res if g}
        self.assertTrue(rings)
        for g in rings:
            self.assertIn('<section class="ring" id="%s">' % g, page)
        self.assertIn('Bank accounts shared', page)
        self.assertIn('6 applications by 6 different people', page)
        self.assertIn('Hold the payouts to the bank account', page)

    def test_page_is_self_contained(self):
        page = ring_view.render(self.rows, self.res)
        self.assertIsNone(re.search(r'(src|href)="(https?:)?//', page))
        self.assertNotIn('@import', page)

    def test_same_input_same_bytes_and_cli_matches(self):
        a = ring_view.render(self.rows, self.res, title='t')
        b = ring_view.render(self.rows, detect([dict(r) for r in self.rows]), title='t')
        self.assertEqual(a, b)
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'applications.csv')
            with open(src, 'w', newline='', encoding='utf-8') as f:
                import csv
                w = csv.DictWriter(f, fieldnames=list(self.rows[0]))
                w.writeheader()
                w.writerows(self.rows)
            out = os.path.join(d, 'view.html')
            subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'ring_view.py'), '--input', src, '--out', out],
                           check=True, capture_output=True)
            self.assertIn('id="%s"' % next(g for _, g, _ in self.res if g), open(out, encoding='utf-8').read())

    def test_names_are_escaped(self):
        rows = [dict(r) for r in self.rows]
        rows[0]['name'] = '<b>Ravi</b> Das'
        page = ring_view.render(rows, detect([dict(r) for r in rows]))
        self.assertNotIn('<b>Ravi</b>', page)


if __name__ == '__main__':
    unittest.main()
