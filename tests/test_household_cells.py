"""Task 8: tests for linking household-sized cells of one ring (link_household_cells) in detector/core.py."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import detector.core as C  # noqa: E402

N = [0]
FIRST = ['Sunita', 'Ramesh', 'Pooja', 'Arjun', 'Kavita', 'Mohan', 'Lakshmi', 'Dipak', 'Anjali', 'Bikash',
         'Rekha', 'Hemanta', 'Gita', 'Pranab', 'Mousumi']
SURNAMES = ['Devi', 'Bora', 'Nair', 'Gogoi', 'Sahu']


def cell(c, start, amounts, size=3, gap_h=3):
    """one household cell: size people, one phone, one surname and pin, own SIMs and accounts"""
    out = []
    for k in range(size):
        N[0] += 1
        n = N[0]
        t = dt.datetime(2026, 10, 5) + dt.timedelta(hours=start + gap_h * k)
        out.append({'application_id': 'K%04d' % n, 'ts': t.isoformat(timespec='seconds'),
                    'name': '%s %s' % (FIRST[3 * c + k], SURNAMES[c]), 'dob': '19%d-%02d-%02d' % (60 + 9 * k, c + 1, 3 + k),
                    'pin_code': '%d' % (781014 + 100 * c), 'device_id': 'PH%d' % c, 'sim_hash': 'sim%04d' % n,
                    'payout_account_hash': 'acc%04d' % n, 'ifsc': 'SBIN0%06d' % n, 'amount': str(amounts[k % len(amounts)]),
                    'channel': 'android'})
    return out


def background(n=80, amount=None):
    return [{'application_id': 'B%04d' % i, 'ts': '2026-10-%02dT10:00:00' % (i % 28 + 1), 'name': 'Person%d Bg%d' % (i, i),
             'dob': '1980-01-%02d' % (i % 28 + 1), 'pin_code': '%d' % (110001 + i), 'device_id': 'bgdev%d' % i,
             'sim_hash': 'bgsim%d' % i, 'payout_account_hash': 'bgacc%d' % i, 'ifsc': 'HDFC0%06d' % i,
             'amount': str(amount or 1000 + 100 * (i % 30)), 'channel': 'android'} for i in range(n)]


def run(cells, bg=None):
    rows = (bg or background()) + [r for c in cells for r in c]
    out = C.detect([dict(r) for r in rows])
    return [out[len(rows) - sum(map(len, cells)):][sum(map(len, cells[:j])):sum(map(len, cells[:j + 1]))]
            for j in range(len(cells))]


def ids(res):
    return {rid for s, rid, why in res}


class HouseholdCells(unittest.TestCase):
    def test_three_coordinated_cells_become_one_ring(self):
        res = run([cell(0, 0, [37000]), cell(1, 2, [36000]), cell(2, 5, [38000])])
        rid = ids(res[0])
        self.assertEqual(len(rid), 1)
        self.assertTrue(next(iter(rid)).startswith('H'))
        for r in res:
            self.assertEqual(ids(r), rid)
            for s, _, why in r:
                self.assertGreaterEqual(s, 0.5)
                self.assertIn('household-like groups', why)

    def test_one_household_alone_stays_unflagged(self):
        for s, rid, why in run([cell(0, 0, [37000])])[0]:
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def test_households_with_spread_amounts_are_not_linked(self):
        res = run([cell(0, 0, [2000, 9000, 30000]), cell(1, 2, [3000, 12000, 40000])])
        for r in res:
            self.assertEqual(ids(r), {''})

    def test_households_days_apart_are_not_linked(self):
        res = run([cell(0, 0, [37000]), cell(1, 60, [37000])])
        for r in res:
            self.assertEqual(ids(r), {''})

    def test_common_amount_is_not_evidence(self):
        # everyone in the file asks for the same amount: matching it says nothing about coordination
        res = run([cell(0, 0, [37000]), cell(1, 2, [37000])], bg=background(amount=37000))
        for r in res:
            self.assertEqual(ids(r), {''})

    def test_link_rule_is_symmetric(self):
        t = dt.datetime(2026, 10, 5)
        a = {'t0': t, 'amts': [36000.0, 37000.0, 38000.0], 'n': 3, 'web': 0.0}
        b = {'t0': t + dt.timedelta(hours=20), 'amts': [37000.0] * 3, 'n': 3, 'web': 0.0}
        amts = sorted([1000.0 + 100 * i for i in range(200)] + [37000.0] * 6)
        self.assertTrue(C.household_cells_linked(a, b, amts))
        self.assertTrue(C.household_cells_linked(b, a, amts))
        self.assertFalse(C.household_cells_linked(a, dict(b, t0=t + dt.timedelta(hours=30)), amts))
        self.assertFalse(C.household_cells_linked(a, dict(b, web=1.0), amts))


if __name__ == '__main__':
    unittest.main()
