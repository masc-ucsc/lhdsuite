"""XSCache DataStorage with the original gated SRAMs and MBIST wires."""
import re


def controls():
    for b in range(2):
        for key, width in [('en', 1), ('r_req_valid', 1), ('w_req_valid', 1), ('r_req_bits_setIdx', 12),
                           ('w_req_bits_setIdx', 12), ('w_req_bits_data_0_data', 548)]:
            yield f'arrays_{b}.io_{key}', width


def connect(stock, bind, fields, wires, used):
    fields('', 'io_', dict(enable='en', valid='req_valid', write='req_bits_wen', way='req_bits_way',
                           index='req_bits_set', data='wdata_data', read='rdata_data', error='error'))
    wires.extend(['  wire [1:0] launch, rd, wr;', '  wire [23:0] address;', '  wire [1095:0] payload, returned;'])
    for key in ('launch', 'rd', 'wr', 'address', 'payload', 'returned'):
        bind(key, key)
    # Reuse only the memory-test harness. No functional signals in these wires.
    mbist = re.findall(r'^  wire [^;]*?\b(?:childBd_\w+|bd_\w+)(?: = boreChildrenBd_bore_\w+)?;$', stock, re.M)
    mbist += re.findall(r'^  assign boreChildrenBd_bore_\w+ = bd_\w+;$', stock, re.M)
    mbist.append(re.search(r'^  L2DataStorage(?:_[123])? mbistPl \(.*?^  \);', stock, re.M | re.S)[0])
    used.update(re.findall(r'\bboreChildrenBd_bore_\w+', '\n'.join(mbist)))
    wires.extend(mbist)
    for b in range(2):
        module = re.search(rf"^  (GatedSplittedSRAM(?:_\d+)?) arrays_{b} ", stock, re.M)[1]
        instance = f'{module} arrays_{b}'
        body = stock.split(instance+' (', 1)[1].split('  );', 1)[0]
        ports = dict(clock='clock', reset='reset', io_en=f'launch[{b}]',
                     io_r_req_valid=f'rd[{b}]', io_w_req_valid=f'wr[{b}]',
                     io_r_req_bits_setIdx=f'address[{12*b}+:12]', io_w_req_bits_setIdx=f'address[{12*b}+:12]',
                     io_r_resp_data_0_data=f'returned[{548*b}+:548]', io_w_req_bits_data_0_data=f'payload[{548*b}+:548]')
        for key, val in re.findall(r'\.((?:boreChildrenBd|sigFromSrams)_\w+)\s+\((\w+)\)', body):
            ports[key] = val
            if val.startswith('sigFromSrams_'):
                used.add(val)
        wires.extend([f'  {instance} (', ',\n'.join(f'    .{k}({v})' for k, v in ports.items()), '  );'])


class Traffic:
    def __init__(self, rng):
        self.rng = rng
        self.previous = None
        self.written = [[], []]

    def drive(self):
        rng = self.rng
        valid = int(rng.randrange(5) != 0)
        bank = 1-self.previous if self.previous is not None else rng.randrange(2)
        self.previous = bank if valid else None
        write = rng.randrange(2)
        addr = rng.getrandbits(12)*2 + bank
        if valid and write:
            self.written[bank].append(addr)
        elif self.written[bank] and rng.randrange(4):
            addr = rng.choice(self.written[bank])
        return dict(io_en=valid, io_req_valid=valid, io_req_bits_wen=write, io_req_bits_way=addr >> 10,
                    io_req_bits_set=addr % 1024, io_wdata_data=rng.getrandbits(512))
