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

Profile "foreign" (--profile foreign) changes the assumptions on purpose, to test whether a detector tuned on the
default profile generalises (Task 3). Honest population:
  * branches drawn from a small pool of 40 IFSCs (Zipf-weighted), so unrelated people often share a branch
  * second-hand phones: one device id used by two unrelated people 30-80 days apart
  * one person with two payout accounts (e.g. Jan Dhan + salary account), weeks apart
  * SIM churn: one person, one phone, three SIMs over the window
  * continuous loan amounts, South-Indian initial-first names ("K. Ramesh") and swapped name order
Attack families (foreign profile only):
  mule_slow          8-16 people paying into 3-4 mule accounts at different branches, over 2-5 days
  device_rotation    a pool of 3-5 phones used at random by unrelated names, fresh SIM and account each, over a week
  sim_recycler       2 SIMs reused by 6-10 identities, each on a new phone, over 3 days
  org_sample_style   the two patterns in the organisers' sample: one payout account with a different IFSC on every
                     row, or one phone with fresh SIMs and spelling/DOB variants of one name
  big_ring           20-40 members drawing at random from pools of 6 phones, 10 SIMs and 5 accounts, over 10 days

Opt-in family for either profile (Task 9; never part of a profile's default list, so default outputs do not change):
  household_cells    a ring split into 2-4 cells that each look like a household (3-4 people, one phone, one surname,
                     one pin, own SIMs and accounts, applying within about a day). Coordination between cells varies
                     per ring: one amount, near-equal amounts, or unrelated amounts; cells start within 1, 1.5 or 4
                     days of each other. Requesting it also adds honest look-alikes to the honest population:
                     families of 3-4 applying together from one phone within two days, with their own amounts.

Opt-in families designed after the detector freeze (commit 73a9190), each from a publicly reported Indian pattern:
  id_pack_mules      forged identity packs on freshly reset phones: fresh device and SIM on every application, small
                     loans, payouts rotated over 3-4 rented mule accounts, spread over 2-4 weeks
  kyc_rental_agent   a local recruiter applies for 6-10 villagers of one district from 1-2 phones over 4-12 days; own
                     SIMs and accounts (mostly at one nearby branch), the same starter amount
  sim_swap_takeover  a crew takes over 4-7 existing borrowers' numbers and re-applies in their names from 1-2 phones
                     into 1-3 mule accounts within 3-10 days; each victim's own earlier application is honest

Usage:
  python gen/generate.py --out testcases --seed 7 --rings-per-family 5 \
      --add-families id_pack_mules,kyc_rental_agent,sim_swap_takeover          # our submitted test set
  python gen/generate.py --out /tmp/d7 --seed 7                                 # our test set until 14 Dec
  python gen/generate.py --out /tmp/d --seed 11 --families payout_mule,device_farm --style 2
  python gen/generate.py --out /tmp/f --seed 101 --profile foreign
  python gen/generate.py --out /tmp/h --seed 11 --add-families household_cells   # default families + household_cells
"""
import argparse
import csv
import datetime as dt
import hashlib
import os
import random

FAMILIES = ['payout_mule', 'device_farm', 'daisy_chain', 'identity_reuse', 'sleeper_branch']
FOREIGN_FAMILIES = ['mule_slow', 'device_rotation', 'sim_recycler', 'org_sample_style', 'big_ring']
EXTRA_FAMILIES = ['household_cells']      # opt-in, either profile
# opt-in, either profile; designed after the detector was frozen (commit 73a9190), from public fraud reports
POST_FREEZE_FAMILIES = ['id_pack_mules', 'kyc_rental_agent', 'sim_swap_takeover']
HOUSEHOLD_LOOKALIKE_RATE = 0.008          # share of honest groups that are a household applying together (opt-in)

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
    def __init__(self, seed, style, profile='default', lookalikes=False):
        self.r = random.Random(seed)
        self.style = style
        self.profile = profile
        self.lookalikes = lookalikes      # honest households applying together (only with household_cells)
        if profile == 'foreign':
            # a small, fixed pool of branches; rank k drawn with weight 1/(k+1) (Zipf-like)
            self.branches = ['%s0%06d' % (self.r.choice(BANKS), self.r.randint(1000, 999999)) for _ in range(40)]
            self.branch_w = [1.0 / (k + 1) for k in range(40)]
        self.n = 0
        self.victim_rows = 0              # honest rows written by a ring generator (sim_swap_takeover's victims)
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
        if self.profile == 'foreign' and bank is None:
            return self.r.choices(self.branches, self.branch_w)[0]
        return (bank or self.r.choice(BANKS)) + '0' + '%06d' % self.r.randint(1000, 999999)

    def name(self, last=None):
        if self.profile == 'foreign':
            f, l = self.r.choice(FIRST), last or self.r.choice(LAST)
            k = self.r.random()
            if k < 0.2:
                return '%s. %s' % (l[0], f)          # South-Indian initial-first style
            if k < 0.3:
                return '%s %s' % (l, f)              # surname first
            return '%s %s' % (f, l)
        return '%s %s' % (self.r.choice(FIRST), last or self.r.choice(LAST))

    def dob(self, lo=1966, hi=2006):
        return dt.date(self.r.randint(lo, hi), self.r.randint(1, 12), self.r.randint(1, 28))

    def amount(self):
        if self.profile == 'foreign':
            return int(min(50000, max(1000, round(self.r.lognormvariate(8.8, 0.8), -2))))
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
    def household_lookalike(self):
        """honest family of 3-4 on one phone applying together within two days, each with their own amount"""
        r = self.r
        last, pre = r.choice(LAST), r.choice(PIN_PREFIX)
        dev, pin = self.device(), self.pin(pre)
        t0 = self.ts(r.uniform(0, DAYS - 2))
        for _ in range(r.randint(3, 4)):
            p = self.person(last, pre)
            p['dev'], p['pin'], p['ch'] = dev, pin, 'android'
            self.apply(p, t0 + dt.timedelta(hours=r.uniform(0, 48)))

    def honest(self, target):
        while self.n < target:
            if self.lookalikes and self.r.random() < HOUSEHOLD_LOOKALIKE_RATE:
                self.household_lookalike()
                continue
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

    def honest_foreign(self, target):
        r = self.r
        while self.n < target:
            if self.lookalikes and r.random() < HOUSEHOLD_LOOKALIKE_RATE:
                self.household_lookalike()
                continue
            k = r.random()
            if k < 0.08:      # second-hand phone: two unrelated people, one device id, 30-80 days apart
                a, b = self.person(), self.person()
                b['dev'] = a['dev']
                d0 = r.uniform(0, DAYS - 80)
                self.apply(a, self.ts(d0))
                self.apply(b, self.ts(d0 + r.uniform(30, 80)))
            elif k < 0.14:    # one person, two payout accounts, weeks apart
                p = self.person()
                d0 = r.uniform(0, DAYS - 40)
                self.apply(p, self.ts(d0))
                p['acc'], p['ifsc'] = self.acct(), self.ifsc()
                self.apply(p, self.ts(d0 + r.uniform(14, 40)))
            elif k < 0.19:    # SIM churn: one phone, three SIMs
                p = self.person()
                d0 = r.uniform(0, DAYS - 60)
                for j in range(3):
                    p['sim'] = self.sim()
                    self.apply(p, self.ts(d0 + j * r.uniform(15, 29)))
            elif k < 0.24:    # repeat borrower
                p = self.person()
                d0 = r.uniform(0, 40)
                for j in range(r.randint(2, 3)):
                    self.apply(p, self.ts(min(DAYS, d0 + j * r.uniform(15, 25))))
            elif k < 0.27:    # family on one phone
                last, pre = r.choice(LAST), r.choice(PIN_PREFIX)
                dev, pin = self.device(), self.pin(pre)
                for _ in range(r.randint(2, 3)):
                    p = self.person(last, pre)
                    p['dev'], p['pin'] = dev, pin
                    self.apply(p)
            elif k < 0.275:   # Common Service Centre web terminal
                dev, pre = self.device(), r.choice(PIN_PREFIX)
                for _ in range(r.randint(8, 30)):
                    p = self.person(pin_prefix=pre)
                    p['dev'], p['ch'] = dev, 'web'
                    self.apply(p)
            else:
                self.apply(self.person())

    def ring_foreign(self, family, rid):
        r = self.r
        day = r.uniform(3, DAYS - 15)
        t0 = self.ts(day)
        if family == 'mule_slow':
            accs = [(self.acct(), self.ifsc()) for _ in range(r.randint(3, 4))]
            hours = r.uniform(48, 120)
            m = r.randint(8, 16)
            for i in range(m):
                p = self.person()
                acc, ifsc = accs[i % len(accs)]
                self.add(t0 + dt.timedelta(hours=hours * i / m), p['name'], p['dob'], p['pin'], p['dev'], p['sim'],
                         acc, ifsc, self.amount(), p['ch'], rid, family)
        elif family == 'device_rotation':
            devs = [self.device() for _ in range(r.randint(3, 5))]
            for i in range(r.randint(8, 14)):
                p = self.person()
                self.add(t0 + dt.timedelta(hours=r.uniform(0, 168)), p['name'], p['dob'], p['pin'], r.choice(devs),
                         p['sim'], p['acc'], p['ifsc'], self.amount(), 'android', rid, family)
        elif family == 'sim_recycler':
            sims = [self.sim() for _ in range(2)]
            for i in range(r.randint(6, 10)):
                p = self.person()
                self.add(t0 + dt.timedelta(hours=r.uniform(0, 72)), p['name'], p['dob'], p['pin'], p['dev'],
                         sims[i % 2], p['acc'], p['ifsc'], self.amount(), p['ch'], rid, family)
        elif family == 'org_sample_style':
            if r.random() < 0.5:   # one payout account, a different IFSC on every row, 37 minutes apart
                acc = self.acct()
                for i in range(5):
                    p = self.person()
                    self.add(t0 + dt.timedelta(minutes=37 * i), p['name'], p['dob'], p['pin'], p['dev'], p['sim'],
                             acc, self.ifsc(), self.amount(), p['ch'], rid, family)
            else:                  # one phone, fresh SIMs, spelling and DOB variants of one name, 2 hours apart
                dev = self.device()
                f, l = r.choice(FIRST), r.choice(LAST)
                dob = self.dob()
                forms = ['%s %s' % (f, l), '%s %sa' % (f, l), '%s. %s' % (f[0], l), '%s %s' % (f, l[0]),
                         '%s %s' % (f[0] + f[2:], l)]
                for i, nm in enumerate(forms):
                    d2 = dob + dt.timedelta(days=i % 2)
                    self.add(t0 + dt.timedelta(hours=2 * i), nm, d2, self.pin(), dev, self.sim(), self.acct(),
                             self.ifsc(), self.amount(), r.choice(['android', 'web']), rid, family)
        elif family == 'big_ring':
            devs = [self.device() for _ in range(6)]
            sims = [self.sim() for _ in range(10)]
            accs = [(self.acct(), self.ifsc()) for _ in range(5)]
            for i in range(r.randint(20, 40)):
                p = self.person()
                acc, ifsc = r.choice(accs)
                self.add(t0 + dt.timedelta(hours=r.uniform(0, 240)), p['name'], p['dob'], p['pin'], r.choice(devs),
                         r.choice(sims), acc, ifsc, self.amount(), p['ch'], rid, family)
        else:
            raise ValueError('unknown foreign family %r' % family)

    def ring_household_cells(self, family, rid):
        r = self.r
        t0 = self.ts(r.uniform(3, DAYS - 10))
        coord = r.choice(['same', 'same', 'near', 'near', 'free'])
        spread_h = r.choice([24, 24, 36, 96])        # how far apart the cells start
        base = self.amount()

        def amount():
            if coord == 'same':
                return base
            if coord == 'free':
                return self.amount()
            if self.profile == 'foreign':            # near-equal: +-15 %, rounded like the honest amounts
                return int(min(50000, max(1000, round(base * r.uniform(0.85, 1.15), -2))))
            i = AMOUNTS.index(base)                  # near-equal on a tiered menu: this tier or the next one up
            return AMOUNTS[min(i + r.choice([0, 0, 1]), len(AMOUNTS) - 1)]
        for _ in range(r.randint(2, 4)):
            last, pre = r.choice(LAST), r.choice(PIN_PREFIX)
            dev, pin = self.device(), self.pin(pre)
            start = t0 + dt.timedelta(hours=r.uniform(0, spread_h))
            for _ in range(r.randint(3, 4)):
                p = self.person(last, pre)
                self.add(start + dt.timedelta(hours=r.uniform(0, 30)), p['name'], p['dob'], pin, dev, p['sim'],
                         p['acc'], p['ifsc'], amount(), 'android', rid, family)

    # ---------- attack families
    def ring_post_freeze(self, family, rid):
        """Three families designed after the detector freeze, each from a publicly reported Indian fraud pattern
        (sources in the assumptions document). None was seen while the detector was built or tuned."""
        r = self.r
        if family == 'id_pack_mules':
            # forged identity packs loaded onto freshly reset phones (fresh device and SIM every time), small loans,
            # payouts rotated over 3-4 rented mule accounts, spread over 2-4 weeks
            accs = [(self.acct(), self.ifsc()) for _ in range(r.randint(3, 4))]
            m, span = r.randint(7, 12), r.uniform(14, 28)
            t0 = self.ts(r.uniform(2, DAYS - span - 1))
            for i in range(m):
                p = self.person()
                acc, ifsc = accs[i % len(accs)]
                t = t0 + dt.timedelta(days=span * i / m + r.uniform(0, 1))
                self.add(t, p['name'], p['dob'], p['pin'], self.device(), self.sim(), acc, ifsc,
                         r.choice([5000, 8000, 10000, 12000, 15000, 20000]), 'android', rid, family)
        elif family == 'kyc_rental_agent':
            # a local recruiter applies for 6-10 villagers of one district from their own 1-2 phones over 4-12 days;
            # each villager keeps their own SIM (for the OTP) and account, mostly at one nearby branch or BC point,
            # and every new-to-credit applicant asks for the same starter amount
            pre = r.choice(PIN_PREFIX)
            devs = [self.device() for _ in range(r.choice([1, 1, 2]))]
            branch = self.ifsc(r.choice(['SBIN', 'AIRP', 'IPOS', 'FINO', 'BKID']))
            base = r.choice([3000, 5000, 5000, 10000])
            span = r.uniform(4, 12)
            t0 = self.ts(r.uniform(2, DAYS - span - 1))
            for i in range(r.randint(6, 10)):
                p = self.person(pin_prefix=pre)
                ifsc = branch if r.random() < 0.7 else p['ifsc']
                amt = base if r.random() < 0.8 else self.amount()
                self.add(t0 + dt.timedelta(days=r.uniform(0, span)), p['name'], p['dob'], p['pin'], r.choice(devs),
                         p['sim'], p['acc'], ifsc, amt, 'android', rid, family)
        elif family == 'sim_swap_takeover':
            # a crew takes over 4-7 existing borrowers' mobile numbers by SIM swap and re-applies in their names
            # from the crew's 1-2 phones into 1-3 mule accounts within 3-10 days. Each victim's own earlier
            # application (own phone and account, same number) is honest and unlabelled.
            devs = [self.device() for _ in range(r.choice([1, 2]))]
            accs = [(self.acct(), self.ifsc()) for _ in range(r.choice([1, 2, 3]))]
            start, span = r.uniform(30, DAYS - 11), r.uniform(3, 10)
            for _ in range(r.randint(4, 7)):
                p = self.person()
                self.apply(p, self.ts(r.uniform(0, start - 14)))
                self.victim_rows += 1
                acc, ifsc = r.choice(accs)
                self.add(self.ts(start) + dt.timedelta(days=r.uniform(0, span)), p['name'], p['dob'], p['pin'],
                         r.choice(devs), p['sim'], acc, ifsc, r.choice([20000, 25000, 30000, 40000, 50000]),
                         'android', rid, family)
        else:
            raise ValueError('unknown post-freeze family %r' % family)

    def ring(self, family, rid):
        if family in POST_FREEZE_FAMILIES:
            return self.ring_post_freeze(family, rid)
        if family in EXTRA_FAMILIES:
            return self.ring_household_cells(family, rid)
        if family in FOREIGN_FAMILIES:
            return self.ring_foreign(family, rid)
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
    ap.add_argument('--profile', choices=['default', 'foreign'], default='default',
                    help='foreign: different honest population and attack families (generalisation test)')
    ap.add_argument('--families', help='comma-separated attack families (default: all of the profile\'s families)')
    ap.add_argument('--add-families', help='comma-separated families to add to the profile\'s default list, '
                                           'e.g. household_cells')
    ap.add_argument('--rings-per-family', type=int, help='default 8 (default profile) or 5 (foreign profile)')
    ap.add_argument('--style', type=int, default=1, help='id formatting style 1-3, to vary surface features')
    a = ap.parse_args()
    foreign = a.profile == 'foreign'
    fams = [f for f in (a.families or ','.join(FOREIGN_FAMILIES if foreign else FAMILIES)).split(',') if f]
    fams += [f for f in (a.add_families or '').split(',') if f and f not in fams]
    known = FAMILIES + FOREIGN_FAMILIES + EXTRA_FAMILIES + POST_FREEZE_FAMILIES
    unknown = [f for f in fams if f not in known]
    if unknown:
        ap.error('unknown attack famil%s: %s (known: %s)' % ('ies' if len(unknown) > 1 else 'y', ', '.join(unknown),
                                                             ', '.join(known)))
    g = Gen(a.seed, a.style, a.profile, lookalikes='household_cells' in fams)
    rpf = a.rings_per_family or (5 if foreign else 8)
    k = 0
    for i in range(rpf):
        for f in fams:
            k += 1
            g.ring(f, 'R%d' % k)
    ring_rows = g.n
    (g.honest_foreign if foreign else g.honest)(a.n)
    # trim any overshoot from the last honest group so the file has exactly --n rows
    if g.n > a.n:
        g.rows = g.rows[:a.n]
        g.n = a.n
    g.write(a.out)
    print('%d applications, %d ring members in %d rings (%.1f%%)' % (len(g.rows), len(g.labels), k,
                                                                    100 * len(g.labels) / len(g.rows)))
    assert ring_rows == len(g.labels) + g.victim_rows


if __name__ == '__main__':
    main()
