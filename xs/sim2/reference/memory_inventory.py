"""Inventory reachable FIRRTL RAMs and LiveHD memory instances of WideSystem."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import re
import subprocess

MODULE = re.compile(r'^module\s+(\w+)\s*\(', re.M)
INSTANCE = re.compile(r'^\s*(\w+)\s+(\w+)\s*\(', re.M)
RAM = re.compile(r'\breg\s+(?:\[(\d+):0\]\s*)?Memory\[0:(\d+)\]')
CGEN = re.compile(r'^\s*cgen_memory_(\d+)rd_(\d+)wr\w*\s*#\(\s*\.LATENCY_0\((\d+)\).*?\.BITS\((\d+)\).*?\.SIZE\((\d+)\).*?\.WENSIZE\((\d+)\).*?\)\s+(\S+)\(', re.M)


def parse_cgen(body):
    rows = list(CGEN.finditer(body))
    if len(rows) != len(re.findall(r'^\s*cgen_memory_\w+\s*#', body, re.M)):
        raise ValueError('Unexpected LiveHD memory wrapper')
    for instance in rows:
        rd, wr, latency, bits, size, mask, raw = instance.groups()
        pins = body[instance.end():body.index(');', instance.end())]
        addresses = re.findall(r'\.(?:rd|wr)_addr_\d+\(([^)]+)\)', pins)
        if len(addresses) != int(rd) + int(wr):
            raise ValueError(f'Unrecognized address connection on {raw}')
        match = re.fullmatch(r'__lhdmem_h([a-f0-9]+)_e.*', raw)
        name = bytes.fromhex(match[1]).decode() if match else raw
        yield name, int(size), int(bits), int(rd), int(wr), int(mask), int(latency), len(set(addresses))


def reachable(bodies, root):
    def visit(module, path):
        body = bodies[module]
        yield path, module
        for kind, name in INSTANCE.findall(body):
            if kind in bodies:
                yield from visit(kind, path + '.' + name)
    return visit(root, root)


def compile_leaf(path, work, tool):
    name = path.stem
    dest = work / name
    dest.mkdir(exist_ok=True)
    output = dest / 'leaf.v'
    with (dest / 'lhd.log').open('w') as log:
        subprocess.run([tool, 'compile', str(path), '--emit', str(output),
                        '--workdir', str(dest / 'build')], stdout=log, stderr=subprocess.STDOUT, check=True)
    return name, list(parse_cgen(output.read_text()))


def stock(rtl, work, tool):
    bodies = {}
    paths = {}
    for src in sorted(rtl.glob('*.sv')):
        text = src.read_text()
        if not MODULE.search(text):
            continue
        if len(MODULE.findall(text)) != 1:
            raise ValueError(f'Expected split Verilog in {src}')
        name = MODULE.search(text)[1]
        if name in bodies or len(RAM.findall(text)) > 1:
            raise ValueError(f'Ambiguous memory source {src}')
        bodies[name] = text
        paths[name] = src
    found = [(path, name) for path, name in reachable(bodies, 'XSTile') if RAM.search(bodies[name])]
    names = sorted({name for path, name in found})
    if not names:
        raise ValueError('No FIRRTL RAMs reachable from XSTile')
    with ThreadPoolExecutor(max_workers=4) as pool:
        compiled = dict(pool.map(lambda name: compile_leaf(paths[name], work, tool), names))
    for path, name in found:
        text = bodies[name]
        m = RAM.search(text)
        size, bits = int(m[2])+1, int(m[1] or 0)+1
        ports = Counter(re.findall(r'\b(RW|R|W)\d+_addr\b', text.split(');', 1)[0]))
        if not ports or len(compiled[name]) != 1 or compiled[name][0][1:3] != (size, bits):
            raise ValueError((name, size, bits, ports, compiled[name]))
        _, _, _, rd, wr, mask, latency, nets = compiled[name][0]
        yield ('stock', path, name, size, bits, ports['R'], ports['W'], ports['RW'], rd, wr, mask, latency, nets)


def pyrope(source):
    text = source.read_text()
    bodies = {}
    for block in text.split('endmodule'):
        m = MODULE.search(block)
        if m:
            bodies[m[1]] = block[m.end():]
    for path, kind in reachable(bodies, 'WideSystem'):
        for name, size, bits, rd, wr, mask, latency, nets in parse_cgen(bodies[kind]):
            yield ('pyrope', path + '.' + name, kind.split('__')[0], size, bits, '', '', '', rd, wr, mask, latency, nets)


HEADER = ['design', 'path', 'module', 'depth', 'bits', 'R', 'W', 'RW', 'lhd_read', 'lhd_write',
          'write_mask', 'lhd_latency', 'address_nets']


# Map storage by function and hierarchy, never by a coincidental depth.
# This includes the entire TAGE allocation, both useful and entry tables.
PAIRS = {
    'L1I data': ('.inner_icache.dataArray.', '.cache.i.tags.ram.'),
    'L1D data': ('.inner_dcache.dcache.bankedDataArray.', '.cache.d.tags.ram.'),
    'L2 data': ('.dataStorage.arrays_', '.tags.ds.part__'),
    'L1I tags': ('.inner_icache.metaArray.', '.cache.i.tags.part__'),
    'L1D tags': ('.inner_dcache.dcache.tagArray.', '.cache.d.tags.part__'),
    'L2 tags': ('.directory.tagArray.', '.tags.bankTags__'),
    'L2 replacement': ('.directory.replacer_sram_opt.', '.tags.policy'),
    'Ahead BTB': ('.inner_bpu.abtb.', '.front.abtb.entries.'),
    'TAGE': ('.inner_bpu.tage.', '.front.dir.row__'),
}


def group(row):
    design, path, module = row[:3]
    for label, (original, translated) in PAIRS.items():
        if (original if design == 'stock' else translated) in path:
            if design == 'pyrope' and label.startswith('L2') and '.cache.l2.' not in path:
                continue
            return label
    if design == 'stock':
        suffix = path.split('.inner_')[-1].split('.')
        return 'stock/' + '.'.join(suffix[:2])
    if '.cache.l2.' in path and path.endswith('.ram'):
        return 'pyrope/host RAM'
    return 'pyrope/' + ('L2Slice' if module.startswith('Key_') else module)


def compare(rows, work):
    counts = Counter((group(row), row[0], *row[3:]) for row in rows)
    with (work / 'groups.csv').open('w') as file:
        out = csv.writer(file, lineterminator='\n')
        out.writerow(['group', 'design', 'count', *HEADER[3:]])
        for (label, design, *shape), count in sorted(counts.items()):
            out.writerow([label, design, count, *shape])
    with (work / 'comparison.csv').open('w') as file:
        out = csv.writer(file, lineterminator='\n')
        out.writerow(['group', 'stock', 'pyrope', 'dimensions', 'address_budget', 'lhd_ports_and_mask'])
        for name in PAIRS:
            def histogram(design, fields):
                return Counter(tuple(r[i] for i in fields) for r in rows
                               if r[0] == design and group(r) == name)

            def sizes(design):
                return ' + '.join(f'{n}x{d}x{w}' for (d, w), n in sorted(histogram(design, [3, 4]).items()))

            a, b = sizes('stock'), sizes('pyrope')
            if not (a and b):
                raise ValueError(f'Missing side of {name}: {a}, {b}')
            dimensions = a == b
            # A shared address does not prove exclusive read/write enables,
            # a synchronous interface or an implementable single-port macro.
            ref = Counter((r[3], r[4], sum(r[5:8])) for r in rows if r[0]=='stock' and group(r)==name)
            same = histogram('pyrope', [3, 4, 12]) == ref
            fields = [3, 4, 8, 9, 10, 11]
            ports = histogram('stock', fields) == histogram('pyrope', fields)
            out.writerow([name, a, b, 'same' if dimensions else 'different',
                          ('same' if same else 'different') if dimensions else 'unpaired',
                          ('same' if ports else 'different') if dimensions else 'unpaired'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rtl', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('--lhd', default='lhd')
    parser.add_argument('--wide', type=Path, required=True, help='LiveHD emitted WideSystem.v')
    parser.add_argument('--check', type=Path, help='reject changes to the specified groups.csv baseline')
    args = parser.parse_args()
    if args.check and args.check.resolve() == (args.work / 'groups.csv').resolve():
        parser.error('Use a separate directory for the baseline')
    args.work.mkdir(parents=True, exist_ok=True)

    def save(name, rows):
        with (args.work / (name+'.csv')).open('w') as dst:
            w = csv.writer(dst, lineterminator='\n')
            w.writerow(HEADER)
            w.writerows(rows)

    original = list(stock(args.rtl, args.work, args.lhd))
    save('stock', original)
    translated = list(pyrope(args.wide))
    for design in (original, translated):
        paths = [r[1] for r in design]
        if len(set(paths)) != len(paths):
            raise ValueError(f'Duplicate instance paths in {design[0][0]}')
    save('pyrope', translated)
    compare(original + translated, args.work)
    print(f'{len(original)} stock RAMs, {len(translated)} Pyrope arrays')
    print((args.work / 'comparison.csv').read_text())
    if args.check and args.check.read_bytes() != (args.work / 'groups.csv').read_bytes():
        raise SystemExit(f'Memory inventory changed. Compare {args.check} with {args.work}/groups.csv')


if __name__ == '__main__':
    main()
