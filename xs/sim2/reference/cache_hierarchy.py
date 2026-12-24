"""Rebuild the pinned cache hierarchy through Pyrope, then link manual replacements.

The generated remainder stays in the work directory. Neither simulator is
given the other implementation of a replaced controller.
"""
import re
import subprocess

ROOTS = ('NewLoadUnit', 'LoadQueueReplay', 'ICache', 'DCache', 'Slice', 'MissQueue', 'MSHR', 'MSHRCtl', 'MainPipe_1')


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
    'NewLoadUnit': ('LoadUnitS2', 'LoadUnitS3'),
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


def probe_sequence(inputs, outputs, pack, pack_width, compare, work, count=128):
    """Exercise a clean exclusive fill and snoop on successive sets of bank zero."""
    # Allow the full directory reset sweep before allocating. Only one
    # request is outstanding so the first MSHR and grant ID are always zero.
    start, period = 2100, 80
    data = bytearray()
    for cycle in range(start + count*period):
        values = dict(io_in_b_ready=1, io_in_d_ready=1, io_out_tx_req_ready=1,
                      io_out_tx_rsp_ready=1, io_out_tx_dat_ready=1,
                      io_l1Hint_ready=1, io_prefetch_resp_ready=1)
        if cycle < 4:
            values = {'reset': 1}
        elif cycle >= start:
            index, phase = divmod(cycle-start, period)
            addr = 0x80000000 + index*256
            if phase == 0:  # AcquireBlock NtoT
                values.update(io_in_a_valid=1, io_in_a_bits_opcode=6, io_in_a_bits_param=1,
                              io_in_a_bits_size=6, io_in_a_bits_address=addr)
            elif phase in (16, 17):  # CompData UC
                values.update(io_out_rx_dat_valid=1, io_out_rx_dat_bits_opcode=4, io_out_rx_dat_bits_resp=2,
                              io_out_rx_dat_bits_dataID=2*(phase-16), io_out_rx_dat_bits_dataCheck=0xffffffff)
            elif phase == 30:
                values['io_in_e_valid'] = 1
            elif phase == 40:  # SnpUnique uses eight-byte address units.
                values.update(io_out_rx_snp_valid=1, io_out_rx_snp_bits_opcode=7, io_out_rx_snp_bits_addr=addr >> 3)
            elif phase == 57:  # ProbeAck TtoN
                values.update(io_in_c_valid=1, io_in_c_bits_opcode=4, io_in_c_bits_param=1,
                              io_in_c_bits_size=6, io_in_c_bits_address=addr)
        data.extend(pack(inputs, values))

    ref, got = [subprocess.check_output([work/k/'VReplay'], input=data) for k in ('reference', 'candidate')]
    metrics = compare(outputs, ref, got, 'Slice')
    width = 4*pack_width(outputs)
    for i in range(count):
        addr = 0x80000000 + i*256
        for phase, expected in (
            (0, dict(io_in_a_ready=1)),
            (4, dict(io_out_tx_req_valid=1, io_out_tx_req_bits_addr=addr, io_out_tx_req_bits_txnID=0)),
            (22, dict(io_in_d_valid=1, io_in_d_bits_opcode=5, io_in_d_bits_sink=0)),
            (23, dict(io_in_d_valid=1, io_in_d_bits_opcode=5, io_in_d_bits_sink=0)),
            (40, dict(io_out_rx_snp_ready=1)),
            (45, dict(io_in_b_valid=1, io_in_b_bits_param=2, io_in_b_bits_address=addr >> 2)),
            (46, dict(io_error_valid=1, io_error_bits_valid=0)),
            (57, dict(io_in_c_ready=1)),
            (62, dict(io_out_tx_rsp_valid=1, io_out_tx_rsp_bits_opcode=1)),
        ):
            offset = (start + i*period + phase)*width
            word = int.from_bytes(ref[offset:offset+width], 'little')
            for name, value in expected.items():
                if outputs[name].get(word) != value:
                    raise ValueError(f"Unexpected {name} on set {i} at phase {phase}")
    if metrics['io_in_b_valid'] != count or metrics['io_in_d_valid'] != 2*count:
        raise ValueError(f"Unexpected probe or grant count: {metrics}")
    print(f"Slice directed replay passed {count} probes in {metrics['cycles']} post-reset cycles")
