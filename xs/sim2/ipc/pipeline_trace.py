"""Correlate accepted lanes with the validated dynamic instruction stream."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re

from compare import BASE, compare, instruction, port_events, pyrope


def stock(log, image):
    for t, stage, lane, pc, tag, fused in re.findall(
            r'^PIPE (\d+) ([DREC]) (\d+) ([0-9a-f]+) (\d+) (\d+)$', log, re.M):
        pc = int(pc, 16)
        if BASE <= pc < BASE + len(image):
            # enqRob_req_*_bits_r is registered after dispatch.
            for i in range(1 + int(fused)):
                yield stage, int(t) - (stage == 'E'), int(lane), pc, int(tag)
                if i < int(fused):
                    pc += instruction(image, pc)[1]


def port(log, name, commits):
    for t, index, pc, slot in re.findall(rf'puts:LANE {name} (\d+) (\d+) (\d+) (\d+)', log):
        stage, lane = divmod(int(index), 8)
        yield 'DRE'[stage], int(t), lane, int(pc), int(slot)
    heads = {int(t): int(h) for t, h in re.findall(rf'puts:HEAD {name} (\d+) (\d+)', log)}
    counts = defaultdict(int)
    for t, pc in commits:
        lane = counts[t]
        yield 'C', t, lane, pc, (heads[t] + lane) % 1280
        counts[t] += 1


def correlate(events, commits):
    # Work backwards, bounding each search by the next committed lane
    # in that stage. Squashed paths can reuse both PC and hardware tag.
    lanes = defaultdict(list)
    retire = []
    for stage, t, lane, pc, tag in events:
        if stage == 'C':
            retire.append((t, pc, tag))
        else:
            lanes[stage, pc, None if stage == 'D' else tag].append((t, lane))
    if not retire:
        raise ValueError('missing guest commit probes, check the instrumented EMU')
    offset = retire[0][0] - commits[0][0]
    if [(t - offset, pc) for t, pc, _ in retire] != commits:
        raise ValueError('probe retirement order or timing differs from validated trace')
    bound = {}
    rows = []
    for t, pc, tag in reversed(retire):
        row = [t]
        for stage in 'ERD':
            candidates = lanes[stage, pc, None if stage == 'D' else tag]
            while candidates and (candidates[-1][0] >= row[-1] or
                                  (stage in bound and candidates[-1] >= bound[stage])):
                candidates.pop()
            if not candidates:
                break
            bound[stage] = candidates.pop()
            row.append(bound[stage][0])
        rows.append([None] * (4 - len(row)) + row[::-1])
    return rows[::-1]


def decode_history(events, commits, rows):
    """Show repeated decode handshakes up to the last matched decode per PC.

    A loop can retire the same PC many times. Keep all of its matched
    decodes and exclude speculative iterations past the last match.
    """
    matched = defaultdict(list)
    for index, ((_, pc), row) in enumerate(zip(commits, rows), 1):
        if row[0] is not None:
            matched[pc].append((index, row[0]))
    attempts = defaultdict(list)
    origin = rows[0][0]
    for stage, t, _, pc, _ in events:
        if stage == 'D' and pc in matched and origin <= t <= matched[pc][-1][1]:
            attempts[pc].append(t - origin)
    for pc, accepted in matched.items():
        if len(attempts[pc]) > len(accepted):
            yield (hex(pc), ' '.join(str(i) for i, _ in accepted),
                   ' '.join(map(str, attempts[pc])),
                   ' '.join(str(t - origin) for _, t in accepted))


def longest_recovery(events, last):
    """Measure completed speculative holds through the last retirement."""
    start = None
    longest = 0
    for t, event in port_events(events):
        if t > last:
            break
        if event == 'provisional' and start is None:
            start = t
        elif event == 'flush' and start is not None:
            longest = max(longest, t - start)
            start = None
    return longest


def analyze(work, reference, log, name):
    if (work / "boot-rom").exists():
        from boot_rom import check_retirement
        check_retirement(log, name)
    # Run the same image, signature, exception and expanded-PC checks as compare.py.
    for suffix in ('log', 'txt'):
        src = reference / f'{name}.{suffix}'
        dst = work / src.name
        if src.resolve() != dst.resolve():
            if dst.exists() and dst.read_bytes() != src.read_bytes():
                raise ValueError(f'conflicting reference {dst}')
            if not dst.exists():
                dst.write_bytes(src.read_bytes())
    result = compare(work, name, log)
    image = (work / f'{name}.bin').read_bytes()
    commits, events, _ = pyrope(log, name)
    with (work / f'{name}.csv').open() as f:
        golden = [(int(r['xs_cycle']), int(r['pc'], 16)) for r in csv.DictReader(f)]
    rtl_events = list(stock((reference / f'{name}.log').read_text(), image))
    prp_events = list(port(log, name, commits))
    rtl = correlate(rtl_events, golden)
    prp = correlate(prp_events, commits)
    if None in rtl[0] + prp[0]:
        raise ValueError('missing stage at first retirement')
    with (work / f'{name}.attempts.csv').open('w') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(['core', 'pc', 'instructions', 'decode_cycles', 'matched_cycles'])
        for design, probes, retired, rows in [('xs', rtl_events, golden, rtl), ('port', prp_events, commits, prp)]:
            for history in decode_history(probes, retired, rows):
                writer.writerow([design, *history])
    first = ['-'] * 4
    complete = 0
    with (work / f'{name}.pipeline.csv').open('w') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(['instruction', 'pc'] + [f'{d}_{s}' for s in ('decode', 'rename', 'dispatch', 'commit')
                                                 for d in ('xs', 'port')] +
                        [f'{d}_{s}_tick' for d in ('xs', 'port') for s in ('decode', 'rename', 'dispatch', 'commit')])
        for n, ((_, pc), a, b) in enumerate(zip(commits, rtl, prp), 1):
            complete += None not in a + b
            values = []
            for j, (x, y) in enumerate(zip(a, b)):
                x = x - rtl[0][j] if x is not None else None
                y = y - prp[0][j] if y is not None else None
                if x is not None and y is not None and x != y and first[j] == '-':
                    first[j] = f'{n}@{pc:#x}({x}/{y})'
                values.extend([x, y])
            writer.writerow([n, hex(pc), *values, *a, *b])
    last = [None if x is None or y is None else y - x for x, y in zip(values[::2], values[1::2])]
    return result[:6] + [complete, *first, *last, longest_recovery(events, commits[-1][0])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('names', nargs='+')
    args = parser.parse_args()
    log = (args.work / 'run').read_text()
    with (args.work / 'pipeline.csv').open('w') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(['program', 'retired', 'xs_span', 'port_span', 'xs_ipc', 'port_ipc', 'complete',
                         'first_decode', 'first_rename', 'first_dispatch', 'first_commit',
                         'last_decode_delta', 'last_rename_delta', 'last_dispatch_delta', 'last_commit_delta',
                         'port_longest_completed_hold'])
        for name in args.names:
            writer.writerow(analyze(args.work, args.reference, log, name))


if __name__ == '__main__':
    main()
