"""Compare retirement grouping after check.sh has validated the guest streams."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys

from compare import BASE
from prepare import REGULAR


def groups(commits, trace):
    """Count occupied DiffTest slots separately from instructions per cycle."""
    xs, port = (Counter(int(row[key]) for row in commits) for key in ('xs_cycle', 'port_cycle'))
    slots, expanded = Counter(), Counter()
    for line in trace:
        fields = line.split()
        if not fields or fields[0] != 'PC' or int(fields[2]) < BASE:
            continue
        cycle = int(fields[1])
        slots[cycle] += 1
        expanded[cycle] += 1 + int(fields[4])
    if not xs or expanded != xs:
        raise ValueError('DiffTest slot counts disagree with validated retirements')
    # Compare time since first guest retirement at each architectural instruction.
    start_xs, start_port = min(xs), min(port)
    skew = [(int(row['port_cycle']) - start_port) - (int(row['xs_cycle']) - start_xs)
            for row in commits]
    worst = max(range(len(skew)), key=lambda i: abs(skew[i]))
    return [len(xs), len(port), max(slots.values()), sum(xs.values()) - sum(slots.values()),
            max(xs.values()), max(port.values()), worst + 1, skew[worst]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('programs', nargs='*', default=REGULAR)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'xs_active_cycles', 'port_active_cycles', 'peak_xs_slots',
                  'xs_extra_instructions', 'peak_xs_retired', 'peak_port_retired',
                  'worst_retirement', 'port_minus_xs_cycles'])
    for name in args.programs:
        with (args.work / f'{name}.csv').open() as table, (args.work / f'{name}.txt').open() as trace:
            out.writerow([name, *groups(list(csv.DictReader(table)), trace)])


if __name__ == '__main__':
    main()
