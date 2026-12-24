"""Compare the first guest D miss across the pinned DefaultConfig forwarding tests."""
import argparse
import csv
from pathlib import Path
import sys

from forward_trace import decisions

PROGRAMS = ('s2v', 'v2v', 'v2s', 'mixed', 'partial', 'lowpart', 'warm', 's2s', 'conflict', 'hot', 'replay')


def stock(text):
    loads = list(decisions(text))
    start, pipe, addr, *_ = loads[0]
    address = int(addr, 16) & ~63
    attempts = []
    for edge, lane, a, *fields in loads:
        if (lane, a) == (pipe, addr):
            attempts.append(edge - start)
            if not fields[-1]:
                break
    else:
        raise ValueError('Missing completed first load')
    # The probe reports directory tag and set separately. The pinned
    # design has 1024 sets in each of four slices and 64-byte lines.
    task = {}
    slots = {}
    accepted = set()
    hints, grants = [], []
    for line in text.splitlines():
        if not line.startswith(('L2S3 ', 'DMISS ', 'HINT ', 'GRANT ')):
            continue
        label, channel, edge, *payload = line.split()
        channel, edge = int(channel), int(edge)
        v = [int(x, 16) for x in payload]
        if label == 'L2S3':
            tag, row, bus, opcode, source, refill, client, need, alloc, hit = v
            if (((tag * 1024 + row) * 4 + channel) << 6) != address or bus != 1:
                continue
            if client == 1 and not refill and opcode == 4 and edge <= start:
                task['prefetch'] = edge - start
            if client == 2 and not refill and need and edge >= start and 'lookup' not in task:
                task.update(lookup=edge-start, hit=hit)
        elif label == 'DMISS' and v[0] & ~63 == address and edge >= start:
            slots.setdefault(channel, edge)
            # Grant valid can stay high under backpressure. Check the
            # first and last beat flags registered by this exact slot.
            if v[3]:
                accepted.add((channel, edge - 1, v[4]))
        elif label == 'HINT' and edge >= start:
            hints.append((edge, channel, v[0]))
        elif label == 'GRANT' and edge >= start and v[1] == 5:
            grants.append((edge, channel, v[0]))
    if not slots or 'lookup' not in task:
        raise ValueError(f'No miss allocation or directory request for {address:#x}')
    slot = min(slots, key=slots.get)
    channel = (address >> 6) & 1
    hint = [e for e, ch, src in hints if ch == channel and src == slot and e >= slots[slot]]
    beats = [e for e, ch, src in grants if ch == channel and src == slot and e >= slots[slot]]
    if len(beats) >= 2 and any((slot, e, i) not in accepted for i, e in enumerate(beats[:2])):
        raise ValueError(f'Unconfirmed grant for {address:#x}')
    if not hint or len(beats) < 2 or hint[0] > beats[0]:
        raise ValueError(f'Incomplete first response for {address:#x}')
    return [hex(address), task.get('prefetch', ''), task['lookup'], task['hit'],
            hint[0]-start, beats[1]-start, '|'.join(map(str, attempts))]


def port(rows, address):
    events = [(int(r['cycle']), r['event']) for r in rows if r['design'] == 'port']

    def first(event):
        try:
            return next(t for t, e in events if e == event)
        except StopIteration:
            raise ValueError(f'Missing {event}') from None

    start = first('dMiss')
    instruction = [t-start for t, e in events if e == f'iRefill@{address}']
    hint, fill = first(f'l2Hint@{address}'), first(f'dRefill@{address}')
    if not start <= hint <= fill:
        raise ValueError(f'Out of order response for {address}')
    return [instruction[0] if instruction else '', hint-start, fill-start]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('programs', nargs='*')
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'line', 'stock_i_request', 'stock_d_request', 'stock_l2_hit',
                  'stock_hint', 'stock_last_grant', 'stock_s2_attempts',
                  'port_i_refill', 'port_hint', 'port_d_refill'])
    for name in args.programs or PROGRAMS:
        xs = stock((args.work / f'{name}.log').read_text(errors='replace'))
        with (args.work / f'{name}.events.csv').open() as stream:
            out.writerow([name, *xs, *port(csv.DictReader(stream), xs[0])])


if __name__ == '__main__':
    main()
