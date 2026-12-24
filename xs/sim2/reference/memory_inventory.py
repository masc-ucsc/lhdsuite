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
    children = {kind: INSTANCE.findall(text) for kind, text in bodies.items()}
    def visit(module, path):
        yield path, module
        for kind, name in children[module]:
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
    register_files(bodies, work)
    leaves = {kind for kind, text in bodies.items() if RAM.search(text)}
    found = [(path, kind) for path, kind in reachable(bodies, "SimTop") if kind in leaves]
    names = sorted({name for path, name in found})
    if leaves != set(names):
        raise ValueError(f"Unreachable memory definitions: {leaves - set(names)}")
    if not names:
        raise ValueError('No FIRRTL RAMs reachable from SimTop')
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


SOC = 'SimTop.cpu.l_soc.'
TILE = SOC + 'core_with_l2.'
CORE = TILE + 'core.'
LLC = SOC + 'chi_openllc_opt.'
SCOPES = [('XSCore', CORE), ('XSTile', TILE), ('OpenLLC', LLC), ('XSTop', SOC), ('SimTop', 'SimTop.')]
MBIST = {'Frontend': CORE + 'frontend.', 'MemBlk': CORE + 'memBlock.', 'L2': TILE + 'l2top.'}


def scope(path):
    return next((name, path[len(prefix):]) for name, prefix in SCOPES if path.startswith(prefix))


def coverage(rows, work):
    with (work / 'coverage.csv').open('w') as dst:
        out = csv.writer(dst, lineterminator='\n')
        out.writerow(['scope', 'exclusive', 'inclusive', 'inclusive_definitions', 'inclusive_bits'])
        for name, prefix in SCOPES + [('WideSystem', 'WideSystem.')]:
            subset = [r for r in rows if r[1].startswith(prefix)]
            exclusive = sum(r[0] == 'pyrope' or scope(r[1])[0] == name for r in subset)
            out.writerow([name, exclusive, len(subset),
                          len({r[2] for r in subset}) if name != 'WideSystem' else '',
                          sum(r[3]*r[4] for r in subset)])


def mbist(root, rows, work):
    """Cross-check macro counts by block, dimensions and source RW ports."""
    unique = {}
    nodes = Counter()
    macro = re.compile(r'sram_array_(\d+)p(\d+)x(\d+)m(\d+)s\d+h\d+l(\d+)b_(.*)\.sv')
    for unit in MBIST:
        with (root / f'Mbist{unit}.csv').open() as src:
            for row in list(csv.reader(src))[3:]:
                if not row:
                    continue
                name, kind = row[:2]
                match = macro.fullmatch(kind)
                if not match:
                    raise ValueError(kind)
                ports, depth, bits, mask, latency = map(int, match.groups()[:5])
                key = unit, re.sub(r'_node\d+$', '', name)
                shape = unit, depth, bits, ports, match[6], mask, latency
                if unique.setdefault(key, shape) != shape:
                    raise ValueError(f'Conflicting MBIST nodes for {key}')
                nodes[key] += 1
    expected = Counter(shape[:4] for shape in unique.values())
    actual = Counter()
    for r in rows:
        if r[1].startswith(TILE) and r[2].startswith('array_'):
            unit, = [k for k, prefix in MBIST.items() if r[1].startswith(prefix)]
            if r[5] or r[6]:
                raise ValueError(r)
            actual[unit, r[3], r[4], r[7]] += 1
    if expected != actual:
        raise ValueError(f'MBIST only {expected-actual}, RTL only {actual-expected}')
    counts = Counter(unique.values())
    totals = Counter()
    for key, shape in unique.items():
        totals[shape] += nodes[key]
    with (work / 'mbist.csv').open('w') as dst:
        out = csv.writer(dst, lineterminator='\n')
        out.writerow(['block', 'depth', 'bits', 'RW', 'macro', 'mask_bits_per_lane', 'latency', 'arrays', 'test_nodes'])
        for shape, n in sorted(counts.items()):
            out.writerow([*shape, n, totals[shape]])


def register_files(bodies, work):
    # These physical files are individual registers, outside FIRRTL Memory[].
    with (work / 'registers.csv').open('w') as dst:
        out = csv.writer(dst, lineterminator='\n')
        out.writerow(['path', 'module', 'index_span', 'stored_rows', 'bits', 'read_ports', 'read_addresses', 'write_ports'])
        for path, kind in reachable(bodies, 'SimTop'):
            if not re.fullmatch(r'(?:Int|Fp|Vf|Vl)RegFile(?:_\d+)?', kind):
                continue
            body = bodies[kind]
            entries = re.findall(r'\breg\s+\[(\d+):0\]\s+mem_(\d+);', body)
            bits, = {int(width)+1 for width, _ in entries}
            ports = re.findall(r'\bio_(read|write)Ports_(\d+)_addr(?:_\d+)?\b', body.split(');', 1)[0])
            read = [index for mode, index in ports if mode == 'read']
            writes = {index for mode, index in ports if mode == 'write'}
            if not read or not writes:
                raise ValueError(kind)
            out.writerow([path, kind, max(int(i) for _, i in entries)+1, len(entries), bits,
                          len(set(read)), len(read), len(writes)])


def group(row):
    design, path, module = row[:3]
    for label, (original, translated) in PAIRS.items():
        if (original if design == 'stock' else translated) in path:
            if design == 'pyrope' and label.startswith('L2') and '.cache.l2.' not in path:
                continue
            return label
    if design == 'stock':
        block, suffix = scope(path)
        parts = suffix.split('.inner_')[-1].split('.')
        return 'stock/' + block + '/' + re.sub(r'_\d+(?=\.|$)', '', '.'.join(parts[:2]))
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
        for name in [*PAIRS, *sorted({group(row) for row in rows} - PAIRS.keys())]:
            def histogram(design, fields):
                return Counter(tuple(r[i] for i in fields) for r in rows
                               if r[0] == design and group(r) == name)

            def sizes(design):
                return ' + '.join(f'{n}x{d}x{w}' for (d, w), n in sorted(histogram(design, [3, 4]).items()))

            a, b = sizes('stock'), sizes('pyrope')
            if name not in PAIRS:
                out.writerow([name, a, b, 'unmapped', 'unpaired', 'unpaired'])
                continue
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
    parser.add_argument('--mbist', type=Path, help='check the three Mbist*.csv files in this directory')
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
    coverage(original + translated, args.work)
    if args.mbist:
        mbist(args.mbist, original, args.work)
    compare(original + translated, args.work)
    print(f'{len(original)} stock RAMs, {len(translated)} Pyrope arrays')
    print((args.work / 'coverage.csv').read_text())
    if args.check and args.check.read_bytes() != (args.work / 'groups.csv').read_bytes():
        raise SystemExit(f'Memory inventory changed. Compare {args.check} with {args.work}/groups.csv')


if __name__ == '__main__':
    main()
