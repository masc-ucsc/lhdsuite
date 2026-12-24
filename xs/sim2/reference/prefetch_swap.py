"""Pinned FTQ prefetch queue ports and a mixture of same and different page accesses."""


def connect(bind, fields, join, wires):
    def vector(key, n, prefix, suffix):
        bind(key, join(*(f'io_{prefix}_{i}_{suffix}' for i in reversed(range(n)))))

    vector('valid', 3, 'enq', 'valid')
    vector('addr', 3, 'enq', 'bits_vAddr_addr')
    vector('predicted', 2, 'fdip_entries', 'valid')
    vector('start', 2, 'fdip_entries', 'bits_startPc_addr')
    vector('position', 2, 'fdip_entries', 'bits_endPosition')
    # Software prefetch producers cannot retry. Chisel prunes the ready pins.
    bind('ready', '')
    fields('', 'io_', dict(distance='fdip_distance', accept='deq_ready', offer='deq_valid',
                           pairing='deq_bits_twoPrefetchCase_value', numFdip='deq_bits_numFdip'))
    for i in range(2):
        fields(f'req.{i}.', f'io_deq_bits_req_{i}_',
               dict(pc='startVAddr_addr', nextLine='nextLineVAddr_addr', crosses='isCrossLine',
                    index='vSetIdx_0', second='vSetIdx_1', software='source_value'))
    wires.append('  wire _GEN_8;')
    bind('fault', '_GEN_8')


def traffic(rng, cycle):
    # Exercise all four two-fetch cases and the distance threshold.
    page = rng.choice((0, 0x40000000, (1 << 50)-2048, rng.getrandbits(39) << 11))
    line = rng.randrange(64)
    start = page + (line << 5)
    values = {'io_deq_ready': int(rng.randrange(4) != 0),
              'io_fdip_distance': rng.choice((0, 1, 2, 3, 63, rng.randrange(64)))}
    for i in range(2):
        prefix = f'io_fdip_entries_{i}_'
        step = 0 if not i else rng.choice((0, 1, -1, 2, rng.randrange(128)))
        pc = (start + (step << 5) + 16*rng.randrange(2)) % (1 << 50)
        values[prefix+'valid'] = int(rng.randrange(3) != 0 and cycle % 128 < 112)
        values[prefix+'bits_startPc_addr'] = pc
        values[prefix+'bits_endPosition'] = rng.randrange(32)
    for i in range(3):
        prefix = f'io_enq_{i}_'
        values[prefix+'valid'] = int(not rng.randrange(3) and cycle % 128 < 110)
        values[prefix+'bits_vAddr_addr'] = rng.choice((rng.getrandbits(50), rng.randrange(2048),
                                                      page+rng.randrange(2048)))
    return values
