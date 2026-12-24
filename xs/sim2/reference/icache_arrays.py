"""ICache array controls using the stock SRAM banks on both sides."""
import re

ARRAYS = ('ICacheDataArray', 'ICacheMetaArray')


def controls(block):
    """Observe every address and mask, even when reading identical SRAM data."""
    data = block == ARRAYS[0]
    for b in range(8 if data else 2):
        prefix = f'banks_{b}.io_'
        yield prefix+'read_req_valid', 1
        yield prefix+'write_req_valid', 1
        if data:
            yield prefix+'read_req_bits_waymask', 4
            for w in range(4):
                yield prefix+f'read_req_bits_setIdx_{w}', 8
        else:
            yield prefix+'read_req_bits_setIdx', 7
            yield prefix+'write_req_bits_setIdx', 7


def connect(block, stock, bind, fields, join, wires, used):
    data = block == ARRAYS[0]
    n = 8 if data else 2
    # MBIST, memory control and clock wires cross this boundary untouched.
    used.add('reset')
    fields('', 'io_', dict(accept='read_req_ready', ready='write_req_ready', read='read_req_valid'))
    wires.extend([f'  wire [{n-1}:0] enable, rd, wr;',
                  '  wire [255:0] addresses;' if data else '  wire [13:0] addresses;',
                  '  wire [31:0] masks;' if data else '  wire [1:0] update; wire [6:0] row;'])
    for key, net in [('enable', 'enable'), ('index', 'addresses'), ('readReady', 'rd'), ('writeReady', 'wr')]:
        bind(key, net)
    if data:
        bind('mask', 'masks')
        bind('second', 'io_read_req_bits_1_valid')
        for key, name in [('banks', 'bankSel'), ('sets', 'vSetIdx'), ('ways', 'waymask')]:
            bind(key, join(*(f'io_read_req_bits_{i//2}_bits_{name}_{i%2}' for i in reversed(range(4)))))
        bind('response', join(*(f'io_read_resp_{i//8}_{field}_{i%8}' for i in reversed(range(16))
                                for field in ('codes', 'datas'))))
    else:
        fields('', 'io_', dict(second='read_req_bits_isDoubleLine', write='write_req_valid', dest='write_req_bits_vSetIdx'))
        bind('sets', join('io_read_req_bits_vSetIdx_1', 'io_read_req_bits_vSetIdx_0'))
        bind('update', 'update')
        bind('row', 'row')
        bind('response', join(*(f'io_read_resp_entries_{i//4}_{i%4}_'+field for i in reversed(range(8))
                                for field in ('valid', 'bits_meta_phyTag', 'bits_meta_maybeRvcMap', 'bits_code'))))

    buses = []
    for b in range(n):
        module = 'ICacheDataBank' if data else 'ICacheMetaInterleavedBank'
        if b:
            module += f'_{b}'
        instance = f'{module} banks_{b}'
        body = stock.split(instance+' (', 1)[1].split('  );', 1)[0]
        ports = dict(clock='clock', reset='reset', io_read_req_ready=f'rd[{b}]', io_write_req_ready=f'wr[{b}]',
                     io_read_req_valid=f'enable[{b}]', io_write_req_bits_waymask='io_write_req_bits_waymask')
        # Keep only the direct pin-to-pin test connections from the bank.
        for key, value in re.findall(r'\.((?:boreChildrenBd|sigFromSrams)_\w+)\s+\((\w+)\)', body):
            ports[key] = value
        if data:
            ports.update(io_read_req_bits_waymask=f'masks[{4*b}+:4]', io_write_req_valid='io_write_req_valid',
                         io_write_req_bits_setIdx='io_write_req_bits_vSetIdx')
            for suffix in ('code', 'data'):
                ports['io_write_req_bits_entry_'+suffix] = f'io_write_req_bits_entries_{b}_'+suffix
        else:
            ports.update(io_read_req_bits_setIdx=f'addresses[{7*b}+:7]', io_write_req_valid=f'update[{b}]',
                         io_write_req_bits_setIdx='row', io_flushAll='io_flushAll')
            for suffix in ('meta_phyTag', 'meta_maybeRvcMap', 'code'):
                pin = 'io_write_req_bits_entry_'+suffix
                ports[pin] = pin
        used.update(v for v in ports.values() if v.startswith(('io_', 'boreChildrenBd_', 'sigFromSrams_')))
        for w in range(4):
            if data:
                ports[f'io_read_req_bits_setIdx_{w}'] = f'addresses[{8*(4*b+w)}+:8]'
            layout = [('data', 64), ('code', 1)] if data else [
                ('bits_code', 1), ('bits_meta_maybeRvcMap', 32), ('bits_meta_phyTag', 36), ('valid', 1)]
            for name, bits in layout:
                net = f'entry_{b}_{w}_{name}'
                wires.append(f'  wire [{bits-1}:0] {net};')
                ports[f'io_read_resp_entries_{w}_{name}'] = net
                buses.append(net)
        wires.extend([f'  {instance} (', ',\n'.join(f'    .{k}({v})' for k, v in ports.items()), '  );'])
    bind('entries', join(*reversed(buses)))

def traffic(rng, inputs, block):
    # Hold test and auxiliary clock pins inactive. Exercise both owners,
    # bank conflicts, writes, idle cycles and interleaved set wrap.
    v = {name: rng.getrandbits(p.width) for name, p in inputs.items() if name.startswith('io_')}
    v['io_write_req_valid'] = int(not rng.randrange(4))
    v['io_read_req_valid'] = int(rng.randrange(4) != 0)
    v['io_write_req_bits_waymask'] = 1 << rng.randrange(4)
    base = rng.choice((255, rng.randrange(256), rng.randrange(8)))
    v['io_write_req_bits_vSetIdx'] = rng.choice((rng.randrange(256), rng.randrange(8)))
    if block == ARRAYS[0]:
        for i in range(2):
            root = f'io_read_req_bits_{i}_bits_'
            mask = rng.randrange(256)
            v[root+'bankSel_0'] = mask
            v[root+'bankSel_1'] &= ~mask
            for j in range(2):
                v[root+f'vSetIdx_{j}'] = (base+j) % 256
                v[root+f'waymask_{j}'] = 1 << (2*i+rng.randrange(2))
    else:
        v['io_read_req_bits_vSetIdx_0'] = base
        v['io_read_req_bits_vSetIdx_1'] = (base+1) % 256
        v['io_flushAll'] = int(not rng.randrange(113))
    return v
