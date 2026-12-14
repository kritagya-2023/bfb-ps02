"""Task 10: names written surname-first or initial-first ("Reddy Deepa", "C. Ajay") in the household and
stranger rules."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import detector.core as C  # noqa: E402

FIRST = ['Ajay', 'Deepa', 'Ramesh', 'Manoj', 'Sangeeta', 'Sanjay', 'Imran', 'Neha', 'Pooja', 'Ravi']
LAST = ['Choudhury', 'Reddy', 'Kumar', 'Das', 'Nair', 'Ali', 'Bora', 'Sahu']


def background():
    """80 honest one-off applicants written "First Last", so the file shows which words are surnames"""
    return [{'application_id': 'B%04d' % i, 'ts': '2026-10-%02dT10:00:00' % (i % 28 + 1),
             'name': '%s %s' % (FIRST[i % len(FIRST)], LAST[(i // len(FIRST) + i) % len(LAST)]),
             'dob': '19%d-01-%02d' % (70 + i % 30, i % 28 + 1), 'pin_code': '%d' % (110001 + i),
             'device_id': 'bgdev%d' % i,
             'sim_hash': 'bgsim%d' % i, 'payout_account_hash': 'bgacc%d' % i, 'ifsc': 'HDFC0%06d' % i,
             'amount': str(1000 + 100 * (i % 30)), 'channel': 'android'} for i in range(80)]


def on_phone(names):
    """one phone, one pin, own SIMs and accounts, ten hours apart"""
    ts = ['2026-10-05T08:00:00', '2026-10-05T18:00:00', '2026-10-06T04:00:00', '2026-10-06T14:00:00']
    return [{'application_id': 'F%d' % k, 'ts': ts[k], 'name': n, 'dob': '19%d-04-%02d' % (60 + 9 * k, 3 + k),
             'pin_code': '781014', 'device_id': 'PH', 'sim_hash': 'fs%d' % k, 'payout_account_hash': 'fa%d' % k,
             'ifsc': 'SBIN0%06d' % k, 'amount': str(4000 + 1000 * k), 'channel': 'android'}
            for k, n in enumerate(names)]


def run(group):
    return C.detect([dict(r) for r in background() + group])[-len(group):]


class NameFormats(unittest.TestCase):
    def test_orient_names_uses_the_whole_file(self):
        rows = background() + [{'name': n} for n in ('Reddy Deepa', 'C. Ajay', 'R. Kumar', 'Ramesh Kumar', 'Imran')]
        got = C.orient_names(rows)[-5:]
        self.assertEqual(got, [('deepa', 'reddy'), ('ajay', 'c'), ('r', 'kumar'), ('ramesh', 'kumar'), ('imran', '')])

    def test_names_written_normally_are_unchanged(self):
        rows = background()
        self.assertEqual(C.orient_names(rows), [C.name_tokens(r['name']) for r in rows])

    def test_surname_initial_joins_matching_surname(self):
        self.assertEqual(len(C.surname_set([('manoj', 'choudhury'), ('ajay', 'c')])), 1)
        self.assertEqual(len(C.surname_set([('manoj', 'choudhury'), ('ajay', 'k')])), 2)

    def test_initial_matches_surname_as_written(self):
        # Task 12: the skeleton of "yadav" is "idv", so the initial is compared with the written first letter
        for full, initial in [('yadav', 'y'), ('wani', 'w'), ('zaidi', 'z'), ('qureshi', 'q'), ('phukan', 'p')]:
            self.assertEqual(len(C.surname_set([('anil', full), ('ramesh', initial)])), 1, full)
        self.assertEqual(len(C.surname_set([('anil', 'iyer'), ('ramesh', 'y')])), 2)

    def test_household_in_mixed_formats_is_not_a_ring(self):
        for s, rid, why in run(on_phone(['Manoj Choudhury', 'Sangeeta Choudhury', 'C. Ajay'])):
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')
        for s, rid, why in run(on_phone(['Deepa Reddy', 'Reddy Sanjay', 'R. Pooja'])):
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def test_strangers_in_mixed_formats_still_flagged(self):
        group = on_phone(['Manoj Choudhury', 'Nair Deepa', 'K. Imran'])
        for r, pin in zip(group, ['781014', '842001', '221005']):    # three districts (Task 11)
            r['pin_code'] = pin
        for s, rid, why in run(group):
            self.assertIn('same phone within a few days', why)
            self.assertNotEqual(rid, '')


if __name__ == '__main__':
    unittest.main()
