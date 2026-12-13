#!/usr/bin/env python3
"""Synthetic loan-application generator for PS-02 (One Person, Many Phones).

Writes applications.csv + labels.csv in the published schema, plus families.csv (ring_id -> attack family, ours only).
Standard library only, fully deterministic for a given --seed.

Honest population (unlabelled, deliberately noisy so a naive detector over-flags):
  * repeat borrowers (same person, device, SIM, account, applying again weeks later)
  * phone upgrades and SIM swaps of one person
  * families sharing one dual-SIM phone (same surname and pin, own SIMs and accounts, weeks apart)
  * Common Service Centre / cyber-cafe web terminals (one device id, many villagers, weeks apart)
  * joint accounts of a married couple (same account, same surname, same pin)

Attack families (labelled), each a different evasion style:
  payout_mule      many people, many phones, all paying into 1-2 mule accounts, in a burst of hours
  device_farm      1-2 handsets, a fresh SIM per application, name/DOB variants, within a day
  daisy_chain      every identifier shared by exactly two consecutive applications, spread over 1-3 weeks
  identity_reuse   one stolen identity (name+DOB, spelling varied) applied from unrelated phones and accounts
  sleeper_branch   no shared identifiers at all; mule accounts opened at one branch, one pin, near-max amounts,
                   evenly spaced over weeks (the hard family: only attribute similarity gives it away)

Usage:
  python gen/generate.py --out testcases --seed 7
  python gen/generate.py --out /tmp/d --seed 11 --families payout_mule,device_farm --style 2
"""
import argparse
import csv
import datetime as dt
import hashlib
import os
import random

FAMILIES = ['payout_mule', 'device_farm', 'daisy_chain', 'identity_reuse', 'sleeper_branch']

FIRST = ['Aarav', 'Ajay', 'Amit', 'Anil', 'Arjun', 'Bikash', 'Deepak', 'Dilip', 'Gaurav', 'Hemant', 'Imran', 'Irfan',
         'Jitendra', 'Karan', 'Manoj', 'Mohammed', 'Mukesh', 'Naveen', 'Pankaj', 'Pradeep', 'Rahul', 'Rajesh', 'Ramesh',
         'Ravi', 'Sachin', 'Sanjay', 'Santosh', 'Suresh', 'Sunil', 'Vikram', 'Vinod', 'Yusuf', 'Abdul', 'Bhupen',
         'Dhruba', 'Pranjal', 'Anjali', 'Anita', 'Bharti', 'Deepa', 'Fatima', 'Geeta', 'Jyoti', 'Kavya', 'Lakshmi',
         'Meena', 'Neha', 'Nisha', 'Pooja', 'Priya', 'Rekha', 'Rupali', 'Sangeeta', 'Shabana', 'Sunita', 'Usha',
         'Babita', 'Mamoni', 'Rinku', 'Sabina']
LAST = ['Kumar', 'Singh', 'Sharma', 'Yadav', 'Das', 'Devi', 'Khan', 'Ansari', 'Patel', 'Gupta', 'Verma', 'Mishra',
        'Prasad', 'Paswan', 'Mandal', 'Sahu', 'Nayak', 'Behera', 'Kalita', 'Baruah', 'Saikia', 'Bora', 'Gogoi',
        'Deka', 'Nath', 'Ali', 'Hussain', 'Shaikh', 'Pawar', 'Jadhav', 'Naidu', 'Reddy', 'Nair', 'Pillai', 'Ghosh',
        'Mondal', 'Barman', 'Rajbongshi', 'Choudhury', 'Thakur']
# 3-digit pin prefixes of Tier 2-4 districts (Assam, Bihar, UP, Odisha, MP, Rajasthan, WB, Jharkhand, Maharashtra)
PIN_PREFIX = ['781', '782', '783', '784', '785', '786', '787', '788', '841', '842', '843', '845', '846', '847', '851',
              '852', '854', '221', '226', '231', '243', '262', '273', '752', '754', '756', '761', '764', '462', '470',
              '474', '302', '313', '332', '721', '731', '736', '814', '825', '431', '444', '413']
