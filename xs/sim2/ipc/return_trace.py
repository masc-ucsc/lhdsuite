"""Inspect DefaultConfig instruction beats ahead of the first data grant."""
import argparse
import csv
from pathlib import Path
import sys

from forward_trace import decisions
from miss_trace import stock


def backpressure(text):
    address, _, _, _, hint, grant, _ = stock(text)
    start = next(iter(decisions(text)))[0]
    bank = (int(address, 16) >> 6) % 4
    fifo = {}
    for row in text.splitlines():
        if not row.startswith(f'DFIFO {bank} '):
            continue
        _, _, cycle, push, pop, opcode = row.split()
        edge = int(cycle) - start
        if hint <= edge <= grant:
            fifo[edge] = int(pop), int(opcode, 16)
    if any(fifo.get(t) != (1, 5) for t in [grant-1, grant]):
        raise ValueError(f'Unconfirmed two-beat response on slice {bank}')
    waiting = sum(1 for pop, op in fifo.values() if not pop and op == 1)
    released = sum(1 for pop, op in fifo.values() if pop and op == 1)
    return [bank, hint, waiting, released, grant]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'slice', 'hint', 'access_ack_data_stall', 'access_ack_data_beats', 'last_grant'])
    for name in ['partial', 'lowpart', 'warm', 'conflict']:
        out.writerow([name, *backpressure((args.work / f'{name}.log').read_text(errors='replace'))])


if __name__ == '__main__':
    main()
