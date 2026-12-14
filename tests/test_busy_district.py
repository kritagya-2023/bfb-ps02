"""Task 12: the local_shared_phone discount is withdrawn while a district is busy with other local stranger phones."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

FIRST = ['Sunita', 'Ramesh', 'Pooja', 'Arjun', 'Kavita', 'Manoj', 'Rekha', 'Vijay', 'Anita', 'Suresh', 'Lata',
         'Mohan']
SURNAMES = ['Das', 'Ali', 'Bora']


def phone(p, day, district='781'):
    """three unrelated people from one district on phone p, each once with their own SIM and account"""
    out = []
    for k in range(3):
        n = 3 * p + k
        out.append({'application_id': 'P%d_%d' % (p, k), 'ts': '2026-10-%02dT%02d:00:00' % (day + k, 9 + p),
                    'name': '%s %s' % (FIRST[n], SURNAMES[k]), 'dob': '19%d-0%d-%02d' % (60 + n, 1 + k, 3 + n),
                    'pin_code': '%s%03d' % (district, 10 + n), 'device_id': 'PH%d' % p, 'sim_hash': 'sim%d' % n,
                    'payout_account_hash': 'acc%d' % n, 'ifsc': 'SBIN0%06d' % n, 'amount': str(5000 + 700 * n),
                    'channel': 'android'})
    return out


def background(n=60):
    return [{'application_id': 'B%04d' % i, 'ts': '2026-10-%02dT10:00:00' % (i % 28 + 1),
             'name': 'Person%d Bg%d' % (i, i),
             'dob': '1980-01-%02d' % (i % 28 + 1), 'pin_code': '%d' % (110001 + i), 'device_id': 'bgdev%d' % i,
             'sim_hash': 'bgsim%d' % i, 'payout_account_hash': 'bgacc%d' % i, 'ifsc': 'HDFC0%06d' % i,
             'amount': str(1000 + 37 * i), 'channel': 'android'} for i in range(n)]


def run(group):
    return detect([dict(r) for r in background() + group])[-len(group):]


class BusyDistrict(unittest.TestCase):
    def test_three_local_phones_at_once_are_flagged(self):
        out = run(phone(0, 5) + phone(1, 5) + phone(2, 6))
        self.assertTrue(all(rid for s, rid, why in out))

    def test_two_local_phones_at_once_keep_the_discount(self):
        out = run(phone(0, 5) + phone(1, 5))
        self.assertTrue(all(s < 0.5 and not rid for s, rid, why in out))

    def test_local_phones_in_different_weeks_keep_the_discount(self):
        out = run(phone(0, 2) + phone(1, 10) + phone(2, 18))
        self.assertTrue(all(s < 0.5 and not rid for s, rid, why in out))

    def test_phones_in_different_districts_keep_the_discount(self):
        out = run(phone(0, 5, '781') + phone(1, 5, '842') + phone(2, 6, '221'))
        self.assertTrue(all(s < 0.5 and not rid for s, rid, why in out))

    def test_family_with_surname_initial_does_not_make_a_district_busy(self):
        # "Ramesh Y." joins the Yadav household (surname-initial fix), so this family is not a third stranger phone
        fam = [{'application_id': 'F%d' % k, 'ts': '2026-10-05T%02d:00:00' % (8 + 5 * k), 'name': x,
                'dob': '19%d-04-%02d' % (55 + 9 * k, 3 + k), 'pin_code': '781050', 'device_id': 'PHF',
                'sim_hash': 'fsim%d' % k, 'payout_account_hash': 'facc%d' % k, 'ifsc': 'SBIN0%06d' % (50 + k),
                'amount': str(4000 + 900 * k), 'channel': 'android'}
               for k, x in enumerate(['Anil Yadav', 'Sunita Yadav', 'Ramesh Y.'])]
        out = run(phone(0, 5) + phone(1, 5) + fam)
        self.assertTrue(all(s < 0.5 and not rid for s, rid, why in out))


if __name__ == '__main__':
    unittest.main()