BANKS = ['SBIN', 'SBIN', 'SBIN', 'PUNB', 'BARB', 'CNRB', 'UBIN', 'BKID', 'CBIN', 'IDIB', 'IOBA', 'UCBA', 'HDFC', 'ICIC',
         'UTIB', 'KKBK', 'AIRP', 'IPOS', 'FINO', 'PYTM', 'ESFB', 'UJVN']
AMOUNTS = [1000, 1500, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 12000, 15000, 20000, 25000, 30000, 40000, 50000]
AMT_W = [10, 6, 12, 12, 6, 12, 5, 6, 9, 3, 6, 5, 3, 3, 2, 1]
START = dt.datetime(2026, 9, 1)
DAYS = 89
VARIANTS = {'Mohammed': ['Mohd', 'Md', 'Mohammad', 'Muhammad'], 'Lakshmi': ['Laxmi', 'Lakshmee'],
            'Pradeep': ['Pardeep', 'Pradip'], 'Jyoti': ['Jyothi', 'Joti'], 'Sunita': ['Suneeta'], 'Deepak': ['Dipak'],
            'Choudhury': ['Chowdhury', 'Chaudhary'], 'Hussain': ['Hussein', 'Husain'], 'Kalita': ['Kalitaa'],
            'Baruah': ['Barua', 'Borua'], 'Rajesh': ['Rajes'], 'Dilip': ['Dileep']}


