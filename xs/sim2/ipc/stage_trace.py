"""Measure the first activity at each stage after branch recovery."""
import argparse
import csv
from pathlib import Path
import sys

from compare import BASE
from prepare import REGULAR
from stage_probe import FIELDS

STAGES = ('predict', 'ic0', 'ic1', 'ic2', 'ifu', 'decode', 'rename', 'dispatch')


def stock(lines, end):
    for line in lines:
        if not line.startswith('STAGE '):
            continue
        _, timestamp, *values = line.split()
        sample = dict(zip(FIELDS, (int(v, 16) for v in values), strict=True))
        cycle = int(timestamp)
        if sample['redirect'] and BASE < 2 * sample['target'] < end:
            yield cycle, 'flush'
        for name in STAGES:
            flag = {'predict': 's1', 'decode': 'lanes', 'dispatch': 'rob'}.get(name, name)
            if sample[flag]:
                yield cycle, name


def windows(events):
    """Ignore same-edge younger work and stop at the next recovery."""
    result = []
    last = None
    for cycle, name in events:
        if name == 'flush':
            last = cycle
            result.append({})
        elif last is not None and cycle > last and name in STAGES:
            result[-1].setdefault(name, cycle - last)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='check.sh output from a stage_probe emulator')
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'redirect', 'design', *STAGES])
    for name in REGULAR:
        with (args.work / f'{name}.csv').open() as src:
            commits = list(csv.DictReader(src))
        end = max(int(row['pc'], 16) for row in commits) + 4
        with (args.work / f'{name}.log').open() as src:
            ref = windows(stock(src, end))
        with (args.work / f'{name}.events.csv').open() as src:
            port = windows((int(row['cycle']), row['event']) for row in csv.DictReader(src)
                           if row['design'] == 'port' and int(row['cycle']) <= int(commits[-1]['port_cycle']))
        # Exit redirects after the last retirement of copy have no next
        # guest commit. Compare only the initial taken loop-back redirects.
        if len(ref) < 2 or len(port) < 2:
            raise ValueError(f'{name} has fewer than two loop-back redirects')
        for i in range(2):
            for design, records in [('xs', ref), ('port', port)]:
                out.writerow([name, i+1, design, *(records[i][key] for key in STAGES)])


if __name__ == '__main__':
    main()
