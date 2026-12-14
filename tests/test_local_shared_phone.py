"""Task 11: tests for local_shared_phone (unrelated people from one district sharing a phone) in detector/core.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

N = [0]
FIRST = ['Sunita', 'Ramesh', 'Pooja', 'Arjun', 'Kavita']


def member(k, surname, pin='781014', sim=None, acc=None, hour=None):
    N[0] += 1
    n = N[0]
    h = 12 * k if hour is None else hour
    return {'application_id': 'L%04d' % n, 'ts': '2026-10-%02dT%02d:00:00' % (5 + h // 24, h % 24),
            'name': '%s %s' % (FIRST[k], surname), 'dob': '19%d-04-%02d' % (60 + 9 * k, 3 + k), 'pin_code': pin,
            'device_id': 'PH', 'sim_hash': sim or 'sim%04d' % n, 'payout_account_hash': acc or 'acc%04d' % n,
            'ifsc': 'SBIN0%06d' % n, 'amount': str(5000 + 1000 * k), 'channel': 'android'}


def background(n=60):
    return [{'application_id': 'B%04d' % i, 'ts': '2026-10-%02dT10:00:00' % (i % 28 + 1),
             'name': 'Person%d Bg%d' % (i, i),
             'dob': '1980-01-%02d' % (i % 28 + 1), 'pin_code': '%d' % (110001 + i), 'device_id': 'bgdev%d' % i,
             'sim_hash': 'bgsim%d' % i, 'payout_account_hash': 'bgacc%d' % i, 'ifsc': 'HDFC0%06d' % i,
             'amount': str(1000 + 37 * i), 'channel': 'android'} for i in range(n)]


def run(group):
    return detect([dict(r) for r in background() + group])[-len(group):]


class LocalSharedPhone(unittest.TestCase):
    def assert_not_ring(self, group):
        for s, rid, why in run(group):
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def assert_ring(self, group):
        for s, rid, why in run(group):
            self.assertNotEqual(rid, '')

    def test_local_agent_phone_is_not_a_ring(self):
        pins = ['781014', '781022', '781035']           # three neighbours in one district
        self.assert_not_ring([member(k, s, pin=p) for k, (s, p) in enumerate(zip(['Das', 'Ali', 'Bora'], pins))])

    def test_household_with_married_in_member_is_not_a_ring(self):
        self.assert_not_ring([member(0, 'Devi'), member(1, 'Devi'), member(2, 'Kalita')])

    def test_strangers_from_three_districts_are_still_a_ring(self):
        pins = ['781014', '842001', '221005']
        self.assert_ring([member(k, s, pin=p) for k, (s, p) in enumerate(zip(['Das', 'Ali', 'Bora'], pins))])

    def test_shared_payout_account_is_still_a_ring(self):
        self.assert_ring([member(k, s, acc='ONE') for k, s in enumerate(['Das', 'Ali', 'Bora'])])

    def test_shared_sim_is_still_a_ring(self):
        self.assert_ring([member(k, s, sim='ONE') for k, s in enumerate(['Das', 'Ali', 'Bora'])])

    def test_two_strangers_are_not_enough(self):
        # the rule needs three people; two strangers were never a ring on their own (Task 5) and stay so
        self.assert_not_ring([member(0, 'Das'), member(1, 'Ali')])


if __name__ == '__main__':
    unittest.main()
