"""Check release lifetimes in the serial clean conflict.S chain."""
import argparse
import csv
from pathlib import Path
import sys


def stock(text):
    outstanding = {}
    for row in text.splitlines():
        if row.startswith('WBQ '):
            _, t, slot, state, addr = row.split()
            t = int(t)
            if state == '1':
                entry = outstanding.setdefault(slot, [addr, t, None])
            elif state == '2':
                entry = outstanding[slot]
                if entry[2] is None:
                    entry[2] = t - 1
            if entry[0] != addr:
                raise ValueError(f'Overlapping stock releases in {slot}')
        if row.startswith('GRANT '):
            _, channel, t, src, opcode = row.split()
            if opcode == '6':
                slot = str(int(src, 16) - 17)
                addr, start, sent = outstanding.pop(slot)
                if int(channel) != (int(addr, 16) >> 6) % 2:
                    raise ValueError('Wrong ReleaseAck channel')
                yield '0x'+addr, start, sent, int(t)
    if outstanding:
        raise ValueError('Missing stock ReleaseAck')


def port(rows):
    start = sent = address = None
    for row in rows:
        if row['design'] != 'port' or (not row['next_retirement'] and start is None):
            continue
        edge = int(row['cycle'])
        if row['event'] == 'wbEnqueue':
            if start is not None:
                raise ValueError('Expected a serial release chain')
            start = edge + 1
        elif row['event'].startswith('wbLine@'):
            address = row['event'].split('@')[1]
        elif row['event'] == 'wbRelease':
            if start is None or sent is not None:
                raise ValueError('Expected one clean release per eviction')
            sent = edge
        elif row['event'] == 'wbAck':
            if sent is None:
                raise ValueError('Unexpected ReleaseAck')
            yield address, start, sent, edge
            start = sent = address = None
    if start is not None:
        raise ValueError('Missing port ReleaseAck')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    xs = list(stock((args.work/'conflict.log').read_text(errors='replace')))
    with (args.work/'conflict.events.csv').open() as f:
        py = list(port(csv.DictReader(f)))
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['index','stock_line','port_line','stock_start','port_start','stock_request','port_request','stock_lifetime','port_lifetime'])
    if not xs or not py:
        raise ValueError('Missing release observations')
    for i, ((addr,a,b,c),(key,x,y,z)) in enumerate(zip(xs,py,strict=True),1):
        out.writerow([i,addr,key,a-xs[0][1],x-py[0][1],b-a+1,y-x+1,c-a+1,z-x+1])


if __name__ == '__main__':
    main()
