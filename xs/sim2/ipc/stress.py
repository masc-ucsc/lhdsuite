"""Compare the same dynamic loop windows, plus whole-guest redirect diagnostics."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys

from compare import BASE, compare, port_events, pyrope
from fetch_trace import predictions
from prepare import STRESS, source

# Byte offset of label 1, number of iterations, instruction count before EBREAK.
LOOPS = {'widealu': (0x4c, 64, 4259), 'chaos': (0x18, 160, 1922), 'poison': (0x18, 96, 583)}


def pressure(rows, design):
    # Expanded retirement counts can include multiple instructions per ROB entry.
    cycles = Counter(int(row[design + '_cycle']) for row in rows)
    return [max(cycles.values()), sum(n >= 8 for n in cycles.values())]


def summarize(work, name, run):
    comparison = compare(work, name, run)
    offset, loops, expected = LOOPS[name]
    with (work / (name + '.csv')).open() as stream:
        rows = list(csv.DictReader(stream))
    heads = [i for i, row in enumerate(rows) if int(row['pc'], 16) == BASE + offset]
    if len(heads) != loops or len(rows) != expected:
        raise ValueError(f'{name} has {len(heads)} heads and {len(rows)} instructions')
    first, last = heads[0], heads[-1]
    cycles = [int(rows[last][key]) - int(rows[first][key]) for key in ('xs_cycle', 'port_cycle')]
    if min(cycles) <= 0:
        raise ValueError(f'Invalid time window for {name}')
    log = (work / (name + '.log')).read_text()
    xs = Counter(predictions(log, len(bytes.fromhex(source(name).read_text()))))
    # No branch targets the entry in these images. Drop the flash transfer.
    entry = [row for row in log.splitlines() if row.startswith('FETCH ') and row.split()[-2:] == ['1', '40000000']]
    if len(entry) != 1 or not xs['redirect']:
        raise ValueError(f'Missing or ambiguous guest entry for {name}')
    pcs, events, _ = pyrope(run, name)
    port = Counter(label for cycle, label in port_events(events) if cycle <= pcs[-1][0])
    # Attribute each interval to the PC at its end. This partitions the
    # elapsed time without implying that the instruction caused the stall.
    gaps = Counter()
    for row in rows[first+1:last+1]:
        gaps[row['pc']] += int(row['xs_gap']) - int(row['port_gap'])
    if sum(gaps.values()) != cycles[0] - cycles[1]:
        raise ValueError(f'Incomplete loop timing for {name}')
    pc, delta = gaps.most_common(1)[0]
    return [*comparison[:6], last - first, *cycles, *(f'{(last-first)/n:.3f}' for n in cycles),
            xs['redirect'] - 1, port['flush'], port['provisional'], *pressure(rows, 'xs'), *pressure(rows, 'port'), pc, delta]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    run = (args.work / 'run').read_text()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'retired', 'xs_span', 'port_span', 'xs_ipc', 'port_ipc',
                  'loop_instructions', 'xs_loop_cycles', 'port_loop_cycles', 'xs_loop_ipc', 'port_loop_ipc',
                  'xs_guest_redirects', 'port_guest_flushes', 'port_provisional',
                  'xs_peak', 'xs_cycles_ge8', 'port_peak', 'port_cycles_ge8',
                  'loop_largest_xs_excess_pc', 'loop_excess_cycles_at_pc'])
    for name in STRESS:
        out.writerow(summarize(args.work, name, run))


if __name__ == '__main__':
    main()
