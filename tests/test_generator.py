"""Tests for gen/generate.py: both profiles must produce test sets the organisers' checker accepts, deterministically.

The default profile must also stay byte-identical to the committed testcases/ (generated with --seed 7), so adding
new scenarios can never silently change the test set we submit.
"""
import csv
import filecmp
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from bfb_checker import Report, validate_ps02  # noqa: E402

GEN = os.path.join(ROOT, 'gen', 'generate.py')
FOREIGN = ['mule_slow', 'device_rotation', 'sim_recycler', 'org_sample_style', 'big_ring']


def gen(out, *args):
    p = subprocess.run([sys.executable, GEN, '--out', out, *args], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    return p


def read(p):
    with open(p, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.default = os.path.join(cls.tmp, 'default')
        cls.foreign = os.path.join(cls.tmp, 'foreign')
        gen(cls.default, '--seed', '7')
        gen(cls.foreign, '--seed', '101', '--profile', 'foreign')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def validate(self, d):
        rep = Report()
        with open(os.path.join(d, 'README.md'), 'w') as f:      # the checker needs the family declarations
            f.write('Attack family: a\nAttack family: b\n')
        rings = validate_ps02(read(os.path.join(d, 'applications.csv')), read(os.path.join(d, 'labels.csv')), rep,
                              open(os.path.join(d, 'README.md')).read())
        return rep, rings

    def test_default_profile_unchanged(self):
        for f in ('applications.csv', 'labels.csv'):
            self.assertTrue(filecmp.cmp(os.path.join(self.default, f), os.path.join(ROOT, 'testcases', f),
                                        shallow=False), f)

    def test_both_profiles_pass_checker_validation(self):
        for d in (self.default, self.foreign):
            rep, rings = self.validate(d)
            self.assertEqual(rep.errors, [], d)
            self.assertGreaterEqual(len(rings), 3)

    def test_foreign_ring_share_and_families(self):
        apps = read(os.path.join(self.foreign, 'applications.csv'))
        labels = read(os.path.join(self.foreign, 'labels.csv'))
        fams = {r['ring_id']: r['family'] for r in read(os.path.join(self.foreign, 'families.csv'))}
        self.assertEqual(len(apps), 5000)
        self.assertTrue(0.02 <= len(labels) / len(apps) <= 0.10, len(labels) / len(apps))
        self.assertEqual(sorted(set(fams.values())), sorted(FOREIGN))
        self.assertEqual({l['ring_id'] for l in labels}, set(fams))     # every declared ring has members

    def test_foreign_is_deterministic(self):
        again = os.path.join(self.tmp, 'again')
        gen(again, '--seed', '101', '--profile', 'foreign')
        for f in ('applications.csv', 'labels.csv', 'families.csv'):
            self.assertTrue(filecmp.cmp(os.path.join(self.foreign, f), os.path.join(again, f), shallow=False), f)

    def test_foreign_differs_from_default(self):
        # the point of the profile: concentrated branches and continuous amounts
        apps = read(os.path.join(self.foreign, 'applications.csv'))
        self.assertLessEqual(len({a['ifsc'] for a in apps}), 40 + 200)   # 40-branch pool + ring-only branches
        self.assertGreater(len({a['amount'] for a in apps}), 100)

    def test_unknown_family_fails_loudly(self):
        p = subprocess.run([sys.executable, GEN, '--out', os.path.join(self.tmp, 'x'), '--profile', 'foreign',
                            '--families', 'no_such_family'], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == '__main__':
    unittest.main()
