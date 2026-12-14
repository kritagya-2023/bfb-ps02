"""Tests for gen/generate.py: both profiles must produce test sets the organisers' checker accepts, deterministically.

The default profile's seed-7 output must stay byte-identical to what it was (sha1 recorded), and testcases/ must be
exactly what its documented command produces, so adding new scenarios can never silently change the test set we submit.
"""
import collections
import csv
import datetime as dt
import filecmp
import hashlib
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
POST_FREEZE = ['id_pack_mules', 'kyc_rental_agent', 'sim_swap_takeover']
TESTCASES_ARGS = ['--seed', '7', '--rings-per-family', '5', '--add-families', ','.join(POST_FREEZE)]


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
        cls.house = os.path.join(cls.tmp, 'house')
        cls.house_f = os.path.join(cls.tmp, 'house_f')
        gen(cls.house, '--seed', '11', '--add-families', 'household_cells')
        gen(cls.house_f, '--seed', '202', '--profile', 'foreign', '--add-families', 'household_cells')
        cls.tc = os.path.join(cls.tmp, 'tc')
        gen(cls.tc, *TESTCASES_ARGS)
        cls.pf_f = os.path.join(cls.tmp, 'pf_f')
        gen(cls.pf_f, '--seed', '303', '--profile', 'foreign', '--add-families', ','.join(POST_FREEZE))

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
        # sha1 of the seed-7 default output, i.e. the test set we committed before the post-freeze families
        for f, h in (('applications.csv', '7350e2d8d191e8ae8ca92d29ecee4f941ed770c3'),
                     ('labels.csv', '6ef1d9c31ba8e194901da280afbf3dcf6bf38bee')):
            with open(os.path.join(self.default, f), 'rb') as fh:
                self.assertEqual(hashlib.sha1(fh.read()).hexdigest(), h, f)

    def test_testcases_are_what_the_documented_command_makes(self):
        for f in ('applications.csv', 'labels.csv'):
            self.assertTrue(filecmp.cmp(os.path.join(self.tc, f), os.path.join(ROOT, 'testcases', f),
                                        shallow=False), f)
        self.assertTrue(filecmp.cmp(os.path.join(self.tc, 'families.csv'),
                                    os.path.join(ROOT, 'eval', 'testcases_families.csv'), shallow=False))
        self.assertIn(' '.join(TESTCASES_ARGS[:4]), open(os.path.join(ROOT, 'testcases', 'README.md')).read())

    def test_post_freeze_datasets_pass_validation(self):
        for d in (self.tc, self.pf_f):
            rep, rings = self.validate(d)
            self.assertEqual(rep.errors, [], d)
            fams = {r['ring_id']: r['family'] for r in read(os.path.join(d, 'families.csv'))}
            for f in POST_FREEZE:
                self.assertIn(f, fams.values())

    def test_post_freeze_shapes(self):
        apps = {a['application_id']: a for a in read(os.path.join(self.tc, 'applications.csv'))}
        fams = {r['ring_id']: r['family'] for r in read(os.path.join(self.tc, 'families.csv'))}
        members = collections.defaultdict(list)
        for l in read(os.path.join(self.tc, 'labels.csv')):
            members[l['ring_id']].append(apps[l['application_id']])
        by_name = collections.defaultdict(list)
        for a in apps.values():
            by_name[(a['name'], a['dob'])].append(a)
        for rid, mem in members.items():
            devs = {a['device_id'] for a in mem}
            accts = {a['payout_account_hash'] for a in mem}
            if fams[rid] == 'id_pack_mules':
                self.assertEqual(len(devs), len(mem))                       # a fresh phone every time
                self.assertTrue(3 <= len(accts) <= 4, rid)                  # rented accounts
            elif fams[rid] == 'kyc_rental_agent':
                self.assertLessEqual(len(devs), 2)
                self.assertEqual(len({a['pin_code'][:3] for a in mem}), 1)  # one district
                self.assertEqual(len({a['sim_hash'] for a in mem}), len(mem))  # villagers' own SIMs
            elif fams[rid] == 'sim_swap_takeover':
                self.assertLessEqual(len(devs), 2)
                for a in mem:                                               # the victim's own earlier application
                    own = [b for b in by_name[(a['name'], a['dob'])] if b['application_id'] != a['application_id']]
                    self.assertTrue(any(b['sim_hash'] == a['sim_hash'] and b['ts'] < a['ts'] for b in own), rid)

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

    def test_foreign_profile_unchanged(self):
        # Task 9 added an opt-in family; the foreign profile's output must not move (sha1 recorded before Task 9)
        with open(os.path.join(self.foreign, 'applications.csv'), 'rb') as f:
            self.assertEqual(hashlib.sha1(f.read()).hexdigest(), '72825685cad1f5bd1337d7c8effbd8dd59c8fd9d')

    def test_household_cells_datasets_pass_validation(self):
        for d in (self.house, self.house_f):
            rep, rings = self.validate(d)
            self.assertEqual(rep.errors, [], d)
            fams = {r['ring_id']: r['family'] for r in read(os.path.join(d, 'families.csv'))}
            self.assertIn('household_cells', fams.values())
            self.assertEqual(len(read(os.path.join(d, 'applications.csv'))), 5000)

    def test_household_cells_shape(self):
        apps = {a['application_id']: a for a in read(os.path.join(self.house, 'applications.csv'))}
        fams = {r['ring_id']: r['family'] for r in read(os.path.join(self.house, 'families.csv'))}
        members = collections.defaultdict(list)
        for l in read(os.path.join(self.house, 'labels.csv')):
            if fams[l['ring_id']] == 'household_cells':
                members[l['ring_id']].append(apps[l['application_id']])
        self.assertEqual(len(members), 8)
        for rid, mem in members.items():
            cells = collections.defaultdict(list)
            for a in mem:
                cells[a['device_id']].append(a)
            self.assertTrue(2 <= len(cells) <= 4, rid)
            for c in cells.values():
                self.assertTrue(3 <= len(c) <= 4, rid)
                self.assertEqual(len({a['name'].split()[-1] for a in c}), 1)     # one surname
                self.assertEqual(len({a['pin_code'] for a in c}), 1)             # one pin
                self.assertEqual(len({a['sim_hash'] for a in c}), len(c))        # own SIMs
                self.assertEqual(len({a['payout_account_hash'] for a in c}), len(c))  # own accounts

    def test_household_lookalikes_only_when_requested(self):
        def lookalikes(d):
            lab = {l['application_id'] for l in read(os.path.join(d, 'labels.csv'))}
            by_dev = collections.defaultdict(list)
            for a in read(os.path.join(d, 'applications.csv')):
                if a['application_id'] not in lab and a['channel'] != 'web':
                    by_dev[a['device_id']].append(a)
            n = 0
            for v in by_dev.values():
                ts = sorted(dt.datetime.fromisoformat(a['ts']) for a in v)
                one_surname = len({a['name'].split()[-1] for a in v}) == 1
                if len(v) >= 3 and one_surname and ts[-1] - ts[0] <= dt.timedelta(hours=48):
                    n += 1
            return n
        self.assertEqual(lookalikes(self.default), 0)
        self.assertGreaterEqual(lookalikes(self.house), 10)

    def test_household_cells_is_deterministic(self):
        again = os.path.join(self.tmp, 'house_again')
        gen(again, '--seed', '11', '--add-families', 'household_cells')
        for f in ('applications.csv', 'labels.csv', 'families.csv'):
            self.assertTrue(filecmp.cmp(os.path.join(self.house, f), os.path.join(again, f), shallow=False), f)

    def test_unknown_added_family_fails_loudly(self):
        p = subprocess.run([sys.executable, GEN, '--out', os.path.join(self.tmp, 'y'), '--add-families', 'nope'],
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)

    def test_unknown_family_fails_loudly(self):
        p = subprocess.run([sys.executable, GEN, '--out', os.path.join(self.tmp, 'x'), '--profile', 'foreign',
                            '--families', 'no_such_family'], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)


if __name__ == '__main__':
    unittest.main()
