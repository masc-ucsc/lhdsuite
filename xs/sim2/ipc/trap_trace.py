"""Check the M/VS trap sequence including all retirements before the final breakpoint."""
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


NESTED = [(0x118, 'VS illegal to VS', 2), (0x11c, 'VS ecall to HS', 10), (0x120, 'VS ebreak to M', 3)]


IRQ = [(0x1c, 'SSIP to M', (1 << 63) | 1), (0x38, 'breakpoint', 3)]
PAGES = [(0x1a0, 'locked PMP', 5), (0x1a4, 'missing A', 13), (0x1a8, 'missing D', 15), (0x1ac, 'breakpoint', 3)]


def reference(trace, image, probes=PROBES):
    traps, reads, history = [], [], []
    start = 0x40000000 if probes is PAGES or probes is NESTED else BASE
    if probes is PAGES:
        # The boot code writes ADDI across the page boundary and JALR
        # into the noncontiguous second page before executing fence.i.
        image = image.ljust(4094, b'\0') + bytes.fromhex('13 05 a0 02 67 80 00 00')
    for line in trace.splitlines():
        op, cycle, *fields = line.split()
        if op == 'TRAP':
            pc, cause, interrupt = map(int, fields)
            if interrupt and probes is IRQ:
                cause = (1 << 63) | interrupt
            elif interrupt:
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
                # The VS loop runs at 1 GiB, its handlers at 2 GiB.
                physical = BASE + pc - start if start <= pc < start + len(image) else pc
                opcode, size = instruction(image, physical)
                if size != 4 or compressed or (i == 0 and opcode != bits):
                    raise ValueError(f'Instruction mismatch at {pc:#x}')
                history.append((pc, None))
                if probes is PROBES and pc == BASE + 0x20:
                    reads.append((int(cycle), pc, None))
                pc += size
    actual = sorted(traps + reads, key=lambda x: x[0])
    if [(pc, cause) for _, pc, cause in actual] != [(start + off, cause) for off, _, cause in probes]:
        raise ValueError(f'Unexpected stock privilege sequence {actual}')
    return actual, history


def check(work, name):
    probes = {'privilege': PROBES, 'nestedvm': NESTED, 'pages': PAGES, 'softirq': IRQ}[name]
    image = bytes.fromhex(source(name).read_text())
    if (work / f'{name}.bin').read_bytes() != image:
        raise ValueError('Wrong privilege image')
    trace = (work / f'{name}.txt').read_text()
    check_reference((work / f'{name}.log').read_text(), trace)
    stock, history = reference(trace, image, probes)
    run = (work / 'run').read_text()
    if f'PASS Monitor.{name}\n' not in run or 'lhd sim pyrope: pass' not in run:
        raise ValueError('Missing LiveHD completion')
    run = run.split(f"PASS Monitor.{name}\n", 1)[0].rsplit("PASS Monitor.", 1)[-1]
    observed = []
    events = {}
    for op, cycle, pc, value in re.findall(r'puts:(COMMIT|FAULT) (\d+) (\d+)(?: (\d+))?', run):
        cause = int(value) if op == 'FAULT' else None
        observed.append((int(pc), cause))
        events[int(pc),cause] = (int(cycle), cause if cause is not None else 'retired')
    # Compare all intervening handler instructions and returns. Ignore
    # the final stock handler spin after the VS breakpoint.
    prefix = history[:history.index((stock[-1][1], 3)) + 1]
    if observed != prefix:
        raise ValueError(f'Wrong retirement/trap history, expected {prefix}, got {observed}')
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['probe', 'pc', 'xs_cycle', 'xs_result', 'port_cycle', 'port_result'])
    for (_, label, _), (cycle, pc, cause) in zip(probes, stock):
        result = events[pc,cause]
        out.writerow([label, hex(pc), cycle, cause if cause is not None else 'retired', *result])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('name', choices=['privilege', 'nestedvm', 'pages', 'softirq'], nargs='?', default='privilege')
    args = parser.parse_args()
    check(args.work, args.name)
