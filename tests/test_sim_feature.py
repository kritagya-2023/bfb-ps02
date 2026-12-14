"""Task 4: tests for the 'several people share one SIM' feature (sim_multi_people / family_sim in detector/core.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

N = [0]


def app(name, dob, ts, sim, pin='781001', dev=None, acct=None, amount='5000'):
    N[0] += 1
    k = N[0]
    return {'application_id': 'T%04d' % k, 'ts': ts, 'name': name, 'dob': dob, 'pin_code': pin,
            'device_id': dev or 'dev%04d' % k, 'sim_hash': sim, 'payout_account_hash': acct or 'acc%04d' % k,
            'ifsc': 'SBIN0001234', 'amount': amount, 'channel': 'android'}


def background(n=40):
    # unrelated singletons so that the dataset-level amount quantile is realistic
    return [app('Person%d Bg%d' % (i, i), '1980-01-%02d' % (i % 28 + 1), '2026-10-%02dT10:00:00' % (i % 28 + 1),
                'bgsim%d' % i, pin='%d' % (110001 + i)) for i in range(n)]


def run(rows):
    res = detect([dict(r) for r in rows])
    return {r['application_id']: x for r, x in zip(rows, res)}


class SimFeature(unittest.TestCase):
    def test_three_strangers_on_one_sim_in_a_burst_are_flagged(self):
        ring = [app('Ajay Kumar', '1990-01-01', '2026-10-05T10:00:00', 'S1', pin='781001'),
                app('Neha Das', '1985-05-05', '2026-10-05T20:00:00', 'S1', pin='302012'),
                app('Imran Ali', '1979-09-09', '2026-10-06T09:00:00', 'S1', pin='560001')]
        out = run(background() + ring)
        for r in ring:
            s, rid, why = out[r['application_id']]
            self.assertGreaterEqual(s, 0.5)
            self.assertTrue(rid)
            self.assertIn('one SIM', why)

    def test_household_sharing_a_number_weeks_apart_is_not_flagged(self):
        fam = [app('Sunita Devi', '1985-02-14', '2026-09-03T19:10:00', 'S2', pin='846004'),
               app('Rekha Devi', '1990-07-22', '2026-10-09T20:40:00', 'S2', pin='846004')]
        out = run(background() + fam)
        for r in fam:
            s, rid, why = out[r['application_id']]
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def test_recycled_number_two_strangers_months_apart_is_not_flagged(self):
        pair = [app('Vikram Singh', '1975-03-03', '2026-09-02T10:00:00', 'S3', pin='226010'),
                app('Pooja Yadav', '1999-12-12', '2026-11-25T10:00:00', 'S3', pin='841301')]
        out = run(background() + pair)
        for r in pair:
            self.assertLess(out[r['application_id']][0], 0.5)
            self.assertEqual(out[r['application_id']][1], '')

    def test_same_person_reusing_own_sim_does_not_fire(self):
        me = [app('Vinod Yadav', '1979-11-30', '2026-09-%02dT11:00:00' % d, 'S4', dev='devV', acct='accV')
              for d in (5, 20)]
        out = run(background() + me)
        for r in me:
            self.assertNotIn('one SIM', out[r['application_id']][2])
            self.assertLess(out[r['application_id']][0], 0.5)


if __name__ == '__main__':
    unittest.main()
