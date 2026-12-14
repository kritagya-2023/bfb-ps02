"""Task 5: tests for the strangers_on_phone feature (phone rotation) in detector/core.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

N = [0]


def app(name, ts, dev, pin='781001', channel='android', dob='1990-01-01'):
    N[0] += 1
    k = N[0]
    return {'application_id': 'P%04d' % k, 'ts': ts, 'name': name, 'dob': dob, 'pin_code': pin, 'device_id': dev,
            'sim_hash': 'sim%04d' % k, 'payout_account_hash': 'acc%04d' % k, 'ifsc': 'SBIN0%06d' % k,
            'amount': str(1000 * (k % 40 + 1)), 'channel': channel}


def background(n=60):
    return [app('Person%d Bg%d' % (i, i), '2026-10-%02dT10:00:00' % (i % 28 + 1), 'bgdev%d' % i,
                pin='%d' % (110001 + i), dob='1980-01-%02d' % (i % 28 + 1)) for i in range(n)]


def run(group):
    rows = background() + group
    res = detect([dict(r) for r in rows])
    return res[-len(group):]


class PhoneRotation(unittest.TestCase):
    def test_rotation_pool_is_flagged(self):
        names = ['Ajay Kumar', 'Neha Das', 'Imran Ali', 'Pooja Yadav', 'Ravi Nair', 'Geeta Sahu']
        # unrelated people from different districts (Task 11)
        pins = ['781001', '842001', '221005', '752010', '462003', '302012']
        grp = [app(n, '2026-10-%02dT%02d:00:00' % (5 + i // 3, 9 + i), 'PH%d' % (i % 2), dob='19%d-02-02' % (70 + i),
                   pin=pins[i]) for i, n in enumerate(names)]
        for s, rid, why in run(grp):
            self.assertGreaterEqual(s, 0.5)
            self.assertIn('same phone within a few days', why)

    def test_two_strangers_same_week_raise_score_but_are_not_a_ring(self):
        out = run([app('Ajay Kumar', '2026-10-05T10:00:00', 'PH', dob='1980-05-05'),
                   app('Neha Das', '2026-10-06T10:00:00', 'PH', dob='1992-07-07')])
        for s, rid, why in out:
            self.assertIn('same phone within a few days', why)
            self.assertLess(s, 0.5)
            self.assertEqual(rid, '')

    def test_family_on_one_phone_does_not_fire(self):
        out = run([app('Sunita Devi', '2026-10-05T10:00:00', 'PH', dob='1980-05-05'),
                   app('Rekha Devi', '2026-10-06T10:00:00', 'PH', dob='1992-07-07')])
        for s, rid, why in out:
            self.assertNotIn('same phone within a few days', why)

    def test_second_hand_phone_weeks_apart_does_not_fire(self):
        out = run([app('Ajay Kumar', '2026-09-05T10:00:00', 'PH', dob='1980-05-05'),
                   app('Neha Das', '2026-10-20T10:00:00', 'PH', dob='1992-07-07')])
        for s, rid, why in out:
            self.assertNotIn('same phone within a few days', why)

    def test_web_terminal_does_not_fire(self):
        out = run([app('Ajay Kumar', '2026-10-05T10:00:00', 'WEB', channel='web', dob='1980-05-05'),
                   app('Neha Das', '2026-10-05T12:00:00', 'WEB', channel='web', dob='1992-07-07')])
        for s, rid, why in out:
            self.assertNotIn('same phone within a few days', why)


if __name__ == '__main__':
    unittest.main()
