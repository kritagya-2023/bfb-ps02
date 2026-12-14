"""Task 7: tests for the family_burst rule (a household applying together from one phone) in detector/core.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

N = [0]
FIRST = ['Sunita', 'Ramesh', 'Pooja', 'Arjun', 'Kavita', 'Mohan']


def member(k, surname='Devi', pin='781014', dev='PH', sim=None, acc=None, hour=0):
    N[0] += 1
    n = N[0]
    return {'application_id': 'F%04d' % n, 'ts': '2026-10-%02dT%02d:00:00' % (5 + hour // 24, 9 + hour % 24 // 2),
            'name': '%s %s' % (FIRST[k], surname), 'dob': '19%d-04-%02d' % (60 + 9 * k, 3 + k), 'pin_code': pin,
            'device_id': dev, 'sim_hash': sim or 'sim%04d' % n, 'payout_account_hash': acc or 'acc%04d' % n,
            'ifsc': 'SBIN0%06d' % n, 'amount': str(5000 + 1000 * k), 'channel': 'android'}


def background(n=60):
    return [{'application_id': 'B%04d' % i, 'ts': '2026-10-%02dT10:00:00' % (i % 28 + 1), 'name': 'Person%d Bg%d' % (i, i),
             'dob': '1980-01-%02d' % (i % 28 + 1), 'pin_code': '%d' % (110001 + i), 'device_id': 'bgdev%d' % i,
             'sim_hash': 'bgsim%d' % i, 'payout_account_hash': 'bgacc%d' % i, 'ifsc': 'HDFC0%06d' % i,
             'amount': str(1000 + 37 * i), 'channel': 'android'} for i in range(n)]


def run(group):
    res = detect([dict(r) for r in background() + group])
    return res[-len(group):]


def family(n=3, **kw):
    return [member(k, hour=12 * k, **kw) for k in range(n)]


class FamilyBurst(unittest.TestCase):
    def assert_household(self, group):
        for s, rid, why in run(group):
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def assert_flagged(self, group):
        for s, rid, why in run(group):
            self.assertNotEqual(rid, '')

    def test_family_of_three_within_two_days_is_not_a_ring(self):
        self.assert_household(family(3))

    def test_family_of_four_is_not_a_ring(self):
        self.assert_household(family(4))

    def test_five_people_one_surname_keep_full_weight(self):
        self.assert_flagged(family(5))

    def test_shared_payout_account_is_still_flagged(self):
        self.assert_flagged([member(k, hour=12 * k, acc='ONE_ACC') for k in range(3)])

    def test_shared_sim_is_still_flagged(self):
        self.assert_flagged([member(k, hour=12 * k, sim='ONE_SIM') for k in range(3)])

    def test_different_pin_codes_are_not_a_household(self):
        self.assert_flagged([member(k, hour=12 * k, pin='%d' % (781014 + k)) for k in range(3)])

    def test_different_surnames_are_not_a_household(self):
        # three surnames from three districts: strangers, not a household (one district would be Task 11's
        # local_shared_phone, tested in test_local_shared_phone.py)
        self.assert_flagged([member(k, hour=12 * k, surname=s, pin=p)
                             for k, (s, p) in enumerate(zip(['Devi', 'Das', 'Ali'], ['781014', '842001', '221005']))])

    def test_member_applying_twice_is_not_a_household(self):
        grp = family(3)
        again = dict(grp[0], application_id='F9999', ts='2026-10-06T20:00:00', payout_account_hash='accX', ifsc='X')
        self.assert_flagged(grp + [again])


if __name__ == '__main__':
    unittest.main()
