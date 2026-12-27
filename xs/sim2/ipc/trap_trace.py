"""Check the M/VS trap sequence including all retirements before the final breakpoint."""
import argparse
import csv
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from compare import BASE, check_reference, instruction, port_events, reference_events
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
            history.append((int(cycle), pc, cause, None))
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
                history.append((int(cycle), pc, None, opcode))
                if probes is PROBES and pc == BASE + 0x20:
                    reads.append((int(cycle), pc, None))
                pc += size
    actual = sorted(traps + reads, key=lambda x: x[0])
    if [(pc, cause) for _, pc, cause in actual] != [(start + off, cause) for off, _, cause in probes]:
        raise ValueError(f'Unexpected stock privilege sequence {actual}')
    return actual, history


def disassemble(words, tool):
    # Decode one word at a time so illegal words cannot misalign later rows.
    result = {None: ''}
    for word in set(words) - {None}:
        line = ' '.join(hex(b) for b in word.to_bytes(4, 'little'))
        proc = subprocess.run([tool, '--disassemble', '--triple=riscv64', '--mattr=+h,+zicsr,+v'],
                              input=line + chr(10), capture_output=True, text=True, check=True)
        result[word] = ' '.join(proc.stdout.replace('.text', '').split()) or hex(word)
    return result


def intervals(cycles, events):
    # Assign a cycle to its first retirement, even for fused instructions.
    counts = Counter()
    pos = 0
    for cycle, label in events:
        while pos < len(cycles) and cycles[pos] < cycle:
            pos += 1
        if pos == len(cycles):
            break
        counts[pos, label] += 1
    groups = [[] for _ in cycles]
    for (i, label), n in counts.items():
        groups[i].append(f'{label}*{n}' if n > 1 else label)
    return ['|'.join(g) for g in groups]


def timing(stock, port, xs_events, prp_events, tool=None):
    if [(pc, cause) for _, pc, cause, _ in stock] != [(pc, cause) for _, pc, cause in port]:
        raise ValueError('Mismatched retirement or trap history')
    xs = [row[0] for row in stock]
    prp = [row[0] for row in port]
    if not xs or xs != sorted(xs) or prp != sorted(prp):
        raise ValueError('Missing or nonmonotonic cycles')
    left = intervals(xs, xs_events)
    right = intervals(prp, prp_events)
    decoded = disassemble((row[3] for row in stock), tool) if tool else {}
    yield ['ordinal', 'pc', 'event', 'opcode', 'instruction', 'xs_cycle', 'port_cycle',
           'xs_gap', 'port_gap', 'gap_delta', 'drift', 'xs_events', 'port_events']
    for i, (cycle, pc, cause, word) in enumerate(stock):
        a = cycle - xs[i-1] if i else 0
        b = prp[i] - prp[i-1] if i else 0
        yield [i+1, hex(pc), 'commit' if cause is None else f'trap {cause}',
               hex(word) if word is not None else '', decoded.get(word, ''), cycle, prp[i],
               a, b, b-a, (prp[i]-prp[0])-(cycle-xs[0]), left[i], right[i]]


def check(work, name, timeline=None, tool=None):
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
        observed.append((int(cycle), int(pc), cause))
        events[int(pc),cause] = (int(cycle), cause if cause is not None else 'retired')
    # Compare all intervening handler instructions and returns. Ignore
    # the final stock handler spin after the VS breakpoint.
    end = next(i for i, (_, pc, cause, _) in enumerate(history) if (pc, cause) == (stock[-1][1], 3))
    flags = [(int(t), int(v)) for t, v in re.findall(r'puts:EVENT (\d+) (\d+)', run)]
    rows = list(timing(history[:end+1], observed, reference_events(trace), port_events(flags), tool))
    if timeline:
        with timeline.open('w', newline='') as dst:
            csv.writer(dst, lineterminator='\n').writerows(rows)
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['probe', 'pc', 'xs_cycle', 'xs_result', 'port_cycle', 'port_result'])
    for (_, label, _), (cycle, pc, cause) in zip(probes, stock):
        result = events[pc,cause]
        out.writerow([label, hex(pc), cycle, cause if cause is not None else 'retired', *result])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('name', choices=['privilege', 'nestedvm', 'pages', 'softirq'], nargs='?', default='privilege')
    parser.add_argument('--timeline', type=Path, help='Write the instruction and trap spacing CSV')
    parser.add_argument('--llvm-mc', help='Optional LLVM disassembler for the timeline')
    args = parser.parse_args()
    check(args.work, args.name, args.timeline, args.llvm_mc)
