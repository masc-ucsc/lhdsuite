"""Log instruction transfers in the pinned stock DefaultConfig RTL."""
from forward_probe import main
from stage_probe import CORE, CTRL

ENDPOINT = 'SimTop__DOT__endpoint__DOT__preprocessed_module__DOT__data_'


def probe(header):
    # The emulator calls eval on both edges. A sample with clock high
    # sees the settled transfers presented for the following edge.
    lines = ['static unsigned tick = 0;', 'if (clock) {', '++tick;']

    def pin(name, prefix=CORE + CTRL):
        key = prefix + name
        if key + ';' not in header:
            raise ValueError(f'Missing signal {key}')
        return f'uint64_t(rootp->{key})'

    def emit(stage, lane, valid, pc, tag='0', fused='0'):
        lines.append(f'if ({valid}) fprintf(stderr, "PIPE %u {stage} {lane} %llx %u %u\\n", '
                     f'tick, (unsigned long long){pc}, unsigned({tag}), unsigned({fused}));')

    for i in range(8):
        dec = f'in_mop_{i}'
        emit('D', i, f'{pin("decode_" + dec + "_valid")} && {pin("_decode_" + dec + "_ready")}',
             pin('__Vcellinp__decode__' + dec + '_bits_debug_pc'))
        rename = f'_rename_io_out_{i}'
        pipe = 'decodePipeRenameModule' + (f'_{i}' if i else '')
        # PipeGroupConnect broadcasts canAcc to every rename lane.
        emit('R', i, f'{pin(rename + "_valid")} && {pin("_renamePipeDispatch_io_in_0_ready")}',
             pin(pipe + '__DOT__data_debug_pc'), pin(rename + '_bits_robIdx_value'))
        enq = f'enqRob_req_{i}'
        emit('E', i, pin(enq + '_valid'), pin(enq + '_bits_r_debug_pc'), pin(enq + '_bits_r_robIdx_value'))
    for i in range(16):
        field = ENDPOINT + str(2 + 2*i) + '_'
        emit('C', i, pin('valid', field), pin('pc', field), pin('robIdx', field), pin('nFused', field))
    return '\n'.join(lines + ['}'])


if __name__ == '__main__':
    main(probe, __doc__)
