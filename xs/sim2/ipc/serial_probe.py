"""Trace CSR serialization, dispatch barriers and vector configuration on DefaultConfig."""
from forward_probe import main
from stage_probe import CTRL, CORE, FRONT

EXU = 'backend__DOT__inner_intRegion__DOT__intExuBlock__DOT__exu'
CSR = EXU + 'ALU0_AluCsrFenceLink__DOT__'
VSET = EXU + 'ALU3_AluBkuVset__DOT__'
FIELDS = {
    'decode': CTRL + '_decode_out_uop_0_valid',
    'rename': CTRL + '_rename_io_out_0_valid',
    'dispatch': CTRL + '_dispatch_io_enqRob_req_0_valid',
    'enqueue': CTRL + 'enqRob_req_0_valid',
    'idx': CTRL + 'enqRob_req_0_bits_r_robIdx_value',
    'wait': CTRL + 'enqRob_req_0_bits_r_waitForward',
    'block': CTRL + 'enqRob_req_0_bits_r_blockBackward',
    'flushPipe': CTRL + 'enqRob_req_0_bits_r_flushPipe',
    'vset': CTRL + 'enqRob_req_0_bits_r_isVset',
    **{f'int{i}': CSR + f'_in1ToN_io_out_{i}_valid' for i in range(4)},
    'state': CSR + 'csr__DOT__csrMod__DOT__state',
    'response': CSR + '_csr_io_out_valid',
    **{f'alu3_{i}': VSET + f'_in1ToN_io_out_{i}_valid' for i in range(3)},
    'commit': CTRL + '_rob_out_commits_commitValid_0',
    'flush': CTRL + '_rob_out_flushOut_valid',
    'redirect': FRONT + '_inner_ftq_io_toBpu_redirect_valid',
    'target': FRONT + '_inner_ftq_io_toBpu_redirect_bits_target_addr',
}


def probe(header):
    values = []
    for suffix in FIELDS.values():
        key = CORE + suffix
        if key+';' not in header:
            raise ValueError(key)
        values.append(f'static_cast<unsigned long long>(rootp->{key})')
    fmt = ' '.join('%llx' for _ in values)
    return f'''static unsigned cycle = 0;
if (clock) {{
  ++cycle;
  fprintf(stderr, "SERIAL %u {fmt}\\n", cycle, {", ".join(values)});
}}'''


if __name__ == '__main__':
    main(probe, __doc__)
