"""Check ordered retired PCs and traps before comparing per-program IPC."""
import argparse
from itertools import zip_longest
from math import isfinite
from pathlib import Path


def load(path):
    programs = {}
    passed = set()
    for line in path.read_text().splitlines():
        if line.startswith(('ERROR:', 'FATAL:')):
            raise ValueError(line)
        if line.startswith('PASS '):
            passed.add(line[5:])
        if not line.startswith('TRACE,'):
            continue
        _, name, cycle, count, packed, issued, trap, cause = line.split(',')
        rows = programs.setdefault(name, [])
        pcs = tuple(int(pc, 16) for pc in packed.split('|')) if packed else ()
        if len(rows) != int(cycle) or len(pcs) != int(count) or trap not in ('0', '1'):
            raise ValueError(f'{path} malformed row {line}')
        if name in passed or (rows and rows[-1][1] == 3):
            raise ValueError(f'{name} continued after termination')
        rows.append((pcs, int(cause, 16) if trap == '1' else None, int(issued, 16).bit_count()))
    if not programs or passed != programs.keys():
        raise ValueError(f'{path} requires a passing signature for each trace')
    for name, rows in programs.items():
        if rows[-1][1] != 3 or not any(pcs for pcs, _, _ in rows):
            raise ValueError(f'{name} incomplete run')
    return programs


def events(rows):
    for pcs, cause, _ in rows:
        for pc in pcs:
            yield 'retire', hex(pc)
        if cause is not None:
            yield 'trap', cause


def compare(reference, candidate, limit=None, exact=False):
    if reference.keys() != candidate.keys():
        raise ValueError(f'program mismatch {reference.keys() ^ candidate.keys()}')
    for name, before in reference.items():
        for index, (a, b) in enumerate(zip_longest(events(before), events(candidate[name]))):
            if a != b:
                raise ValueError(f'{name} event {index} differs, expected {a}, observed {b}')
    print('program,retired,ref_cycles,cycles,ref_ipc,ipc,delta_pct,first_timing_diff,peak_issue,peak_retire')
    passed = True
    for name, before in reference.items():
        after = candidate[name]
        first = next((i for i, (a, b) in enumerate(zip_longest(before, after))
                      if a is None or b is None or a[:2] != b[:2]), None)
        retired = sum(len(pcs) for pcs, _, _ in after)
        delta = 100 * (len(before) - len(after)) / len(after)
        print(name, retired, len(before), len(after), f'{retired/len(before):.6f}',
              f'{retired/len(after):.6f}', f'{delta:+.4f}', '' if first is None else first,
              max(row[2] for row in after), max(len(row[0]) for row in after), sep=',')
        if (exact and first is not None) or (limit is not None and abs(delta) > limit):
            passed = False
    return passed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--exact', action='store_true', help='require identical retirement and trap cycles')
    parser.add_argument('--max-delta-pct', type=float, help='bound absolute relative IPC change for every program')
    args = parser.parse_args()
    limit = args.max_delta_pct
    if limit is not None and (not isfinite(limit) or limit < 0):
        parser.error('expected a finite nonnegative percentage')
    try:
        if not compare(load(args.reference), load(args.candidate), limit, args.exact):
            raise SystemExit('retirement timing outside requested limits')
    except ValueError as error:
        raise SystemExit(str(error)) from error
