"""Pair the probe's S2 decisions with the next edge's S3 replay causes."""
import argparse
import csv
from pathlib import Path
import re
import sys


def decisions(text):
    pending = {}
    seen = 0
    for match in re.finditer(r'FORWARD([23]) (\d+) (\d+) ([0-9a-f ]+)', text):
        stage, cycle, lane, fields = match.groups()
        cycle, lane = int(cycle), int(lane)
        addr, need, *values = (int(x, 16) for x in fields.split())
        if stage == '2':
            sq, sb, mshr, grant, full, cache, invalid_data, invalid_forward, mismatch = values
            pending[cycle+1, lane] = (addr, need, sq, sb, mshr, grant, full, cache, invalid_data, invalid_forward, mismatch)
        else:
            miss, nuke, replay = values
            s2 = pending.pop((cycle, lane), None)
            if not s2 or s2[:2] != (addr, need):
                raise ValueError(f'unmatched S3 at {cycle} lane {lane}')
            seen += 1
            yield [cycle-1, lane, hex(addr), *(f'{x:04x}' for x in s2[1:5]), *s2[5:], miss, nuke, replay]
    if pending or not seen:
        raise ValueError(f'incomplete probe stream, {seen} pairs, {len(pending)} unmatched S2 samples')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 's2_edge', 'pipe', 'address', 'request', 'sq', 'buffer', 'mshr', 'grant', 'full',
                  'need_cache', 'invalid_data', 'invalid_forward', 'mismatch', 'cache_miss', 'nuke', 'replay'])
    for log in args.logs:
        for row in decisions(log.read_text(errors='replace')):
            out.writerow([log.stem, *row])


if __name__ == '__main__':
    main()
