"""Check the M/VS trap sequence and report the first unsupported instruction."""
import argparse
import csv
from pathlib import Path
import re
import sys

from compare import BASE, check_reference, instruction
from prepare import source

# Offsets in privilege.S, including one successful CSR read between traps.
PROBES = [
    (0x0c, 'illegal', 2), (0x10, 'write mhartid', 2), (0x14, 'M ecall', 11),
    (0x18, 'ld', 5), (0x1c, 'sd', 7), (0x20, 'M read hstatus', None),
    (0x5c, 'hlv.d', 21), (0x60, 'hsv.d', 23), (0xc0, 'VS read hstatus', 22),
    (0xc4, 'VS read mstatus', 2), (0xc8, 'VS read satp', 22),
    (0xcc, 'VS sfence.vma', 22), (0xd0, 'VS sret', 22),
    (0xd4, 'VS ecall', 10), (0xd8, 'VS ebreak', 3),
]


def reference(trace, image):
    traps, reads, history = [], [], []
    for line in trace.splitlines():
        op, cycle, *fields = line.split()
        if op == 'TRAP':
            pc, cause, interrupt = map(int, fields)
            if interrupt:
                raise ValueError(f'Unexpected interrupt at {pc:#x}')
            traps.append((int(cycle), pc, cause))
            history.append((pc, cause))
        elif op == 'PC':
            pc, bits, fused, compressed, skip = map(int, fields)
            if skip:
                raise ValueError(f'DiffTest skipped {pc:#x}')
            if 0x10000000 <= pc < 0x10100000:
                continue
            for i in range(fused + 1):
                opcode, size = instruction(image, pc)
                if size != 4 or compressed or (i == 0 and opcode != bits):
                    raise ValueError(f'Instruction mismatch at {pc:#x}')
                history.append((pc, None))
                if pc == BASE + 0x20:
                    reads.append((int(cycle), pc, None))
                pc += size
    actual = sorted(traps + reads, key=lambda x: x[0])
    if [(pc, cause) for _, pc, cause in actual] != [(BASE + off, cause) for off, _, cause in PROBES]:
        raise ValueError(f'Unexpected stock privilege sequence {actual}')
    return actual, history


def check(work, allow_gap):
    image = bytes.fromhex(source('privilege').read_text())
    if (work / 'privilege.bin').read_bytes() != image:
        raise ValueError('Wrong privilege image')
    trace = (work / 'privilege.txt').read_text()
    check_reference((work / 'privilege.log').read_text(), trace)
    stock, history = reference(trace, image)
    run = (work / 'run').read_text()
    if 'PASS Monitor.privilege\n' not in run or 'lhd sim pyrope: pass' not in run:
        raise ValueError('Missing LiveHD completion')
    observed = []
    events = {}
    for op, cycle, pc, value in re.findall(r'puts:(COMMIT|FAULT) (\d+) (\d+)(?: (\d+))?', run):
        cause = int(value) if op == 'FAULT' else None
        observed.append((int(pc), cause))
        events[int(pc)] = (int(cycle), cause if cause is not None else 'retired')
    # Compare all intervening handler instructions and returns. Ignore
    # the final stock handler spin after the VS breakpoint.
    boundary = history.index((BASE + 0x20, None))
    gap = observed == history[:boundary] + [(BASE + 0x20, 2)]
    prefix = history[:history.index((BASE + 0xd8, 3)) + 1]
    if not gap and observed != prefix:
        raise ValueError(f'Wrong retirement/trap history, expected {prefix}, got {observed}')
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['probe', 'pc', 'xs_cycle', 'xs_result', 'port_cycle', 'port_result'])
    for (_, label, _), (cycle, pc, cause) in zip(PROBES, stock):
        result = events.get(pc, ('', 'unreached'))
        out.writerow([label, hex(pc), cycle, cause if cause is not None else 'retired', *result])
    if gap:
        message = 'WideCore diverges at 0x80000020 (M read hstatus raises cause 2)'
        if not allow_gap:
            raise SystemExit(message)
        print(message, file=sys.stderr)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('--allow-hstatus-gap', action='store_true', help='accept the exact known partial trace')
    args = parser.parse_args()
    check(args.work, args.allow_hstatus_gap)
