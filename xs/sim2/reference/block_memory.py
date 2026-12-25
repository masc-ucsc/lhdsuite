"""Audit DefaultConfig subtrees of the two graphs compiled by top_memory.py."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import re
import subprocess

from top_memory import TOPS, FIELDS

# Paths are relative to instantiated tiles. Select the exact specializations
# from the hierarchy rather than letting a short module name pick a variant.
BLOCKS = {
    'Frontend': ('core.frontend', 'cpu.front'),
    'AheadBtb': ('core.frontend.inner_bpu.abtb', 'cpu.front.abtb'),
    'MainBtb': ('core.frontend.inner_bpu.mbtb', 'cpu.front.table'),
    'Tage': ('core.frontend.inner_bpu.tage', 'cpu.front.dir'),
    'Ftq': ('core.frontend.inner_ftq', 'cpu.front.queue'),
    'IBuffer': ('core.frontend.inner_ibuffer', 'cpu.q.q'),
    'Backend': ('core.backend', 'cpu.back'),
    'Rob': ('core.backend.inner_ctrlBlock.rob', 'cpu.back.ring'),
    'LoadQueueRAR': ('core.memBlock.inner_lsq.loadQueue.loadQueueRAR', 'cpu.back.rar'),
    'LoadQueueRAW': ('core.memBlock.inner_lsq.loadQueue.loadQueueRAW', 'cpu.back.raw'),
    'StoreQueue': ('core.memBlock.inner_lsq.storeQueue', 'cpu.back.sq'),
    'Sbuffer': ('core.memBlock.inner_sbuffer', 'sb'),
    'ICache': ('core.frontend.inner_icache', 'cache.i'),
    'ICacheDataArray': ('core.frontend.inner_icache.dataArray', 'cache.i.tags.ram'),
    'DCache': ('core.memBlock.inner_dcache.dcache', 'cache.d'),
    'BankedDataArray': ('core.memBlock.inner_dcache.dcache.bankedDataArray', 'cache.d.tags.ram'),
    'CoupledL2': ('l2top.inner_l2cache', 'cache.l2'),
}


def hierarchy(tree):
    result = {}
    stack = []
    for line in tree.splitlines():
        match = re.fullmatch(r'( +)(\S+)  : (\S+)  \[.*', line)
        if match:
            spaces, instance, module = match.groups()
            depth = len(spaces) // 2
            stack[depth-1:] = [instance]
            result['.'.join(stack)] = module
    return result


def blocks(trees):
    yield from BLOCKS.items()
    slices = sorted(path for path, module in trees[1].items()
                    if path.startswith('cache.l2.') and '/L2Slice.L2Slice__' in module)
    if len(slices) != 4:
        raise ValueError(f'Expected four DefaultConfig L2 slices, found {slices}')
    for i, path in enumerate(slices):
        stock = f'l2top.inner_l2cache.slices_{i}'
        yield f'Slice{i}', (stock, path)
        yield f'Directory{i}', (stock + '.directory', path + '.tags.directory')
        yield f'DataStorage{i}', (stock + '.dataStorage', path + '.tags.ds')


def signature(record):
    reads = [p['address']['registered'] for p in record['ports'] if p['kind'] == 'r']
    registered = sum(reads) if None not in reads else None
    return (*(record[k] for k in FIELDS), registered, record['ordering'])


def inventory(records, prefix):
    counts = Counter()
    for r in records:
        if not r['path'].startswith(prefix + '.'):
            raise ValueError(f"Expected subtree {prefix}, got {r['path']}")
        if r['realization'] == 'inferred-ram':
            counts[signature(r)] += 1
    return counts


def overlap(a, b, fields):
    def project(rows):
        counts = Counter()
        for key, count in rows.items():
            counts[key[:fields]] += count
        return counts
    return sum((project(a) & project(b)).values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('--block', action='append', help='limit analysis to a named pair')
    parser.add_argument('--strict', action='store_true',
                        help='fail on unmatched signatures or an empty RAM inventory')
    parser.add_argument('--jobs', type=int, default=1)
    args = parser.parse_args()
    work = args.work.resolve()
    out = work / 'blocks'
    out.mkdir(exist_ok=True)
    lhd = os.environ.get('LHD', 'lhd')
    graphs = [f'lg:{work/name}/lg' for name in TOPS]
    trees = []
    for (name, root), graph in zip(TOPS.items(), graphs):
        tree = subprocess.check_output([lhd, 'tool', 'tree', graph, '--top', root, '--max', '0'], text=True)
        trees.append(hierarchy(tree))
    pairs = dict(blocks(trees))
    selected = list(dict.fromkeys(args.block or pairs))
    if unknown := set(selected) - pairs.keys():
        parser.error(f'Unknown block(s) {sorted(unknown)}. Available blocks {sorted(pairs)}')
    # Fail before writing summaries if a path vanished after refactoring.
    for label in selected:
        for tree, path in zip(trees, pairs[label]):
            if path not in tree:
                raise ValueError(f'{label} missing {path}')

    def compare(label):
        paths = pairs[label]
        roots = [t[p] for t, p in zip(trees, paths)]
        print(label, *paths, flush=True)
        banks = []
        for name, root, graph in zip(TOPS, roots, graphs):
            listing = subprocess.check_output([lhd, 'tool', 'memory', '--top', root, '--max', '0',
                                               '--diag-fmt', 'json', graph], text=True)
            (out / f'{label}.{name}.jsonl').write_text(listing)
            banks.append(inventory((json.loads(line) for line in listing.splitlines()), root))
        a, b = banks
        # With no inferred RAM on one side there is no SRAM pair to
        # resolve. Keep the entire one-sided inventory in the delta.
        if not a or not b:
            return paths, a, b, {'only_a': None, 'only_b': None}
        result = subprocess.run([lhd, 'tool', 'diff', '--memory', '--keep-hierarchy',
                                 '--ref-top', roots[0], '--impl-top', roots[1], '--max', '0',
                                 '--diag-fmt', 'json', *graphs], check=True, text=True, stdout=subprocess.PIPE)
        (out / f'{label}.jsonl').write_text(result.stdout)
        summary = json.loads(result.stdout.splitlines()[-1])
        if summary['record'] != 'summary' or [summary['a_top'], summary['b_top']] != roots:
            raise ValueError(f'Unexpected roots for {label}')
        return paths, a, b, summary

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(compare, selected))
    rows, delta, failures = [], [], []
    for label, (paths, a, b, summary) in zip(selected, results):
        # Intersection includes multiplicity. Shape alone cannot pair banks.
        paired = Counter({k: n for k, n in (a & b).items() if None not in k})
        if not paired or paired != a or paired != b:
            failures.append(label)
        rows.append([label, *paths, sum(a.values()), sum(b.values()), overlap(a, b, 3),
                     overlap(a, b, 5), overlap(a, b, 8), sum(paired.values()), summary['only_a'], summary['only_b']])
        for side, diff in [('stock', a-paired), ('pyrope', b-paired)]:
            for sig, n in sorted(diff.items(), key=str):
                delta.append([label, side, n, *sig])
    for file, columns, data in [
        ('summary', ['block', 'stock_path', 'pyrope_path', 'stock_ram', 'pyrope_ram',
                     'shape_overlap', 'rw_overlap', 'address_overlap', 'signature_overlap', 'diff_only_a', 'diff_only_b'], rows),
        ('delta', ['block', 'side', 'count', *FIELDS, 'registered_reads', 'ordering'], delta),
    ]:
        with (out / f'{file}.csv').open('w', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(columns)
            writer.writerows(data)
    if failures:
        print('Incomplete RAM signature matches for ' + ', '.join(failures))
        if args.strict:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
