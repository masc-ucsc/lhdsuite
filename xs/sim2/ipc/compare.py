"""Check the architectural window before computing diagnostic retirement rates."""
import argparse
import csv
from itertools import zip_longest
from pathlib import Path
import re
import sys

from prepare import DEFAULT, source

BASE = 0x80000000


def pyrope(log, name):
    if f'PASS Monitor.{name}\n' not in log or 'lhd sim pyrope: pass' not in log:
        raise ValueError('missing Pyrope signature check')
    pcs, events = [], []
    done = False
    trap = None
    for op, t, v in re.findall(rf'puts:(PC|EVENT|BREAK|END) {name} (\d+) (\d+)', log):
        if op == 'PC':
            pcs.append((int(t), int(v)))
        elif op == 'EVENT':
            events.append((int(t), int(v)))
        elif op == 'BREAK':
            trap = int(v)
        else:
            done = int(v) == 3
    if not done or not pcs or trap is None:
        raise ValueError('missing Pyrope breakpoint or retirement stream')
    return pcs, events, trap


def instruction(image, pc):
    off = pc - BASE
    if off < 0 or off >= len(image) or off % 2:
        raise ValueError(f'bad instruction address {pc:#x}')
    size = 4 if image[off] & 3 == 3 else 2
    if off + size > len(image):
        raise ValueError(f'truncated instruction at {pc:#x}')
    return int.from_bytes(image[off:off+size], 'little'), size


def upstream(trace, image, sig, trap):
    pcs, memory = [], {}
    boot = 0
    expected = None
    if trace.splitlines() and trace.splitlines()[-1].startswith('END '):
        expected = int(trace.splitlines()[-1].split()[2])
    for line in trace.splitlines():
        record, *fields = line.split()
        cycle, *args = map(int, fields)
        if record == 'PC':
            pc, bits, fused, compressed, skip = args
            if not pcs and 0x10000000 <= pc < 0x10100000:
                boot += 1 + fused
                continue  # simulated flash before the first guest instruction
            if skip:
                raise ValueError(f'DiffTest skipped {pc:#x}')
            for i in range(1 + fused):
                op, size = instruction(image, pc)
                # DiffTest reports the expanded opcode for a compressed group head.
                if i == 0 and (compressed != (size == 2) or (not compressed and op != bits)):
                    raise ValueError(f'instruction mismatch at {pc:#x}')
                pcs.append((cycle, pc))
                pc += size
        elif record == 'STORE':
            addr, mask, lo, hi = args
            value = lo | hi << 64
            for j in range(16):
                if mask >> j & 1:
                    memory[(addr & ~15) + j] = value >> (8 * j) & 255
        elif record == 'TRAP':
            pc, cause, interrupt = args
            if interrupt or cause != 3 or instruction(image, pc)[0] not in (0x9002, 0x100073):
                raise ValueError(f'exception {cause} interrupt {interrupt} at {pc:#x}')
            if pc != trap:
                raise ValueError(f'breakpoint PC differs, reference {pc:#x}, port {trap:#x}')
            if len(pcs) + boot != expected:
                raise ValueError('expanded PC count differs from DiffTest instrCnt')
            for i, word in enumerate(sig):
                value = 16 if word == 'VLENB' else int(word, 16)
                for j, byte in enumerate(value.to_bytes(8, 'little')):
                    addr = BASE + 1024 + 8 * i + j
                    if memory.get(addr) != byte:
                        raise ValueError(f'wrong or missing signature byte at {addr:#x}')
            return pcs
    last = f'{pcs[-1][1]:#x}' if pcs else 'none'
    raise ValueError(f'no breakpoint after {len(pcs)} guest instructions, last PC {last}')


def compare(work, name, log):
    path = source(name)
    image = bytes.fromhex(path.read_text())
    if image != (work / f'{name}.bin').read_bytes():
        raise ValueError('image changed since preparation')
    port, events, trap = pyrope(log, name)
    ref = upstream((work / f'{name}.txt').read_text(), image,
                   path.with_suffix('.sig').read_text().split(), trap)
    status = (work / f'{name}.log').read_text()
    if 'Difftest enabled' not in status or any(token in status for token in
                                              ('ABORT', 'CRITICAL ERROR', 'BAD TRAP', 'different at pc')):
        raise ValueError('failed reference run or reference model disabled')
    gaps = []
    for i, (a, b) in enumerate(zip_longest(ref, port)):
        if not a or not b or a[1] != b[1]:
            raise ValueError(f'first differing retirement #{i+1}, reference {a}, port {b}')
        if i and (a[0] < ref[i-1][0] or b[0] < port[i-1][0]):
            raise ValueError(f'nonmonotonic clock at retirement #{i+1}')
        gaps.append((a[0] - ref[max(i-1, 0)][0], b[0] - port[max(i-1, 0)][0]))
    if not ref or ref[0][1] != BASE:
        raise ValueError('missing entry instruction')
    with (work / f'{name}.csv').open('w') as out:
        rows = csv.writer(out)
        rows.writerow(['retirement', 'pc', 'xs_cycle', 'port_cycle', 'xs_gap', 'port_gap'])
        for i, (a, b) in enumerate(zip(ref, port)):
            rows.writerow([i+1, hex(a[1]), a[0], b[0], *gaps[i]])
    first = next((i for i, (x, y) in enumerate(gaps) if x != y), None)
    worst = max(range(len(gaps)), key=lambda i: abs(gaps[i][1] - gaps[i][0]))

    def point(i):
        if i is None:
            return '-'
        x, y = gaps[i]
        return f'{i+1}@{ref[i][1]:#x}({x}/{y})'

    a, b = (s[-1][0] - s[0][0] + 1 for s in (ref, port))
    n = len(ref)
    misses = sum(mask >> 1 & 1 for _, mask in events)
    return [name, n, a, b, f'{n/a:.3f}', f'{n/b:.3f}', point(first), point(worst), misses]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work', type=Path)
    p.add_argument('names', nargs='*')
    args = p.parse_args()
    log = (args.work / 'run').read_text()
    rows = csv.writer(sys.stdout, lineterminator='\n')
    rows.writerow(['program', 'retired', 'xs_span', 'port_span', 'xs_ipc', 'port_ipc',
                   'first_gap_xs_port', 'max_gap_delta_xs_port', 'port_dmiss'])
    failed = False
    for name in args.names or DEFAULT:
        try:
            rows.writerow(compare(args.work, name, log))
        except (ValueError, OSError) as exc:
            print(f'{name}: {exc}', file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
