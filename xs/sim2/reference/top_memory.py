"""Elaborate both tile hierarchies and audit RAMs with LiveHD."""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess

XS = Path(__file__).resolve().parents[2]
TOPS = {'stock': 'XSTile', 'top': 'WideSystem.WideSystem'}
# Select by function first. Never choose a peer by matching only dimensions.
PATHS = {
    'I data': ('.inner_icache.dataArray.', '.cache.i.tags.ram.'),
    'D data': ('.inner_dcache.dcache.bankedDataArray.', '.cache.d.tags.ram.'),
    'L2 data': ('.dataStorage.arrays_', '.tags.ds.'),
    'I tags': ('.inner_icache.metaArray.', '.cache.i.tags.part__'),
    'D tags': ('.inner_dcache.dcache.tagArray.', '.cache.d.tags.part__'),
    'L2 tags': ('.directory.tagArray.', '.tags.directory.bankTags__'),
    'L2 replacement': ('.directory.replacer_sram_opt.', '.tags.directory.policy__'),
    'L2 metadata': ('.directory.metaArray.', '.tags.directory.meta__'),
    'L2 origin': ('.directory.origin_bit_opt.', '.tags.directory.origin__'),
    'TAGE entries': ('.tage_entry_sram_', '.front.dir.row__'),
    'TAGE useful': ('.tage_useful_sram_', '.front.dir.row__'),
    'Ahead BTB': ('.inner_bpu.abtb.banks_', '.front.abtb.ram__'),
    'Main BTB': ('.mbtb_sram_entry_align', '.front.table.bank__'),
    'Main BTB counters': ('.mbtb_sram_counter_align', '.front.table.bank__'),
}
FIELDS = ['depth', 'width', 'lanes', 'reads', 'writes', 'read_addresses',
          'write_addresses', 'addresses', 'latency']


def classify(path, side):
    for name, markers in PATHS.items():
        if markers[side] not in path:
            continue
        if side and name.startswith('Main BTB'):
            if (name == 'Main BTB counters') != path.endswith('.counts'):
                continue
            if name == 'Main BTB' and '.entries__' not in path:
                continue
        if side and name.startswith('TAGE'):
            suffix = '.entries' if name == 'TAGE entries' else '.history'
            if not path.endswith(suffix):
                continue
        if side and name == 'L2 replacement' and '.cache.l2.' not in path:
            continue
        return name
    return 'other'


def inventory(file, side):
    counts = Counter()
    kinds = Counter()
    for line in file.read_text().splitlines():
        r = json.loads(line)
        kinds[r['realization']] += 1
        if r['realization'] != 'inferred-ram':
            continue
        name = classify(r['path'], side)
        registered = sum(p['address']['registered'] for p in r['ports'] if p['kind'] == 'r')
        counts[name, *(r[k] for k in FIELDS), registered] += 1
    print(file, kinds, sum(n*d*w for (_, d, w, *_), n in counts.items()), 'RAM bits')
    return counts


def report(work):
    summary = json.loads((work / 'top/diff').read_text().splitlines()[-1])
    if summary.get('record') != 'summary' or (summary['a_top'], summary['b_top']) != tuple(TOPS.values()):
        raise ValueError('Missing top-level memory diff summary')
    with (work / 'top-summary.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(summary), lineterminator='\n')
        writer.writeheader()
        writer.writerow(summary)
    with (work / 'top-banks.csv').open('w', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['group', 'top', 'banks', *FIELDS, 'registered_reads'])
        inventories = [inventory(work / name / 'mem', i) for i, name in enumerate(TOPS)]
        for group in [*PATHS, 'other']:
            shapes = []
            for top, counts in zip(TOPS.values(), inventories):
                bank = Counter()
                for (name, *sig), n in sorted(counts.items()):
                    if group == name:
                        writer.writerow([group, top, n, *sig])
                        bank[tuple(sig[:3])] += n
                shapes.append(bank)
            if group != 'other':
                print(group, 'same dimensions and lanes' if shapes[0] and shapes[0] == shapes[1]
                      else f'check {shapes}')
    print(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--rtl', type=Path, help='stock split RTL with filelist.f')
    mode.add_argument('--reuse', action='store_true', help='reuse previously compiled graphs')
    args = parser.parse_args()
    work = args.work.resolve()
    lhd = shutil.which(os.environ.get('LHD', 'lhd'))
    if not lhd:
        parser.error('Set LHD to the pinned LiveHD executable')
    lhd = Path(lhd).absolute()

    def run(output, *cmd, cwd=XS):
        with output.open('w') as out, output.with_suffix('.stderr').open('w') as err:
            subprocess.run([lhd, *cmd], cwd=cwd, stdout=out, stderr=err, check=True)

    graphs = []
    for name, top in TOPS.items():
        out = work / name
        out.mkdir(parents=True, exist_ok=True)
        if not args.reuse:
            if (out / 'lg').exists():
                parser.error('Use a fresh work directory or --reuse')
            if name == 'stock':
                cwd = args.rtl.resolve()
                files = (cwd / 'filelist.f').read_text().splitlines()
            else:
                cwd = XS
                files = [XS / 'core/pyrope2/WideSystem.prp']
            run(out / 'compile', 'compile', *files, '--top', top.split('.')[-1],
                '--workdir', out / 'w', '--emit-dir', f'lg:{out}/lg/', '--diag-fmt', 'pretty', cwd=cwd)
        graphs.append(f'lg:{out}/lg')
        run(out / 'mem', 'tool', 'memory', '--top', top, graphs[-1], '--max', '0', '--diag-fmt', 'json')
    run(work / 'top/diff', 'tool', 'diff', '--memory', '--keep-hierarchy',
        '--ref-top', TOPS['stock'], '--impl-top', TOPS['top'], '--max', '0', '--diag-fmt', 'json', *graphs)
    report(work)


if __name__ == '__main__':
    main()
