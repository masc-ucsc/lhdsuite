"""Trace DefaultConfig L2 S3 requests, D-cache miss slots, hints and load retries."""
from forward_probe import PREFIX, main
from replay_probe import probe as replay


def probe(header):
    tile = PREFIX.split('core__DOT__memBlock')[0]
    groups = [replay(header).removesuffix('}')]

    def signal(field):
        if field + ';' not in header:
            raise ValueError(f'Expected signal {field}')
        return f'static_cast<unsigned long long>(rootp->{field})'

    def emit(label, valid, fields):
        values = ', '.join(map(signal, fields))
        fmt = ' '.join(['%llx'] * len(fields))
        groups.append(f'if ({signal(valid)}) fprintf(stderr, "{label} %u {fmt}\\n", cycle, {values});')

    for bank in range(4):
        base = tile + f'l2top__DOT__inner_l2cache__DOT__slices_{bank}__DOT__'
        fabric = tile + f"l2top__DOT__inner_l1_l2_fabric__DOT__"
        queue = f"arbitrationOutputs_{bank}_1_d_q"
        transfer = fabric + queue + "__DOT__do_"
        emit(f"DFIFO {bank}", fabric + "_" + queue + "_io_deq_valid",
             [transfer + "enq", transfer + "deq", fabric + "_" + queue + "_io_deq_bits_opcode"])
        emit(f"DQUEUE {bank}", transfer + "enq", [transfer + "deq"])
        emit(f"SOURCED {bank}", base + "_mainPipe_io_toSourceD_valid", [transfer + "enq"])
        task = base + 'mainPipe__DOT__task_s3_'
        alloc = base + '_mainPipe_io_toMSHRCtl_mshr_alloc_s3_'
        emit(f'L2S3 {bank}', task + 'valid',
             [task + 'bits_' + f for f in ('tag', 'set', 'channel', 'opcode', 'sourceId',
                                           'mshrTask', 'reqSource', 'needHint')] +
             [alloc + 'valid', alloc + 'bits_dirResult_hit'])
    for channel in range(2):
        hint = PREFIX + f'inner_l2_hint_2_{channel}_'
        emit(f'HINT {channel}', hint + 'valid', [hint + 'bits_sourceId', hint + 'bits_isKeyword'])
        acq = tile + f'_core_auto_memBlock_inner_dcache_client_{channel}_out_a_'
        resp = tile + f'_l2top_auto_inner_busPMU_in_{channel}_d_'
        emit(f'ACQ {channel}', acq + 'valid', [acq + 'bits_source', acq + 'bits_user_needHint'])
        emit(f'GRANT {channel}', resp + 'valid', [resp + 'bits_source', resp + 'bits_opcode'])
    for slot in range(16):
        entry = PREFIX + f'inner_dcache__DOT__dcache__DOT__missQueue__DOT__entries_{slot}__DOT__'
        emit(f'DMISS {slot}', entry + 'req_valid',
             [entry + f for f in ('req_addr', 's_acquire', 'w_l2hint', 'w_grantfirst', 'w_grantlast')])
    return '\n'.join(groups + ['}'])


if __name__ == '__main__':
    main(probe, __doc__)
