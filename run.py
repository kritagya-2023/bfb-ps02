#!/usr/bin/env python3
"""PS-02 One Person, Many Phones: score each application and group rings.

    python run.py --input applications.csv --output scores.csv

Reads only --input, writes only --output, no network, standard library only, deterministic.
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detector.core import detect  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--explain', help='optional: also write reasons per application to this CSV (for the ring view)')
    a = ap.parse_args()
    with open(a.input, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    res = detect(rows)
    with open(a.output, 'w', newline='', encoding='utf-8') as out:
        w = csv.writer(out)
        w.writerow(['application_id', 'fraud_score', 'ring_id'])
        for r, (s, ring, _) in zip(rows, res):
            w.writerow([r['application_id'], '%.6f' % s, ring])
    if a.explain:
        with open(a.explain, 'w', newline='', encoding='utf-8') as out:
            w = csv.writer(out)
            w.writerow(['application_id', 'fraud_score', 'ring_id', 'reasons'])
            for r, (s, ring, why) in zip(rows, res):
                w.writerow([r['application_id'], '%.6f' % s, ring, why])


if __name__ == '__main__':
    main()
