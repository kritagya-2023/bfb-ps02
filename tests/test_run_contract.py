"""End-to-end tests of run.py: the contract the organisers' evaluation script relies on.

    python run.py --input <applications.csv> --output <scores.csv>
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, 'tests', 'fixtures')
HEADER = ['application_id', 'ts', 'name', 'dob', 'pin_code', 'device_id', 'sim_hash', 'payout_account_hash', 'ifsc',
          'amount', 'channel']


def run(inp, out, *extra):
    return subprocess.run([sys.executable, os.path.join(ROOT, 'run.py'), '--input', inp, '--output', out, *extra],
                          capture_output=True, text=True, timeout=120)


def read(p):
    with open(p, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class RunContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.inp = os.path.join(FIX, 'tiny_applications.csv')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def out(self, name='scores.csv'):
        return os.path.join(self.tmp, name)

    def test_format(self):
        p = run(self.inp, self.out())
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(self.out(), encoding='utf-8') as f:
            self.assertEqual(f.readline().strip(), 'application_id,fraud_score,ring_id')
        rows = read(self.out())
        ids_in = [r['application_id'] for r in read(self.inp)]
        self.assertEqual([r['application_id'] for r in rows], ids_in)      # one row per input row, same order
        for r in rows:
            s = float(r['fraud_score'])
            self.assertTrue(0.0 <= s <= 1.0, r)

    def test_deterministic(self):
        run(self.inp, self.out('a.csv'))
        run(self.inp, self.out('b.csv'))
        with open(self.out('a.csv'), 'rb') as a, open(self.out('b.csv'), 'rb') as b:
            self.assertEqual(a.read(), b.read())

    def test_input_order_does_not_change_scores(self):
        rows = read(self.inp)
        rev = os.path.join(self.tmp, 'rev.csv')
        with open(rev, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, HEADER)
            w.writeheader()
            w.writerows(reversed(rows))
        run(self.inp, self.out('a.csv'))
        run(rev, self.out('b.csv'))
        a = {r['application_id']: r['fraud_score'] for r in read(self.out('a.csv'))}
        b = {r['application_id']: r['fraud_score'] for r in read(self.out('b.csv'))}
        self.assertEqual(a, b)

    def test_sample_rings_flagged_and_honest_not(self):
        run(self.inp, self.out())
        res = {r['application_id']: r for r in read(self.out())}
        rings = {}
        for l in read(os.path.join(FIX, 'tiny_labels.csv')):
            rings.setdefault(l['ring_id'], []).append(l['application_id'])
        for rid, members in rings.items():
            got = {res[a]['ring_id'] for a in members}
            self.assertEqual(len(got), 1, '%s split across clusters %s' % (rid, got))
            self.assertNotEqual(got, {''}, '%s not given a ring_id' % rid)
        for aid, r in res.items():
            if aid.startswith('H'):
                self.assertEqual(r['ring_id'], '', 'honest %s was put in a ring' % aid)
                self.assertLess(float(r['fraud_score']), 0.5, 'honest %s scored high' % aid)

    def test_explain_file(self):
        p = run(self.inp, self.out(), '--explain', self.out('why.csv'))
        self.assertEqual(p.returncode, 0, p.stderr)
        why = read(self.out('why.csv'))
        self.assertEqual(len(why), len(read(self.inp)))
        self.assertTrue(all(w['reasons'] for w in why if w['ring_id']))

    def test_header_only_file(self):
        empty = os.path.join(self.tmp, 'empty.csv')
        with open(empty, 'w', encoding='utf-8') as f:
            f.write(','.join(HEADER) + '\n')
        p = run(empty, self.out())
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(read(self.out()), [])

    def test_bad_values_do_not_crash(self):
        rows = read(self.inp)[:3]
        rows[0]['ts'] = 'not-a-time'
        rows[1]['dob'] = ''
        rows[2]['amount'] = ''
        bad = os.path.join(self.tmp, 'bad.csv')
        with open(bad, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, HEADER)
            w.writeheader()
            w.writerows(rows)
        p = run(bad, self.out())
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(read(self.out())), 3)

    def test_utf8_bom_and_crlf(self):
        with open(self.inp, encoding='utf-8') as f:
            txt = f.read()
        bom = os.path.join(self.tmp, 'bom.csv')
        with open(bom, 'w', encoding='utf-8-sig', newline='') as f:
            f.write(txt.replace('\n', '\r\n'))
        p = run(bom, self.out())
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(read(self.out())[0]['application_id'], 'A00011')


if __name__ == '__main__':
    unittest.main()