class Gen:
    def __init__(self, seed, style):
        self.r = random.Random(seed)
        self.style = style
        self.n = 0
        self.rows = []
        self.labels = []
        self.fam = {}

    # ---------- primitives
    def hx(self, prefix=''):
        h = hashlib.sha1(str(self.r.random()).encode()).hexdigest()[:16]
        return prefix + h if self.style != 2 else prefix + h[:12].upper()

    def device(self):
        return self.hx('d_' if self.style != 2 else 'DEV')

    def sim(self):
        return self.hx()

    def acct(self):
        return self.hx('acc_' if self.style == 3 else '')

    def pin(self, prefix=None):
        return (prefix or self.r.choice(PIN_PREFIX)) + '%03d' % self.r.randint(1, 60)

    def ifsc(self, bank=None):
        return (bank or self.r.choice(BANKS)) + '0' + '%06d' % self.r.randint(1000, 999999)

    def name(self, last=None):
        return '%s %s' % (self.r.choice(FIRST), last or self.r.choice(LAST))

    def dob(self, lo=1966, hi=2006):
        return dt.date(self.r.randint(lo, hi), self.r.randint(1, 12), self.r.randint(1, 28))

    def amount(self):
        return self.r.choices(AMOUNTS, AMT_W)[0]

    def channel(self):
        return self.r.choices(['android', 'ios', 'web'], [86, 4, 10])[0]

    def ts(self, day=None):
        d = self.r.uniform(0, DAYS) if day is None else day
        base = START + dt.timedelta(days=int(d))
        hour = self.r.choices(range(24), [1, 1, 1, 1, 1, 2, 4, 6, 7, 8, 8, 7, 7, 7, 6, 6, 7, 8, 9, 10, 10, 8, 5, 2])[0]
        return base + dt.timedelta(hours=hour, minutes=self.r.randint(0, 59))

    def clamp(self, t):
        lo, hi = START, START + dt.timedelta(days=DAYS, hours=23)
        return min(max(t, lo), hi)

    def add(self, t, name, dob, pin, dev, sim, acc, ifsc, amt, ch, ring=None, family=None):
        self.n += 1
        aid = 'A%05d' % self.n
        self.rows.append([aid, self.clamp(t).strftime('%Y-%m-%dT%H:%M:%S'), name, dob.isoformat(), pin, dev, sim, acc,
                          ifsc, str(amt), ch])
        if ring:
            self.labels.append((aid, ring))
            self.fam[ring] = family

    def person(self, last=None, pin_prefix=None):
        return {'name': self.name(last), 'dob': self.dob(), 'pin': self.pin(pin_prefix), 'dev': self.device(),
                'sim': self.sim(), 'acc': self.acct(), 'ifsc': self.ifsc(), 'ch': self.channel()}

    def apply(self, p, t=None, amt=None):
        self.add(t or self.ts(), p['name'], p['dob'], p['pin'], p['dev'], p['sim'], p['acc'], p['ifsc'],
                 amt or self.amount(), p['ch'])

    # ---------- honest population
    def honest(self, target):
        while self.n < target:
            k = self.r.random()
            if k < 0.07:      # repeat borrower: 2-4 applications, weeks apart, growing amounts
                p = self.person()
                d0 = self.r.uniform(0, 40)
                for j in range(self.r.randint(2, 4)):
                    self.apply(p, self.ts(min(DAYS, d0 + j * self.r.uniform(12, 25))))
            elif k < 0.10:    # phone upgrade or SIM swap
                p = self.person()
                self.apply(p)
                if self.r.random() < 0.5:
                    p['dev'] = self.device()
                else:
                    p['sim'] = self.sim()
                self.apply(p)
            elif k < 0.13:    # family on one dual-SIM phone
                last, pre = self.r.choice(LAST), self.r.choice(PIN_PREFIX)
                dev, pin = self.device(), self.pin(pre)
                for _ in range(self.r.randint(2, 3)):
                    p = self.person(last, pre)
                    p['dev'], p['pin'], p['ch'] = dev, pin, 'android'
                    self.apply(p)
            elif k < 0.135:   # Common Service Centre web terminal
                dev, pre = self.device(), self.r.choice(PIN_PREFIX)
                for _ in range(self.r.randint(8, 30)):
                    p = self.person(pin_prefix=pre)
                    p['dev'], p['ch'] = dev, 'web'
                    self.apply(p)
            elif k < 0.14:    # joint account of a couple
                last, pre = self.r.choice(LAST), self.r.choice(PIN_PREFIX)
                a, b = self.person(last, pre), self.person(last, pre)
                b['acc'], b['ifsc'], b['pin'] = a['acc'], a['ifsc'], a['pin']
                self.apply(a)
                self.apply(b)
            else:
                self.apply(self.person())

    # ---------- attack families
    def ring(self, family, rid):
        r = self.r
        day = r.uniform(3, DAYS - 25)
        t0 = self.ts(day)
        big = lambda: r.choice([20000, 25000, 30000, 40000, 50000, 49000, 45000])
        if family == 'payout_mule':
            accs = [self.acct() for _ in range(r.choice([1, 1, 2]))]
            ifsc = self.ifsc()
            for i in range(r.randint(5, 12)):
                p = self.person()
                t = t0 + dt.timedelta(minutes=r.randint(5, 50) * i)
                self.add(t, p['name'], p['dob'], p['pin'], p['dev'], p['sim'], r.choice(accs), ifsc, big(),
                         p['ch'], rid, family)
        elif family == 'device_farm':
            devs = [self.device() for _ in range(r.choice([1, 1, 2]))]
            base = self.person()
            first, last = base['name'].split(' ', 1)
            for i in range(r.randint(4, 10)):
                if r.random() < 0.6:
                    f2 = r.choice(VARIANTS.get(first, [first, first[0] + '.', first[:-1]]))
                    l2 = r.choice(VARIANTS.get(last, [last, last + 'a', last[0]]))
                    nm, dob = '%s %s' % (f2, l2), base['dob'] + dt.timedelta(days=r.choice([0, 0, 1, -1, 31]))
                else:
                    nm, dob = self.name(), self.dob()
                t = t0 + dt.timedelta(minutes=r.randint(10, 120) * i)
                self.add(t, nm, dob, self.pin(), r.choice(devs), self.sim(), self.acct(), self.ifsc(), big(),
                         r.choice(['android', 'android', 'web']), rid, family)
        elif family == 'daisy_chain':
            k = r.randint(5, 9)
            devs = [self.device() for _ in range(k)]
            sims = [self.sim() for _ in range(k)]
            accs = [self.acct() for _ in range(k)]
            for i in range(k):
                # app i shares its device with app i-1 or its SIM, alternating, and its account with app i+1
                dev = devs[i // 2]
                sim = sims[(i + 1) // 2]
                acc = accs[i // 2 + (i % 2)]
                p = self.person()
                t = t0 + dt.timedelta(hours=r.uniform(6, 60) * i)
                self.add(t, p['name'], p['dob'], p['pin'], dev, sim, acc, p['ifsc'], big(), p['ch'], rid, family)
        elif family == 'identity_reuse':
            base = self.person()
            first, last = base['name'].split(' ', 1)
            for i in range(r.randint(3, 6)):
                nm = '%s %s' % (r.choice(VARIANTS.get(first, [first]) + [first]),
                                r.choice(VARIANTS.get(last, [last]) + [last]))
                if r.random() < 0.3:
                    nm = nm.upper()
                t = t0 + dt.timedelta(hours=r.uniform(1, 30) * i)
                self.add(t, nm, base['dob'], self.pin(), self.device(), self.sim(), self.acct(), self.ifsc(), big(),
                         self.channel(), rid, family)
        elif family == 'sleeper_branch':
            branch = self.ifsc(r.choice(['AIRP', 'FINO', 'PYTM', 'IPOS', 'SBIN']))
            pre = r.choice(PIN_PREFIX)
            pin = self.pin(pre)
            yr = r.randint(1990, 2003)
            gap = r.uniform(2, 5)
            for i in range(r.randint(5, 9)):
                p = self.person(pin_prefix=pre)
                dob = dt.date(yr, r.randint(1, 12), r.choice([1, 1, 15, 10, 5]))
                t = self.ts(min(DAYS, day + gap * i))
                self.add(t, p['name'], dob, pin, p['dev'], p['sim'], p['acc'], branch,
                         r.choice([49000, 50000, 48000, 45000]), 'android', rid, family)

    def write(self, out):
        os.makedirs(out, exist_ok=True)
        order = sorted(range(len(self.rows)), key=lambda i: self.rows[i][1])
        rows = [self.rows[i] for i in order]
        # renumber in time order so ids leak nothing about ring membership
        remap = {}
        for j, row in enumerate(rows):
            remap[row[0]] = 'A%05d' % (j + 1)
            row[0] = remap[row[0]]
        with open(os.path.join(out, 'applications.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['application_id', 'ts', 'name', 'dob', 'pin_code', 'device_id', 'sim_hash',
                        'payout_account_hash', 'ifsc', 'amount', 'channel'])
            w.writerows(rows)
        with open(os.path.join(out, 'labels.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['application_id', 'ring_id'])
            w.writerows(sorted((remap[a], r) for a, r in self.labels))
        with open(os.path.join(out, 'families.csv'), 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['ring_id', 'family'])
            w.writerows(sorted(self.fam.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--n', type=int, default=5000)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--families', default=','.join(FAMILIES))
    ap.add_argument('--rings-per-family', type=int, default=8)
    ap.add_argument('--style', type=int, default=1, help='id formatting style 1-3, to vary surface features')
    a = ap.parse_args()
    g = Gen(a.seed, a.style)
    fams = [f for f in a.families.split(',') if f]
    k = 0
    for i in range(a.rings_per_family):
        for f in fams:
            k += 1
            g.ring(f, 'R%d' % k)
    ring_rows = g.n
    g.honest(a.n)
    # trim any overshoot from the last honest group so the file has exactly --n rows
    if g.n > a.n:
        g.rows = g.rows[:a.n]
        g.n = a.n
    g.write(a.out)
    print('%d applications, %d ring members in %d rings (%.1f%%)' % (len(g.rows), len(g.labels), k,
                                                                    100 * len(g.labels) / len(g.rows)))
    assert ring_rows == len(g.labels)


if __name__ == '__main__':
    main()
