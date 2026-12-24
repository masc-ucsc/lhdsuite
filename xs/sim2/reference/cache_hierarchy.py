"""Rebuild the pinned cache hierarchy through Pyrope, then link manual replacements.

The generated remainder stays in the work directory. Neither simulator is
given the other implementation of a replaced controller.
"""
import re
import subprocess

ROOTS = ('ICache', 'DCache', 'Slice', 'MissQueue', 'MSHR', 'MSHRCtl', 'MainPipe_1')


def expose_storage(stock, header, memory, interface):
    """Cut the Slice/DataStorage wires without synthesizing the MBIST clock mux.

    The parent sees extra pins. The wrapper rejoins each wire to its original
    pin on the separately compiled Pyrope DataStorage and its physical SRAMs.
    """
    child = re.search(r'^  DataStorage dataStorage \(.*?^  \);', stock, re.M | re.S)[0]
    connections = dict(re.findall(r'\.(\w+)\s+\((\w+)\)', child))
    _, inputs, outputs = interface(memory, 'DataStorage')
    if connections.keys() != inputs.keys() | outputs.keys():
        raise ValueError("unrecognized Slice data array wiring")
    ports, nets, assigns, links = [], [], [], []
    for pin, signal in connections.items():
        if pin in ('clock', 'reset'):
            links.append(f'.{pin}({pin})')
            continue
        src = pin in outputs
        bits = (outputs if src else inputs)[pin].width
        width = f'[{bits-1}:0] ' if bits > 1 else ''
        net = 'arrayLink_'+pin
        ports.append(('input ' if src else 'output ')+width+net)
        assigns.append(f'assign {signal} = {net};' if src else f'assign {net} = {signal};')
        nets.append(f'  wire {width}{net};')
        links.append(f'.{pin}({net})')
    cut = header[:-3]+',\n  '+',\n  '.join(ports)+'\n);'
    src = stock.replace(header, cut, 1).replace(child, '\n'.join(assigns), 1)
    wrapper = '\n'.join([header, *nets, '  SliceLogic logicImpl (.*);',
                         '  DataStorage dataStorage ('+',\n    '.join(links)+');', 'endmodule', ''])
    return src, wrapper


def translate(top, rtl, work, lhd, interface):
    """Use both compilers. Only .prp sources enter the second compilation."""
    root = rtl/f'{top}.sv'
    wrapper = ''
    if top == 'Slice':
        text = root.read_text()
        source, wrapper = expose_storage(text, interface(text, top)[0], (rtl/'DataStorage.sv').read_text(), interface)
        root = work/'SliceCut.sv'
        root.write_text(source)
    files = {top: root}
    pending = [root]
    while pending:
        path = pending.pop()
        for module in re.findall(r'^  (\w+) \w+ \($', path.read_text(), re.M):
            if module not in files and module != 'wire':
                files[module] = rtl/f'{module}.sv'
                pending.append(files[module])
    folder = work/'prp'
    target = work/f'{top}.v'
    # Keep combinational replacement boundaries even on a warm build.
    for phase, args in [
        ('sv', ['--reader', 'slang', *sorted(files.values()), '--emit-dir', f'pyrope:{folder}/']),
        ('pyrope', ['--set', 'compile.upass.inline=false', *(folder/f'{name}.prp' for name in sorted(files)), '--emit', target]),
    ]:
        with (work/f'{phase}.log').open('w') as log:
            subprocess.run([lhd, 'compile', *args, '--top', top, '--workdir', work/phase, '--diag-fmt', 'pretty'],
                           stdout=log, stderr=subprocess.STDOUT, check=True)
    print(f'{top} translated {len(files)} modules through {folder}', flush=True)
    return target, wrapper


REPLACEMENTS = {
    'ICache': ('ICacheMainPipe', 'ICachePrefetchPipe', 'ICacheMissUnit', 'ICacheDataArray', 'ICacheMetaArray'),
    'MissQueue': ('MissEntry', 'CMOUnit'),
    'DCache': ('MissEntry', 'CMOUnit', 'DCacheEccCorrect', 'DCacheEccDetect', 'DCacheEccDetect_160'),
    'Slice': ('Directory', 'MSHRSelector', 'SourceB'),
    'MSHRCtl': ('MSHRSelector', 'SourceB'),
}


def bridge(generated, module, target, rtl, interface):
    """Reassemble vectors scalarized into .eN pins by the SV reader."""
    header, inputs, outputs = interface(generated, module)
    _, before, after = interface((rtl/f'{target}.sv').read_text(), target)
    connections = []
    for pins, original in ((inputs, before), (outputs, after)):
        for name, pin in original.items():
            if name in pins:
                if pins.pop(name).width != pin.width:
                    raise ValueError((module, name, pin.width))
                net = name
            else:
                bits = [f'{name}.e{i}' for i in reversed(range(pin.width))]
                if not all(pins.pop(bit).width == 1 for bit in bits):
                    raise ValueError((module, name, bits))
                net = '{' + ', '.join('\\'+b+' ' for b in bits) + '}'
            connections.append(f'    .{name}({net})')
        if pins:
            raise ValueError((module, pins.keys()))
    return '\n'.join([header, f'  {target} manual(', ',\n'.join(connections), '  );', 'endmodule'])


def link(top, generated, wrapper, work, rtl, livehd, lhd, interface, emit, namespace):
    """Share one Pyrope implementation across all specialized child instances."""
    # Namespace the generated modules first. This also isolates any unused
    # SRAM models from the physical macros linked by a manual wrapper.
    prefix = f'XsPrp{top}_'
    text = namespace(generated, top).replace(f'module {prefix}{top}(', f'module {top}(', 1)
    children = []
    for name in REPLACEMENTS.get(top, ()):
        pattern = rf'^module ({prefix}{name}(?:__k[0-9a-f]+)?)\(.*?^endmodule'
        text, n = re.subn(pattern, lambda m: bridge(m[0], m[1], name, rtl, interface), text, flags=re.M | re.S)
        if n == 0:
            raise ValueError(f'no {name} in generated {top}')
        children.append(emit(name, work, rtl, livehd, lhd).read_text())
    if wrapper:
        text = text.replace('module Slice(', 'module SliceLogic(', 1)
        children.extend((wrapper, emit('DataStorage', work, rtl, livehd, lhd).read_text()))
    return '\n'.join([text, *children])
