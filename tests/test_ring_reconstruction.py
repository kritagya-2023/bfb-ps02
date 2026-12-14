"""Task 6: tests for merging flagged ring fragments (approach B) in detector/core.py."""
import datetime as dt
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import detector.core as C  # noqa: E402

N = [0]
SURNAMES = ['Kumar', 'Das', 'Ali', 'Yadav', 'Nair', 'Sahu', 'Bora', 'Singh', 'Gogoi', 'Khan']


def app(ts, acc=None, dev=None, amount=2000, ifsc='SBIN0000001', channel='android'):
    N[0] += 1
    k = N[0]
    return {'application_id': 'R%04d' % k, 'ts': ts, 'name': 'Name%d %s' % (k, SURNAMES[k % len(SURNAMES)]),
            'dob': '19%02d-03-%02d' % (60 + k % 40, k % 28 + 1), 'pin_code': '%d' % (781001 + k),
            'device_id': dev or 'dev%04d' % k, 'sim_hash': 'sim%04d' % k, 'payout_account_hash': acc or 'acc%04d' % k,
            'ifsc': ifsc, 'amount': str(amount), 'channel': channel}


def at(day, hour):
    return (dt.datetime(2026, 10, 1) + dt.timedelta(days=day, hours=hour)).isoformat(timespec='seconds')


def mule(acc, day, hour=9, n=4, amount=2000):
    """n different people paid into one account, one application an hour (a flagged fragment linked by account)."""
    return [app(at(day, hour + j), acc=acc, amount=amount) for j in range(n)]


def background(n=60):
    return [app(at(i % 28, 10), amount=1000 + 37 * i) for i in range(n)]


def run(*groups):
    rows = background()
    for g in groups:
        rows += g
    return {r['application_id']: o for r, o in zip(rows, C.detect([dict(r) for r in rows]))}


def ids(out, grp):
    return {out[r['application_id']][1] for r in grp}


class MergeFlaggedFragments(unittest.TestCase):
    def test_co_timed_same_shape_fragments_get_one_ring_id(self):
        a, b, c = mule('ACC_A', 5), mule('ACC_B', 5), mule('ACC_C', 5, hour=10)
        out = run(a, b, c)
        rid = ids(out, a)
        self.assertEqual(len(rid), 1)
        self.assertTrue(next(iter(rid)).startswith('M'))
        self.assertEqual(ids(out, b), rid)
        self.assertEqual(ids(out, c), rid)

    def test_scores_are_unchanged_by_the_merge(self):
        rows = background() + mule('ACC_A', 5) + mule('ACC_B', 5) + mule('ACC_C', 5, hour=10)
        merged = C.detect([dict(r) for r in rows])
        with mock.patch.object(C, 'merge_flagged_fragments', return_value=[]):
            plain = C.detect([dict(r) for r in rows])
        self.assertEqual([o[0] for o in merged], [o[0] for o in plain])
        self.assertEqual([o[2] for o in merged], [o[2] for o in plain])
        # only ring ids differ, and no application gains or loses a ring id
        self.assertTrue(any(m[1] != p[1] for m, p in zip(merged, plain)))
        self.assertFalse(any(bool(m[1]) != bool(p[1]) for m, p in zip(merged, plain)))

    def test_fragments_in_different_weeks_are_not_merged(self):
        a, b = mule('ACC_A', 2), mule('ACC_B', 12)
        out = run(a, b)
        self.assertNotEqual(ids(out, a), ids(out, b))
        self.assertTrue(next(iter(ids(out, a))).startswith('G'))

    def test_different_amount_level_is_not_merged(self):
        a, b = mule('ACC_A', 5, amount=2000), mule('ACC_B', 5, amount=30000)
        out = run(a, b)
        self.assertNotEqual(ids(out, a), ids(out, b))

    def test_different_size_is_not_merged(self):
        a, b = mule('ACC_A', 5, n=3), mule('ACC_B', 5, hour=8, n=8)
        out = run(a, b)
        self.assertNotEqual(ids(out, a), ids(out, b))

    def test_weak_fragment_is_never_merged(self):
        a = mule('ACC_A', 5)
        weak = [app(at(5, 9), acc='ACC_W'), app(at(5, 13), acc='ACC_W')]   # two people, one account: score < 0.5
        out = run(a, weak)
        for r in weak:
            self.assertLess(out[r['application_id']][0], 0.5)
            self.assertEqual(out[r['application_id']][1], '')
        self.assertTrue(next(iter(ids(out, a))).startswith('G'))

    def test_different_link_types_are_not_merged(self):
        a = mule('ACC_A', 5)
        phone = [app(at(5, 9 + j), dev='PHONE_X') for j in range(4)]   # four strangers on one phone, own accounts
        out = run(a, phone)
        self.assertGreaterEqual(min(out[r['application_id']][0] for r in phone), 0.5)
        self.assertNotEqual(ids(out, a), ids(out, phone))

    def test_belong_together_is_symmetric_and_respects_span_limit(self):
        t = dt.datetime(2026, 10, 5)
        base = {'t0': t, 't1': t + dt.timedelta(hours=4), 'link': {'a'}, 'n': 4, 'gap': 3600.0, 'amt': 2000.0, 'web': 0.0}
        other = dict(base, n=5, t1=t + dt.timedelta(hours=5))
        self.assertTrue(C.fragments_belong_together(base, other))
        self.assertTrue(C.fragments_belong_together(other, base))
        long_a = dict(base, t1=t + dt.timedelta(hours=200))
        long_b = dict(base, t1=t + dt.timedelta(hours=210))
        self.assertFalse(C.fragments_belong_together(long_a, long_b))   # both over 168 h: not a burst
        self.assertFalse(C.fragments_belong_together(base, dict(other, link={'d'})))
        self.assertFalse(C.fragments_belong_together(base, dict(other, web=1.0)))


if __name__ == '__main__':
    unittest.main()
