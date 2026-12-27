"""Check the architectural window before computing diagnostic retirement rates."""
import argparse
from bisect import bisect_left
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


def extra_mask(trace, words):
    """Report store enables beyond the signature in its last 16-byte beat."""
    if words % 2 == 0:
        return 0
    last = BASE + 1024 + 8 * (words - 1)
    extra = 0
    for line in trace.splitlines():
        op, _, *args = line.split()
        if op == 'TRAP':
            break
        if op == 'STORE':
            address, mask = map(int, args[:2])
            if address & ~15 == last:
                extra |= mask & 0xff00
    return extra


def check_reference(status, trace):
    if 'Difftest enabled' not in status:
        raise ValueError('reference model disabled')
    failure = re.search(r'(\w+) different at pc = \S+, right = (\w+), wrong = (\w+)', status)
    if failure:
        # DiffTest can print an invalid PC after the mismatch. Identify
        # the retirement group from the binary trace instead.
        field, expected, actual = failure.groups()
        commits = re.findall(r'^PC (\d+) (\d+) ', trace, re.M)
        where = 'before retirement'
        if commits:
            cycle, pc = commits[-1]
            where = f'at cycle {cycle}, last commit group {int(pc):#x}'
        raise ValueError(f'{field} mismatch {where}, NEMU {expected}, RTL {actual}')
    if 'Mismatch for store commits' in status:
        store = re.search(r'DUT commits addr (\w+).*?pc (\w+)', status)
        origin = re.search(r'DUT origin: addr (\w+).*?mask:(\w+)', status)
        where = f' at {store[1]} from PC {store[2]}' if store else ''
        if origin:
            where += f', DUT base {origin[1]} mask {origin[2]}'
        raise ValueError('store commit mismatch' + where)
    if any(token in status for token in ('ABORT', 'CRITICAL ERROR', 'BAD TRAP', 'different at pc')):
        raise ValueError('failed reference run')


# Bit order in Monitor.prp. Signals are concurrent observations, not
# transaction identifiers or an attribution to the retiring instruction.
SIGNALS = ('iMiss', 'dMiss', 'l2Miss', 'l2Hit', 'iFill', 'dFill',
           'bankConflict', 'sliceConflict', 'flush', 'replay', 'forwarded', 'prefetch',
           'vectorFull', 'vectorPartial', 'vectorRead', 'btbHit', 'microRas', 'fetchRedirect', 'rasReturn',
           'aheadTaken', 'mainHit', 'tageHit', 's2Override', 'trainConflict',
           'predict', 'ic0', 'ic1', 'ic2', 'ifu', 'decode', 'rename', 'dispatch',
           'loadIssue', 'loadRetry', 'loadBlocked', 'orderingViolation', 'merged',
           'vectorIssue', 'vectorRetry', 'vectorConflict', 'storeAccepted')


def reference_events(trace):
    for line in trace.splitlines():
        if line.startswith(('REFILL ', 'STORE ')):
            kind, cycle, addr, *rest = line.split()
            label = f'{kind}@{int(addr):#x}'
            if kind == 'STORE':
                label += f'/{int(rest[0]):#x}'
            yield int(cycle), label


def port_events(events):
    for cycle, flags in events:
        for bit, name in enumerate(SIGNALS):
            if flags >> bit & 1:
                yield cycle, name
        for bit, label in enumerate(('wbEnqueue', 'wbRelease', 'wbAck', 'wbBlock'), 128):
            if flags >> bit & 1:
                yield cycle, label
        for bit, label in enumerate(('predicted', 'canceled', 'rejected', 'baseCancel', 'addrCancel',
                                     'dataCancel', 'fpPredicted', 'fpCanceled', 'tlbRetry'), 144):
            if flags >> bit & 1:
                yield cycle, label
        if flags >> 143 & 1:
            yield cycle, 'provisional'
        if flags >> 128 & 1:
            yield cycle, f'wbLine@{BASE + ((flags >> 132) & 2047) * 64:#x}'
        if flags >> 41 & 1:
            yield cycle, f'vectorMask@{(flags >> 42) & 0xffff:#06x}'

        # The Monitor SRAM contains 2048 cache lines. Each index is
        # relative to its aligned base, with one fill per client.
        for bit, start, label in [(4, 58, 'iRefill'), (5, 69, 'dRefill')]:
            if flags >> bit & 1:
                yield cycle, f'{label}@{BASE + ((flags >> start) & 2047) * 64:#x}'

        for bit in range(80, 128, 12):
            if flags >> bit & 1:
                yield cycle, f'l2Hint@{BASE + ((flags >> (bit + 1)) & 2047) * 64:#x}'


