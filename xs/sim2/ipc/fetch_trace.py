"""Count S1 predictions and FTQ redirects from a fetch_probe emulator log."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys

from compare import BASE, port_events, pyrope
from prepare import source


def predictions(log, length):
    previous = 0
    entry = False
    for row in re.findall(r'FETCH (\d+) ([0-9a-f ]+)', log):
        cycle = int(row[0])
        if cycle <= previous:
            raise ValueError(f'non-monotonic fetch edges at {cycle}')
        previous = cycle
        fire, start, pos, taken, kind, action, target, usable, stack, ahead, redirect, restart = (
            int(field, 16) for field in row[1].split())
        # Both PCs and targets in the RTL omit the low zero. The branch
        # position names its final halfword relative to a 32-byte boundary.
        start *= 2
        if redirect and BASE <= 2*restart < BASE + length:
            yield 'redirect'
        if not fire or not BASE <= start < BASE + length:
            continue
        entry |= start == BASE
        if not taken:
            continue
        end = (start & ~31) + 2*pos
        if not start <= end < BASE + length:
            continue
        yield 'taken'
        if action == 1:
            yield 'return'
            if usable:
                if target != stack:
                    raise ValueError(f'wrong S1 return selection at edge {cycle}')
                yield 'micro'
        if ahead:
            yield 'ahead'
    if not entry:
        raise ValueError('no S1 transfer at the guest entry point')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('programs', nargs='+')
    args = parser.parse_args()
    run = (args.work / 'run').read_text()
    out = csv.writer(sys.stdout, lineterminator='\n')
    keys = ('taken', 'ahead', 'return', 'micro', 'redirect')
    signals = ('btbHit', 'microRas', 'rasReturn', 'fetchRedirect', 'flush',
               'aheadTaken', 'mainHit', 'tageHit', 's2Override', 'trainConflict')
    out.writerow(['program', *('xs_'+key for key in keys), *('port_'+key for key in signals)])
    for name in args.programs:
        log = (args.work / f'{name}.log').read_text(errors='replace')
        xs = Counter(predictions(log, len(bytes.fromhex(source(name).read_text()))))
        _, events, _ = pyrope(run, name)
        port = Counter(event for _, event in port_events(events))
        out.writerow([name, *(xs[k] for k in keys), *(port[k] for k in signals)])


if __name__ == '__main__':
    main()
