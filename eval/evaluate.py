#!/usr/bin/env python3
"""Score run.py on a labelled dataset with the official metric, broken down per attack family.

    python eval/evaluate.py --data testcases            # uses applications.csv, labels.csv, families.csv if present
"""
import argparse
import csv
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from bfb_checker import recall_at_fpr, score_ps02  # noqa: E402


def read(p):
    with open(p, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def family_table(rings, fams, pred):
    """Per attack family: recall at 2% FPR (the family's members against all honest applications) and ring recall
    (share of the family's rings matched by a predicted ring id at Jaccard >= 0.5)."""
    scores = {r['application_id']: r['fraud_score'] for r in pred}
    positives = set().union(*rings.values())
    negs = {a: s for a, s in scores.items() if a not in positives}
    pc = {}
    for r in pred:
        if r['ring_id']:
            pc.setdefault(r['ring_id'], set()).add(r['application_id'])
    table = []
    for fam in sorted(set(fams.values())):
        fr = [rings[k] for k in rings if fams.get(k) == fam]
        members = set().union(*fr)
        sub = dict(negs)
        sub.update({a: scores[a] for a in members})
        rec = recall_at_fpr(sub, members)
        rr = sum(1 for t in fr if any(len(p & t) / len(p | t) >= 0.5 for p in pc.values())) / len(fr)
        table.append((fam, len(fr), len(members), rec, rr))
    return table


def evaluate(data, quiet=False, entry=None):
    entry = entry or os.path.join(ROOT, 'run.py')
    labels = read(os.path.join(data, 'labels.csv'))
    fam_p = os.path.join(data, 'families.csv')
    fams = {r['ring_id']: r['family'] for r in read(fam_p)} if os.path.exists(fam_p) else {}
    rings = {}
    for l in labels:
        rings.setdefault(l['ring_id'], set()).add(l['application_id'])
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'scores.csv')
        subprocess.run([sys.executable, entry, '--input', os.path.join(data, 'applications.csv'),
                        '--output', out], check=True)
        rows = read(out)
    pred = [{'application_id': r['application_id'], 'fraud_score': float(r['fraud_score']), 'ring_id': r['ring_id']}
            for r in rows]
    total, parts = score_ps02(rings, pred)
    if not quiet:
        print('overall %.1f/100  %s' % (total, '  '.join('%s %.3f' % kv for kv in parts.items())))
    table = family_table(rings, fams, pred)
    if not quiet:
        for row in table:
            print('  %-16s rings %2d  members %3d  recall@2%%FPR %.2f  ring recall %.2f' % row)
    return total, parts, table


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--entry', help='path to the run.py to score (default: this repo\'s run.py)')
    a = ap.parse_args()
    evaluate(a.data, entry=a.entry)