def annotate(stream, events, timeline, design):
    """Assign each observation once to the first retirement at or after it."""
    times = [t for t, _ in stream]
    groups = [[] for _ in stream]
    for cycle, label in events:
        idx = bisect_left(times, cycle)
        inside = times[0] <= cycle <= times[-1]
        if inside:
            groups[idx].append(f'{cycle}:{label}')
        timeline.writerow([design, cycle, cycle-times[0], idx+1 if inside else '', label])
    return ['|'.join(group) for group in groups]


def compare(work, name, log):
    path = source(name)
    image = bytes.fromhex(path.read_text())
    if image != (work / f'{name}.bin').read_bytes():
        raise ValueError('image changed since preparation')
    port, events, trap = pyrope(log, name)
    status = (work / f'{name}.log').read_text()
    trace = (work / f'{name}.txt').read_text()
    check_reference(status, trace)
    signature = path.with_suffix('.sig').read_text().split()
    ref = upstream(trace, image, signature, trap)
    extra = extra_mask(trace, len(signature))
    if extra:
        print(f'{name}: reference store mask extends beyond signature by {extra:#06x}', file=sys.stderr)
    gaps = []
    for i, (a, b) in enumerate(zip_longest(ref, port)):
        if not a or not b or a[1] != b[1]:
            raise ValueError(f'first differing retirement #{i+1}, reference {a}, port {b}')
        if i and (a[0] < ref[i-1][0] or b[0] < port[i-1][0]):
            raise ValueError(f'nonmonotonic clock at retirement #{i+1}')
        gaps.append((a[0] - ref[max(i-1, 0)][0], b[0] - port[max(i-1, 0)][0]))
    if not ref or ref[0][1] != BASE:
        raise ValueError('missing entry instruction')
    with (work / f'{name}.events.csv').open('w') as out:
        timeline = csv.writer(out, lineterminator='\n')
        timeline.writerow(['design', 'cycle', 'since_entry', 'next_retirement', 'event'])
        xs_notes = annotate(ref, reference_events(trace), timeline, 'xs')
        port_notes = annotate(port, port_events(events), timeline, 'port')
    with (work / f'{name}.csv').open('w') as out:
        rows = csv.writer(out, lineterminator='\n')
        rows.writerow(['retirement', 'pc', 'xs_cycle', 'port_cycle', 'xs_gap', 'port_gap',
                       'xs_events', 'port_events'])
        for i, (a, b) in enumerate(zip(ref, port)):
            rows.writerow([i+1, hex(a[1]), a[0], b[0], *gaps[i], xs_notes[i], port_notes[i]])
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
    return [name, n, a, b, f'{n/a:.3f}', f'{n/b:.3f}', point(first), point(worst), misses, f'{extra:#06x}']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work', type=Path)
    p.add_argument('names', nargs='*')
    args = p.parse_args()
    log = (args.work / 'run').read_text()
    rows = csv.writer(sys.stdout, lineterminator='\n')
    rows.writerow(['program', 'retired', 'xs_span', 'port_span', 'xs_ipc', 'port_ipc',
                   'first_gap_xs_port', 'max_gap_delta_xs_port', 'port_dmiss', 'xs_extra_mask'])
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
