"""Check the serial conflict.S chain and compare S2 attempts per retired load."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re
import sys

from forward_trace import decisions


def stock(text):
    # REPLAY is a write to the LQ, not every S2 attempt. Fast replays
    # have no intervening LQ write. FORWARD2/3 covers those too.
    causes = Counter(re.findall(r'^REPLAY \d+ \d+ (\d+ [0-9a-f]+)', text, re.M))
    if not causes:
        raise ValueError('Use replay_probe.py to instrument stock')
    print(f'LQ writes (handled, causes): {dict(causes)}', file=sys.stderr)
    blocked = set(re.findall(r'^NACK (\d+) (\d+) 1 1', text, re.M))
    # Split consecutive allocations in the same entry when the state
    # returns from response (2) to request (1), even without an idle edge.
    entries = {}
    lengths = Counter()
    for t, idx, state, address in re.findall(r'^WBQ (\d+) (\d+) (\d+) ([0-9a-f]+)', text, re.M):
        first, last, old, key = entries.get(idx, (int(t), int(t)-1, state, address))
        if int(t) != last+1 or key != address or (old == '2' and state == '1'):
            lengths[last-first+1] += 1
            first = int(t)
        entries[idx] = first, int(t), state, address
    for first, last, _, _ in entries.values():
        lengths[last-first+1] += 1
    if not lengths:
        raise ValueError('No release history for conflict.S')
    print(f'WBQ residence (cycles to releases): {dict(lengths)}', file=sys.stderr)
    attempts = []
    nacks = 0
    for cycle, lane, addr, *fields in decisions(text):
        attempts.append(cycle)
        nacks += (str(cycle), str(lane)) in blocked
        if not fields[-1]:
            yield addr, attempts, nacks
            attempts = []
            nacks = 0
    if attempts:
        raise ValueError('Uncompleted stock load')


def port(file):
    events = defaultdict(set)
    for r in csv.DictReader(file):
        if r['design'] == 'port':
            events[int(r['cycle'])].add(r['event'])
    attempts = []
    retries = {cycle for cycle, signals in events.items() if 'loadRetry' in signals}
    for issue, signals in sorted(events.items()):
        if 'loadIssue' not in signals or 'flush' in signals:
            continue
        # The standard profile has two edges from load issue to S2.
        cycle = issue + 2
        attempts.append(cycle)
        if cycle in retries:
            retries.remove(cycle)
        else:
            yield attempts
            attempts = []
    if attempts or retries:
        raise ValueError('Unpaired Pyrope load retry')


def offsets(times):
    return '|'.join(str(t-times[0]) for t in times)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    original = list(stock((args.work/'conflict.log').read_text(errors='replace')))
    with (args.work/'conflict.events.csv').open() as file:
        translated = list(port(file))
    if len(original) != 40 or len(translated) != 40:
        raise ValueError(f'Expected 40 loads, saw {len(original)} and {len(translated)}')
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['load', 'stock_address', 'stock_wbq_nacks', 'stock_s2_offsets', 'pyrope_s2_offsets',
                  'stock_finish_from_first_s2', 'pyrope_finish_from_first_s2'])
    for i, ((addr, xs, nacks), py) in enumerate(zip(original, translated)):
        out.writerow([i+1, addr, nacks, offsets(xs), offsets(py),
                      xs[-1]-original[0][1][0], py[-1]-translated[0][0]])


if __name__ == '__main__':
    main()
