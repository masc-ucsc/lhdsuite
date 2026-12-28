"""Compare every retired PC and the integer image after each stock commit group."""

import argparse
import csv
from pathlib import Path
import re
import sys

import compare


def groups(trace):
    """Keep the DiffTest hardware group boundaries, including fused commits."""
    count = hidden = 0
    previous = None
    writes = set()
    snapshots = []
    cycle = None
    for record in trace.splitlines():
        kind, *args = record.split()
        if kind == 'TRAP':
            break
        if kind == 'WRITE':
            tick, rd = map(int, args)
            if cycle not in (None, tick) or not 0 <= rd < 32:
                raise ValueError('invalid commit metadata')
            cycle = tick
            if rd:
                writes.add(rd)
        elif kind == 'PC':
            tick, pc, _, fused, _, _ = map(int, args)
            if tick != cycle:
                raise ValueError('missing write metadata, run read_trace with --arch')
            if pc >= compare.BASE:
                count += fused + 1
                hidden += fused
        elif kind == 'GPR':
            tick, *values = map(int, args)
            if len(values) != 32 or tick != cycle or values[0]:
                raise ValueError('invalid architectural snapshot')
            if count:
                # Only group heads have wdest. For compressed commits
                # also require every changed GPR, including first writes.
                if previous is not None:
                    writes.update(i for i in range(32) if values[i] != previous[i])
                snapshots.append((tick, count, writes, values, hidden))
            previous, hidden = values, 0
            cycle, count, writes = None, 0, set()
    if count or not snapshots:
        raise ValueError('missing architectural snapshots')
    return snapshots


def check(snapshots, lanes):
    # Boot ROM writes have no Pyrope counterpart. Once the guest writes
    # a register, check its value in every subsequent hardware snapshot.
    expected = {0: 0}
    offset = 0
    observations = 0
    for tick, count, dest, values, hidden in snapshots:
        rows = lanes[offset:offset + count]
        if len(rows) != count:
            raise ValueError('short Pyrope write stream')
        actual = set()
        for _, _, rd, data in rows:
            if rd:
                actual.add(rd)
                expected[rd] = data
        offset += count
        context = f'after #{offset} pc={rows[-1][1]:#x} stock cycle {tick}'
        if not dest <= actual or len(actual - dest) > hidden:
            raise ValueError(f'{context}, integer destinations {sorted(dest)} vs {sorted(actual)}')
        for rd, data in expected.items():
            if data != values[rd]:
                raise ValueError(f'{context}, x{rd} stock {values[rd]:#x} vs Pyrope {data:#x}')
        observations += len(expected) - 1
    if offset != len(lanes):
        raise ValueError('excess Pyrope write stream')
    return observations


def check_images(trace, log, name):
    """Compare final committed FP/vector state for changed registers.

    Stock randomizes its uninitialized physical files. Select a register
    once any part differs from the last boot snapshot, even if later
    writes restore its initial bits. Compare the entire register.
    """
    baseline = None
    guest = False
    changed = set()
    last = None
    for line in trace.splitlines():
        op, *args = line.split()
        if op == 'PC' and int(args[1]) >= compare.BASE:
            guest = True
        elif op == 'STATE':
            tick, *words = map(int, args)
            if len(words) != 96:
                raise ValueError('invalid FP/vector image')
            values = words[:32] + [words[i] | words[i+1] << 64 for i in range(32, 96, 2)]
            if not guest:
                baseline = values
            elif baseline is not None:
                changed.update(i for i in range(64) if baseline[i] != values[i])
                last = tick
        elif op == 'TRAP':
            if last != int(args[0]):
                raise ValueError('missing FP/vector boot or exception snapshot')
            break
    else:
        raise ValueError('missing exception')
    rows = [tuple(map(int, row)) for row in re.findall(
        rf'puts:STATE {re.escape(name)} (\d+) (\d+) (\d+)', log)]
    if [i for i, _, _ in rows] != list(range(32)):
        raise ValueError('missing Pyrope FP/vector snapshot')
    actual = [f for _, f, _ in rows] + [v for _, _, v in rows]
    for i in sorted(changed):
        if values[i] != actual[i]:
            reg = ('f' if i < 32 else 'v') + str(i % 32)
            raise ValueError(f'{reg} stock {values[i]:#x} vs Pyrope {actual[i]:#x} at breakpoint')
    return sum(i < 32 for i in changed), sum(i >= 32 for i in changed)


def analyze(work, name, log):
    # Check the actual image, complete expanded PC stream, exception
    # boundary, NEMU status and memory signature before register data.
    compare.compare(work, name, log)
    pcs, _, _ = compare.pyrope(log, name)
    lanes = [tuple(map(int, row)) for row in re.findall(
        rf'puts:RETIRE {re.escape(name)} (\d+) (\d+) (\d+) (\d+)', log)]
    if [(tick, pc) for tick, pc, _, _ in lanes] != pcs:
        raise ValueError('retirement probes disagree, run prepare.py with --arch')
    trace = (work / f'{name}.txt').read_text()
    snapshots = groups(trace)
    observations = check(snapshots, lanes)
    return name, len(pcs), len(snapshots), observations, *check_images(trace, log, name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work', type=Path)
    p.add_argument('programs', nargs='+')
    args = p.parse_args()
    log = (args.work / 'run').read_text()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['program', 'instructions', 'groups', 'integer_values', 'final_fp', 'final_vector'])
    failed = False
    for name in args.programs:
        try:
            writer.writerow(analyze(args.work, name, log))
        except ValueError as error:
            print(f'{name} failed {error}', file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
