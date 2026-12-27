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
    # E is ROB enqueue. X observes the integer ALU and branch input
    # registers in Region, whose rightOutFire is their output valid.
    def record(kind, lane, valid, fields):
        args = ', '.join(f'unsigned({x})' for x in fields)
        lines.append(f'if ({valid}) fprintf(stderr, "EXEC %u {kind} {lane} %u %u %u %u %u %u\\n", tick, {args});')

    for i in range(8):
        p = f'enqRob_req_{i}'
        lines.append(f'if ({pin(p + "_valid")} && {pin(p + "_bits_r_isMove")}) '
                     f'fprintf(stderr, "MOVE %u {i}\\n", tick);')
        record('E', i, pin(p + '_valid'), [pin(p + '_bits_r_' + f) for f in
               ('robIdx_value', 'robIdx_flag', 'robIdx_isFormer', 'pdest', 'ftqPtr_value', 'ftqOffset')])
    for kind, count in [('ALU', 6), ('BJU', 3)]:
        for i in range(count):
            prefix = CORE + f'backend__DOT__inner_intRegion__DOT__pipeTo{kind}{i}__DOT__'
            fields = [pin('data_robIdx_' + f, prefix) for f in ('value', 'flag', 'isFormer')]
            if kind == 'ALU':
                fields.extend([pin('data_toRF_pdest', prefix), '0', '0'])
            else:
                fields.extend(['0', pin('data_ctrl_ftqIdx_value', prefix), pin('data_ctrl_ftqOffset', prefix)])
            record(kind, i, pin('valid', prefix), fields)

    # Track every part of an LMUL group with its native ROB identity.
    for i in range(4):
        unit = "issuePipes" + (f"_{i}" if i else "")
        prefix = CORE + f"backend__DOT__inner_vecRegion__DOT__{unit}__DOT__exu__DOT__"
        fields = [pin("ex_0_bits_ctrl_" + f, prefix)
                  for f in ("robIdx_value", "robIdx_flag", "robIdx_isFormer", "pdest")]
        record("VFEX", i, pin("ex_0_valid", prefix), fields + ["0", "0"])

    mask = ' | '.join(f'({pin(f"_rob_out_commits_commitValid_{i}")} << {i})' for i in range(8))
    head = pin('rob__DOT__deqPtrGenModule__DOT__deqPtrVec_0_value')
    lines.append(f'if ({pin("_rob_out_commits_isCommit")} && ({mask})) '
                 f'fprintf(stderr, "RETIRE %u %u %u\\n", tick, unsigned({head}), unsigned({mask}));')

    for i in range(16):
        field = ENDPOINT + str(2 + 2*i) + '_'
        emit('C', i, pin('valid', field), pin('pc', field), pin('robIdx', field), pin('nFused', field))
    # Keep physical SQ eligibility, read and dequeue separate from ROB
    # retirement. A multi-match load sleeps until the last pointer passes.
    from forward_probe import PREFIX
    sq = PREFIX + 'inner_lsq__DOT__storeQueue__DOT__physicalQueue__DOT__'
    ptrs = [pin(f'{name}PtrExt_0_value', sq) for name in ('commit', 'rdata', 'deq')]
    lines.append('fprintf(stderr, "SQPTR %u %u %u %u\\n", tick, ' +
                 ', '.join(f'unsigned({ptr})' for ptr in ptrs) + ');')
    from replay_probe import probe as loads
    lines.append("}")
    lines.append("{" + loads(header))
    return '\n'.join(lines + ['}'])


if __name__ == '__main__':
    main(probe, __doc__)
