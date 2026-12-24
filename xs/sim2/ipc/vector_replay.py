"""Compare vector S2 attempts and byte visibility for the single-beat forwarding kernels."""
import argparse
import csv
from pathlib import Path
import sys

PROGRAMS = ('s2v', 'v2v', 'mixed', 'partial', 'lowpart', 'warm')


def upstream(rows, name):
    # Each kernel has one vector load, on pipe 0. warm starts with a
    # scalar load on that pipe. A replay can carry only a residual mask.
    samples = []
    for row in rows:
        if row['program'] != name or row['pipe'] != '0':
            continue
        if not samples and row['request'] != 'ffff':
            continue
        samples.append((int(row['s2_edge']), int(row['sq'], 16) | int(row['buffer'], 16)))
        if row['replay'] == '0':
            return samples
    raise ValueError(f'{name} has no completed stock vector load')


def port(rows, name):
    samples, launch, stores, consume = [], [], [], []
    for row in rows:
        if row['design'] != 'port':
            continue
        edge, event = int(row['cycle']), row['event']
        if event == 'vectorIssue':
            launch.append(edge)
        elif event == 'storeAccepted':
            stores.append(edge)
        elif event.startswith('vectorMask@'):
            samples.append((edge, int(event.split('@')[1], 16)))
        elif event == 'vectorRead':
            consume.append(edge)
    if (not launch or not samples or len(consume) != 1 or launch[0] >= samples[0][0]
            or consume[0] <= samples[-1][0]):
        raise ValueError(f'{name} has no complete speculative issue through consumption')
    writes = [cycle for cycle in stores if cycle < consume[0]]
    if not writes:
        raise ValueError(f'{name} has no older store')
    return samples, launch[0], writes[-1], consume[0]


def offsets(samples):
    return '|'.join(str(edge - samples[0][0]) for edge, _ in samples)


def masks(samples):
    return '|'.join(f'{mask:04x}' for _, mask in samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('--stock', type=Path, default=Path(__file__).with_name('forward-stock.csv'))
    args = parser.parse_args()
    with args.stock.open() as stream:
        stock = list(csv.DictReader(stream))
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['program', 'stock_s2_offsets', 'port_s2_offsets', 'stock_store_masks', 'port_store_masks',
                  'port_issue', 'port_last_older_store', 'port_consumption'])
    discrepancies = []
    for name in PROGRAMS:
        xs = upstream(stock, name)
        with (args.work / f'{name}.events.csv').open() as stream:
            py, launch, store, read = port(csv.DictReader(stream), name)
        out.writerow([name, offsets(xs), offsets(py), masks(xs), masks(py), launch, store, read])
        if xs[-1][1] != py[-1][1]:
            discrepancies.append(name)
    if discrepancies:
        raise SystemExit("Final SQ/buffer masks differ in " + ", ".join(discrepancies))


if __name__ == '__main__':
    main()
