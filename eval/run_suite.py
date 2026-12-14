#!/usr/bin/env python3
"""Generate the standard evaluation datasets and score one or more entries on them, per attack family.

    python eval/run_suite.py                                   # this repo's run.py, all suites
    python eval/run_suite.py --suite household                 # only the datasets with household_cells rings
    python eval/run_suite.py --entry before=/tmp/old/run.py --entry after=run.py
    python eval/run_suite.py --suite postfreeze                # families designed after the detector freeze

Suites (seed, generator options):
  default    d7 (our test set until 14 Dec), d11, d23, d42            default profile
  foreign    f101, f202, f303                                          foreign profile (generalisation test)
  household  hd7, hd11, hd23, hd42, hf101, hf202, hf303              the same seeds with --add-families household_cells
  postfreeze p9101-p9104, p9201-p9204 (foreign profile), each with --add-families
             id_pack_mules,kyc_rental_agent,sim_swap_takeover: families designed after the detector was frozen at
             commit 73a9190, so a truly unseen held-out test. Not part of 'all', which stays the 14 datasets the
             task reports compared.
Datasets are written under --work (default: a temporary folder) and reused if already there.
"""
import argparse
import collections
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from evaluate import evaluate  # noqa: E402

GEN = os.path.join(ROOT, 'gen', 'generate.py')
DEFAULT = [('d7', ['--seed', '7']),
           ('d11', ['--seed', '11', '--style', '2', '--rings-per-family', '6']),
           ('d23', ['--seed', '23', '--style', '3', '--rings-per-family', '6']),
           ('d42', ['--seed', '42', '--style', '1', '--rings-per-family', '6'])]
FOREIGN = [('f%d' % s, ['--seed', str(s), '--profile', 'foreign', '--style', str(s % 3 + 1)]) for s in (101, 202, 303)]
HOUSEHOLD = [('h' + n, a + ['--add-families', 'household_cells']) for n, a in DEFAULT + FOREIGN]
POST = 'id_pack_mules,kyc_rental_agent,sim_swap_takeover'
POSTFREEZE = ([('p%d' % s, ['--seed', str(s), '--style', str(s % 3 + 1), '--add-families', POST])
               for s in (9101, 9102, 9103, 9104)] +
              [('p%d' % s, ['--seed', str(s), '--profile', 'foreign', '--style', str(s % 3 + 1),
                            '--add-families', POST]) for s in (9201, 9202, 9203, 9204)])
SUITES = {'default': DEFAULT, 'foreign': FOREIGN, 'household': HOUSEHOLD, 'postfreeze': POSTFREEZE}
ALL = ['default', 'foreign', 'household']


def build(work, name, args):
    out = os.path.join(work, name)
    if not os.path.exists(os.path.join(out, 'families.csv')):
        subprocess.run([sys.executable, GEN, '--out', out] + args, check=True, capture_output=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--suite', default='all', choices=['all'] + list(SUITES))
    ap.add_argument('--entry', action='append', help='label=path/to/run.py (repeatable; default: this repo)')
    ap.add_argument('--work', help='folder for the generated datasets (default: temporary)')
    a = ap.parse_args()
    entries = [e.split('=', 1) for e in a.entry] if a.entry else [['repo', os.path.join(ROOT, 'run.py')]]
    datasets = [d for s in (ALL if a.suite == 'all' else [a.suite]) for d in SUITES[s]]
    tmp = None if a.work else tempfile.TemporaryDirectory()
    work = a.work or tmp.name
    fam_rows = collections.defaultdict(lambda: collections.defaultdict(list))
    print('%-7s %-8s %6s %8s %7s %7s' % ('data', 'entry', 'total', 'recall', 'ring P', 'ring R'))
    for name, args in datasets:
        d = build(work, name, args)
        for label, path in entries:
            total, parts, table = evaluate(d, quiet=True, entry=path)
            print('%-7s %-8s %6.1f %8.3f %7.3f %7.3f' % (name, label, total, parts['recall_at_2pct_fpr'],
                                                         parts['ring_precision'], parts['ring_recall']), flush=True)
            for fam, nr, nm, rec, rr in table:
                fam_rows[fam][label].append((nr, nm, rec, rr))
    print('\nper attack family, pooled over the datasets that contain it: rings / app recall@2%FPR / ring recall')
    for fam in sorted(fam_rows):
        cells = []
        for label, _ in entries:
            L = fam_rows[fam][label]
            rings = sum(x[0] for x in L)
            rec = sum(x[1] * x[2] for x in L) / sum(x[1] for x in L)
            rr = sum(x[0] * x[3] for x in L) / rings
            cells.append('%s %3d %.2f %.2f' % (label, rings, rec, rr))
        print('  %-17s %s' % (fam, ' | '.join(cells)))
    if tmp:
        tmp.cleanup()


if __name__ == '__main__':
    main()
