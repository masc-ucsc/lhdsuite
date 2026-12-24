"""DefaultConfig instruction buffer pin mapping and packet generator."""

# SimTop uses these wires for assertion logging across the block boundary.
CHECKS = ['_GEN', '_GEN_0'] + [f'_GEN_{n}' for n in (*range(29, 124, 2), 124, 125, 127, 129, 130)]
PACKET = 'io_in_bits_'
BACK = 'io_fromBackend_'
VTYPE = ('illegal', 'vma', 'vta', 'vsew', 'vlmul')


def connect(bind, fields, join, pair, wires, used):
    def drive(name, value):
        used.add(name)
        wires.append(f'  assign {name} = {value};')

    def vtype(prefix):
        return join(*(prefix+key for key in VTYPE))

    fields('', 'io_', dict(flush='flush', accept='fromBackend_decodeCanAccept', resuming='fromBackend_resumingVType',
                           ready='in_ready', empty='empty', present='in_valid'))
    fields('', PACKET, dict(mask='valid', enq='enqEnable', prior='prevInstrCount', faultMask='exceptionMask'))
    fields('fault.', PACKET, dict(kind='exceptionType_value', crossPage='exceptionCrossPage',
                                  backend='isBackendException', satpFlush='hasSatpFlush'))
    bind('ptr', pair(PACKET+'prevIBufEnqPtr_'))
    for i in range(36):
        key = f'fetch.{i}.'
        fields(key, PACKET, dict(inst=f'instrs_{i}', foldpc=f'foldpc_{i}', rvc=f'isRvc_{i}',
                                 endOffset=f'instrEndOffset_{i}_offset', trigger=f'triggered_{i}'))
        bind(key+'pc', join(PACKET+f'pc_{i}_addr', "1'b0"))
        bind(key+'ftq', pair(PACKET+f'ftqPtr_{i}_'))
        bind(key+'predTaken', PACKET+f'instrEndOffset_{i}_predTaken' if i < 35 else "1'b0")
        bind(key+'predTarget', "64'b0")
        bind(key+'last', "1'b0")
    fields('control.', BACK, dict(setVl='commitVType_hasVsetvl', commit='commitVType_vtype_valid',
                                  walk='walkVType_valid', toArch='walkToArchVType'))
    bind('control.fromVl', vtype(BACK+'vsetvlVType_'))
    bind('control.committed', vtype(BACK+'commitVType_vtype_bits_'))
    bind('control.walked', vtype(BACK+'walkVType_bits_'))
    bind('valid', join(*(f'io_out_{i}_valid' for i in reversed(range(8)))))
    for i in range(8):
        key = f'lanes.{i}.'
        dst = f'io_out_{i}_bits_'
        fields(key+'entry.', dst, dict(inst='instr', pc='pc', foldpc='foldpc', rvc='isRvc',
                                       predTaken='predTaken', endOffset='ftqOffset', trigger='trigger'))
        bind(key+'entry.ftq', pair(dst+'ftqPtr_'))
        bind(key+'entry.last', '')
        bind(key+'entry.predTarget', '')
        bind(key+'before', vtype(dst+'specvtype_'))
        bind(key+'after', vtype(dst+'vtype_'))
        fields(key+'fault.', dst, dict(backend='backendException', crossPage='crossPageIPFFix'))
        wires.extend([f'  wire [2:0] kind{i};', f'  wire satp{i};'])
        bind(key+'fault.kind', f'kind{i}')
        bind(key+'fault.satpFlush', f'satp{i}')
        for code, cause in enumerate((12, 20, 1, 2, 19), 1):
            drive(dst+f'exceptionVec_{cause}', f"kind{i} == 3'd{code}")
        drive(dst+'satpFlushFirstFetchFault', f'satp{i} & (|kind{i})')
        # The last lane has no sequence output in DefaultConfig.
        if i < 7:
            drive(dst+'debug_seqNum_seqNum', "56'b0")
    wires.extend(['  wire [11:0] eventsOut;', f'  wire [{len(CHECKS)-1}:0] monitors;'])
    bind('perf', 'eventsOut')
    bind('checks', 'monitors')
    for i, part in enumerate([*range(7), '10:7', 11]):
        padding = 2 if i == 7 else 5
        drive(f'io_perf_{i}_value', join(f"{padding}'b0", f'eventsOut[{part}]'))
    for i, name in enumerate(CHECKS):
        wires.append(f'  wire {name} = monitors[{i}];')


def backend(rng, values, inputs):
    values.update({n: rng.getrandbits(pin.width) for n, pin in inputs.items() if n.startswith(BACK)})
    values[BACK+'decodeCanAccept'] = int(rng.randrange(10) < 7)
    values[BACK+'resumingVType'] = int(not rng.randrange(13))
    for field in ('walkToArchVType', 'walkVType_valid', 'commitVType_hasVsetvl', 'commitVType_vtype_valid'):
        values[BACK+field] = int(not rng.randrange(17))


class Traffic:
    """Hold each bank-aligned packet until accepted or flushed."""

    def __init__(self, rng, inputs):
        self.rng = rng
        self.ptr = 0
        self.held = None
        self.next_size = 0
        self.pins = [(n, p.width) for n, p in inputs.items() if n.startswith(PACKET)]
        self.backend_inputs = {n: p for n, p in inputs.items() if n.startswith(BACK)}

    def drive(self):
        rng = self.rng
        if self.held is None:
            self.size = self.next_size
            self.next_size = rng.choice((0, 0, 1, 2, 7, 8, 9, 15, 32, rng.randrange(33)))
            p = {n: rng.getrandbits(w) for n, w in self.pins}
            first = self.ptr % 4
            p[PACKET+'prevIBufEnqPtr_value'] = self.ptr % 48
            p[PACKET+'prevIBufEnqPtr_flag'] = self.ptr // 48
            p[PACKET+'enqEnable'] = ((1 << self.size)-1) << first
            # A prediction correction can discard the final instructions.
            length = rng.randint(self.size, 32) if rng.randrange(4) == 0 else self.size
            p[PACKET+'valid'] = ((1 << length)-1) << first
            fault = rng.randint(1, 5) if self.size and not rng.randrange(5) else 0
            p[PACKET+'exceptionType_value'] = fault
            p[PACKET+'exceptionMask'] = 1 << (first+rng.randrange(self.size)) if fault else 0
            for i in range(first, first+self.size):
                if rng.randrange(16) == 0:
                    form = rng.choice((0, 0xc0000000, 0x80000000))
                    kind = 0 if form == 0x80000000 else rng.getrandbits(9)
                    p[PACKET+f'instrs_{i}'] = form | (kind << 20) | rng.choice((0, 0x80, 0x8000)) | 0x7057
            self.held = p

        values = self.held.copy()
        values['io_in_valid'] = int(self.size != 0)
        # The estimate precedes prediction correction. Bound either packet
        # until we know whether S3 can advance this cycle.
        values[PACKET+'prevInstrCount'] = max(self.size, self.next_size)
        values['io_flush'] = int(not rng.randrange(43))
        backend(rng, values, self.backend_inputs)
        return values

    def advance(self, values, ready):
        if values.get('io_flush'):
            self.ptr = 0
            self.held = None
        elif self.held is not None and (ready or not self.size):
            self.ptr = (self.ptr+self.size) % 96
            self.held = None
