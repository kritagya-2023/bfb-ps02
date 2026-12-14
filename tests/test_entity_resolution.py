"""Unit tests for the entity-resolution helpers in detector/core.py.

These tests pin down when the detector believes two applications come from the same person.
Each test states the behaviour we WANT; a failure means v0 disagrees with that intent.
"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import (UF, dob_keys, edit1, name_tokens, parse_date, parse_ts,  # noqa: E402
                           resolve_people, same_person, skeleton, tok_match)


def row(name, dob):
    return {'name': name, 'dob': dob}


class TestSkeleton(unittest.TestCase):
    def test_transliteration_variants_collapse(self):
        # common spelling variants of Indian names should map to the same skeleton
        self.assertEqual(skeleton('Kalita'), skeleton('Kalitaa'))
        self.assertEqual(skeleton('Sunita'), skeleton('Suneeta'))

    @unittest.expectedFailure
    def test_ow_spelling_collapses(self):
        # KNOWN BUG B1 (found in Task 1, not fixed yet): skeleton() rewrites 'w'->'v' before its 'ow'->'au' rule,
        # so the 'ow' rule never fires: Chowdhury -> 'cvdr', Choudhury -> 'cdr'.
        self.assertEqual(skeleton('Chowdhury'), skeleton('Choudhury'))

    def test_ow_spelling_still_matches_via_edit_distance(self):
        # impact check for B1: the one-edit fallback in tok_match still treats them as the same surname
        self.assertTrue(tok_match('chowdhury', 'choudhury'))

    def test_case_and_punctuation_ignored(self):
        self.assertEqual(skeleton('RAMESH'), skeleton('ramesh'))
        self.assertEqual(skeleton("D'Souza"), skeleton('DSouza'))

    def test_different_names_differ(self):
        self.assertNotEqual(skeleton('Ramesh'), skeleton('Suresh'))
        self.assertNotEqual(skeleton('Kalita'), skeleton('Saikia'))

    def test_empty_and_non_letters(self):
        self.assertEqual(skeleton(''), '')
        self.assertEqual(skeleton('123'), '')


class TestNameTokens(unittest.TestCase):
    def test_first_and_last(self):
        self.assertEqual(name_tokens('Ramesh Kumar Kalita'), ('ramesh', 'kalita'))

    def test_aliases_and_honorifics(self):
        self.assertEqual(name_tokens('Mohd Irfan'), ('mohammed', 'irfan'))
        self.assertEqual(name_tokens('Md. Irfan'), ('mohammed', 'irfan'))
        self.assertEqual(name_tokens('Smt Rekha Devi'), ('rekha', 'devi'))

    def test_initial_with_dot(self):
        self.assertEqual(name_tokens('R. Kalita'), ('r', 'kalita'))

    def test_single_word_and_empty(self):
        self.assertEqual(name_tokens('Ramesh'), ('ramesh', ''))
        self.assertEqual(name_tokens(''), ('', ''))
        self.assertEqual(name_tokens('   '), ('', ''))


class TestEdit1(unittest.TestCase):
    def test_cases(self):
        self.assertTrue(edit1('ramesh', 'ramesh'))
        self.assertTrue(edit1('ramesh', 'rmesh'))      # deletion
        self.assertTrue(edit1('rmesh', 'ramesh'))      # insertion
        self.assertTrue(edit1('ramesh', 'rameah'))     # substitution
        self.assertFalse(edit1('ramesh', 'suresh'))
        self.assertFalse(edit1('ab', 'abcd'))


class TestSamePerson(unittest.TestCase):
    def sp(self, a, b):
        return bool(same_person(name_tokens(a), name_tokens(b)))

    def test_organiser_sample_variants(self):
        # ring R2 of the organisers' sample: all five should be one person
        for v in ['Ramesh Kalitaa', 'R. Kalita', 'Ramesh K', 'Rmesh Kalita']:
            self.assertTrue(self.sp('Ramesh Kalita', v), v)

    def test_mohammed_spellings(self):
        self.assertTrue(self.sp('Mohammed Irfan', 'Mohd Irfan'))
        self.assertTrue(self.sp('Md Irfan', 'Muhammad Irfan'))

    def test_different_people(self):
        self.assertFalse(self.sp('Ramesh Kalita', 'Suresh Kalita'))
        self.assertFalse(self.sp('Ramesh Kalita', 'Ramesh Saikia'))

    def test_family_members_are_not_one_person(self):
        # two women of one household share a surname but are different people
        self.assertFalse(self.sp('Sunita Devi', 'Rekha Devi'))

    def test_name_written_the_other_way_round(self):
        # Task 14: surname-first and surname-initial-first spellings of one name
        for v in ['Yadav Ramesh', 'Y. Ramesh', 'Ramesh Kumar Yadav', 'YADAV  RAMESH']:
            self.assertTrue(self.sp('Ramesh Yadav', v), v)

    def test_turned_round_family_members_are_not_one_person(self):
        self.assertFalse(self.sp('Sunita Devi', 'Devi Rekha'))
        self.assertFalse(self.sp('Ramesh Yadav', 'Yadav Suresh'))

    def test_empty_names_never_match(self):
        self.assertFalse(self.sp('', ''))
        self.assertFalse(self.sp('', 'Ramesh Kalita'))


class TestDates(unittest.TestCase):
    def test_parse_date_valid_and_invalid(self):
        self.assertEqual(parse_date('1994-03-11'), dt.date(1994, 3, 11))
        self.assertIsNone(parse_date('11/03/1994'))
        self.assertIsNone(parse_date(''))
        self.assertIsNone(parse_date('1994-02-30'))

    def test_parse_ts_invalid_does_not_crash(self):
        self.assertEqual(parse_ts('2026-10-12T08:00:00'), dt.datetime(2026, 10, 12, 8, 0))
        self.assertIsInstance(parse_ts('garbage'), dt.datetime)
        self.assertEqual(parse_ts('2026-10-12T08:00:00Z'), dt.datetime(2026, 10, 12, 8, 0))

    def test_dob_keys(self):
        k = dob_keys(dt.date(1994, 3, 11))
        self.assertIn(dt.date(1994, 3, 11), k)
        self.assertIn(dt.date(1994, 3, 12), k)
        self.assertIn(dt.date(1994, 3, 10), k)
        self.assertIn(dt.date(1994, 11, 3), k)          # day/month swap
        self.assertEqual(dob_keys(None), [])

    def test_dob_keys_no_swap_when_day_over_12(self):
        k = dob_keys(dt.date(1994, 3, 25))
        self.assertEqual(len(k), 3)


class TestUnionFind(unittest.TestCase):
    def test_union_and_find(self):
        uf = UF(5)
        uf.union(0, 1)
        uf.union(3, 4)
        uf.union(1, 4)
        self.assertEqual(len({uf.find(i) for i in range(5)}), 2)
        self.assertEqual(uf.find(0), uf.find(3))
        self.assertNotEqual(uf.find(2), uf.find(0))


class TestResolvePeople(unittest.TestCase):
    def test_sample_ring_is_one_person(self):
        rows = [row('Ramesh Kalita', '1994-03-11'), row('Ramesh Kalitaa', '1994-03-12'),
                row('R. Kalita', '1994-03-11'), row('Ramesh K', '1994-03-12'), row('Rmesh Kalita', '1994-03-11')]
        self.assertEqual(len(set(resolve_people(rows))), 1)

    def test_same_name_different_dob_are_different(self):
        rows = [row('Rahul Kumar', '1990-01-01'), row('Rahul Kumar', '1995-06-20')]
        self.assertEqual(len(set(resolve_people(rows))), 2)

    def test_missing_dob_never_merges(self):
        rows = [row('Rahul Kumar', ''), row('Rahul Kumar', '')]
        self.assertEqual(len(set(resolve_people(rows))), 2)

    def test_empty_input(self):
        self.assertEqual(resolve_people([]), [])

    # ---- B3 regression tests (Task 2)
    def test_b3_fuzzy_match_weeks_apart_is_not_merged(self):
        rows = [{'name': 'Shabana Nayak', 'dob': '1992-02-18', 'ts': '2026-09-22T21:58:00'},
                {'name': 'Sabina Nayak', 'dob': '1992-02-17', 'ts': '2026-10-19T19:35:00'}]
        self.assertEqual(len(set(resolve_people(rows))), 2)

    def test_b3_fuzzy_match_within_window_is_merged(self):
        rows = [{'name': 'Ramesh Kalita', 'dob': '1994-03-11', 'ts': '2026-10-12T08:00:00'},
                {'name': 'Ramesh Kalitaa', 'dob': '1994-03-12', 'ts': '2026-10-18T08:00:00'}]
        self.assertEqual(len(set(resolve_people(rows))), 1)

    def test_b3_fuzzy_match_just_outside_window_is_not_merged(self):
        rows = [{'name': 'Ramesh Kalita', 'dob': '1994-03-11', 'ts': '2026-10-12T08:00:00'},
                {'name': 'Ramesh Kalitaa', 'dob': '1994-03-12', 'ts': '2026-10-19T08:00:01'}]
        self.assertEqual(len(set(resolve_people(rows))), 2)

    def test_b3_exact_match_months_apart_is_merged(self):
        # a genuine repeat borrower: identical name and DOB, two months apart
        rows = [{'name': 'Vinod Yadav', 'dob': '1979-11-30', 'ts': '2026-09-05T11:00:00'},
                {'name': 'VINOD YADAV', 'dob': '1979-11-30', 'ts': '2026-11-05T11:00:00'}]
        self.assertEqual(len(set(resolve_people(rows))), 1)

    def test_turned_round_name_with_same_dob_is_one_person(self):
        rows = [{'name': 'Ramesh Yadav', 'dob': '1984-05-09', 'ts': '2026-10-12T08:00:00'},
                {'name': 'Yadav Ramesh', 'dob': '1984-05-09', 'ts': '2026-10-13T08:00:00'},
                {'name': 'Y. Ramesh', 'dob': '1984-05-09', 'ts': '2026-10-14T08:00:00'}]
        self.assertEqual(len(set(resolve_people(rows))), 1)

    def test_turned_round_name_with_other_dob_is_another_person(self):
        rows = [{'name': 'Ramesh Yadav', 'dob': '1984-05-09', 'ts': '2026-10-12T08:00:00'},
                {'name': 'Yadav Ramesh', 'dob': '1991-12-20', 'ts': '2026-10-13T08:00:00'}]
        self.assertEqual(len(set(resolve_people(rows))), 2)

    def test_b3_organiser_ring_with_timestamps_is_one_person(self):
        names = [('Ramesh Kalita', '1994-03-11'), ('Ramesh Kalitaa', '1994-03-12'), ('R. Kalita', '1994-03-11'),
                 ('Ramesh K', '1994-03-12'), ('Rmesh Kalita', '1994-03-11')]
        rows = [{'name': n, 'dob': d, 'ts': '2026-10-12T%02d:00:00' % (8 + 2 * i)} for i, (n, d) in enumerate(names)]
        self.assertEqual(len(set(resolve_people(rows))), 1)


if __name__ == '__main__':
    unittest.main()
