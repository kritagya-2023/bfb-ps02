"""The leave-one-family-out script (eval/lofo.py) must never change the submitted detector, and its fit must behave."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'eval'))
from detector import core  # noqa: E402
import lofo  # noqa: E402


def app(i, dev, acc, name):
    return {'application_id': 'A%d' % i, 'ts': '2026-10-01T%02d:00:00' % (8 + i), 'name': name,
            'dob': '1990-01-%02d' % (i + 1), 'pin_code': '78101%d' % i, 'device_id': dev, 'sim_hash': 's%d' % i,
            'payout_account_hash': acc, 'ifsc': 'SBIN0%06d' % i, 'amount': '5000', 'channel': 'android'}


class TestLofo(unittest.TestCase):
    def test_hand_weights_are_restored_after_a_run(self):
        before = dict(core.W)
        rows = [app(i, 'd%d' % i, 'acc', n) for i, n in enumerate(['Ravi Das', 'Anil Bora', 'Geeta Ali'])]
        lofo.run_with({k: 0.0 for k in before}, rows)
        self.assertEqual(core.W, before)

    def test_no_ring_member_in_training_data_switches_the_stage_off(self):
        xy = [({'soft_people': 4}, False), ({'soft_people': 5}, False)]
        self.assertIsNone(lofo.fit(xy, ['soft_people'], 'soft_base'))

    def test_fit_gives_a_ring_only_rule_a_positive_weight_and_an_unseen_rule_none(self):
        xy = [({'chain': 1}, True)] * 20 + [({}, False)] * 200 + [({'chain': 1}, False)] * 2
        w = lofo.fit(xy, ['chain', 'name_variants'], 'base')
        self.assertGreater(w['chain'], 1.0)
        self.assertLess(w['base'], 0.0)
        self.assertEqual(w['name_variants'], 0.0)


if __name__ == '__main__':
    unittest.main()
