"""Task 13: hub identifiers (public terminals, placeholder ids) and long silences do not link applications."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from detector.core import detect  # noqa: E402

FIRST = ['Sunita', 'Ramesh', 'Pooja', 'Arjun', 'Kavita', 'Manoj', 'Rekha', 'Vijay', 'Anita', 'Suresh', 'Lata',
         'Mohan', 'Geeta', 'Ravi', 'Neha', 'Imran', 'Asha', 'Deepak', 'Seema', 'Ajay']
LAST = ['Das', 'Ali', 'Bora', 'Nair', 'Sahu', 'Gupta', 'Reddy', 'Khan', 'Patil', 'Singh']


def app(n, day, hour=10, dev=None, sim=None, acc=None, channel='android', pin=None):
    return {'application_id': 'X%03d' % n, 'ts': '2026-%s:00:00' % day_ts(day, hour),
            'name': '%s %s' % (FIRST[n % 20], LAST[(n // 2) % 10]),
            'dob': '19%d-%02d-%02d' % (60 + n % 30, 1 + n % 12, 1 + n % 28),
            'pin_code': pin or '%d' % (400001 + 37 * n), 'device_id': dev or 'dev%d' % n,
            'sim_hash': sim or 'sim%d' % n,
            'payout_account_hash': acc or 'acc%d' % n, 'ifsc': 'HDFC0%06d' % n, 'amount': str(3000 + 113 * n),
            'channel': channel}


def day_ts(day, hour):
    month, d = (9, day) if day <= 30 else (10, day - 30) if day <= 61 else (11, day - 61)
    return '%02d-%02dT%02d' % (month, d, hour)


def background(n=40):
    return [app(200 + i, 1 + (i * 2) % 85) for i in range(n)]


def run(rows):
    return detect([dict(r) for r in rows])


class HubIdentifiers(unittest.TestCase):
    def test_public_terminal_does_not_glue_a_ring_to_villagers(self):
        # 12 villagers use one web terminal over three months; one member of a 5-person mule ring also uses it
        villagers = [app(i, 1 + 7 * i, dev='CSC1', channel='web') for i in range(12)]
        ring = [app(20 + k, 40, hour=9 + k, acc='MULE') for k in range(5)]
        ring[0]['device_id'], ring[0]['channel'] = 'CSC1', 'web'
        out = run(background() + villagers + ring)
        v, r = out[40:52], out[52:]
        self.assertTrue(all(not rid for _, rid, _ in v))
        self.assertTrue(all(rid and rid == r[0][1] for _, rid, _ in r))

    def test_placeholder_sim_does_not_link_strangers(self):
        # 30 unrelated phone applications, one a day for a month, carry the same placeholder SIM hash; so does one
        # member of a 5-person mule ring
        rows = [app(i, 1 + i, sim='0000000000000000') for i in range(30)]
        ring = [app(40 + k, 50, hour=9 + k, acc='MULE3') for k in range(5)]
        ring[0]['sim_hash'] = '0000000000000000'
        out = run(background() + rows + ring)
        self.assertTrue(all(not rid for _, rid, _ in out[40:70]))
        self.assertTrue(all(rid and rid == out[70][1] for _, rid, _ in out[70:]))

    def test_burst_on_one_phone_is_still_a_ring(self):
        # a device farm: one handset, seven people within a day; never a hub, however many people
        farm = [app(60 + k, 30, hour=8 + k, dev='FARM') for k in range(7)]
        out = run(background() + farm)
        self.assertTrue(all(rid and rid == out[40][1] for _, rid, _ in out[40:]))

    def test_identifier_silent_for_weeks_does_not_link(self):
        # a ring member's phone is used by two family members five and eight weeks later
        ring = [app(80 + k, 20, hour=9 + k, acc='MULE2') for k in range(4)]
        ring[0]['device_id'] = 'FAMPH'
        fam = [app(90 + k, 55 + 21 * k, dev='FAMPH', pin=ring[0]['pin_code']) for k in range(2)]
        out = run(background() + ring + fam)
        self.assertTrue(all(rid for _, rid, _ in out[40:44]))
        self.assertTrue(all(not rid for _, rid, _ in out[44:]))

    def test_blank_identifier_links_nothing(self):
        rows = [app(i, 1 + i // 3, hour=8 + i % 3) for i in range(9)]   # three strangers a day, no device id
        for r in rows:
            r['device_id'] = ''
        out = run(background() + rows)
        self.assertTrue(all(s < 0.5 and not rid for s, rid, _ in out[40:]))


if __name__ == '__main__':
    unittest.main()
