"""Observe frontend progress through ROB allocation on the pinned stock RTL."""
from forward_probe import main

CORE = 'SimTop__DOT__cpu__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__'
FRONT = 'frontend__DOT__'
CTRL = 'backend__DOT__inner_ctrlBlock__DOT__'
FIELDS = {
    'redirect': FRONT + '_inner_ftq_io_toBpu_redirect_valid',
    'target': FRONT + '_inner_ftq_io_toBpu_redirect_bits_target_addr',
    's1': FRONT + 'inner_bpu__DOT__s1_fire',
    'pc': FRONT + 'inner_bpu__DOT__s1_startPc_dup_0_addr',
    'pf': FRONT + 'inner_ftq__DOT__pfPtr_ptrs_0_value',
    'fetch': FRONT + 'inner_ftq__DOT__fetchPtr_ptrs_0_value',
    'ic0': FRONT + 'inner_icache__DOT__mainPipe__DOT__s0_fire',
    'ic1': FRONT + 'inner_icache__DOT__mainPipe__DOT__s1_fire',
    'ic2': FRONT + 'inner_icache__DOT__mainPipe__DOT__s2_fire',
    'ifu': FRONT + '_inner_ifu_io_toIBuffer_valid',
    'ifuPC': FRONT + '_inner_ifu_io_toIBuffer_bits_pc_0_addr',
    'lanes': FRONT + 'inner_ibuffer__DOT__outputEntriesValidNum',
    'decodePC': FRONT + 'inner_ibuffer__DOT__outputEntries_0_bits_pc_addr',
    'decode': CTRL + '_decode_out_uop_0_valid',
    'rename': CTRL + '_rename_io_out_0_valid',
    'rob': CTRL + '_dispatch_io_enqRob_req_0_valid',
    'recover': CTRL + '_redirectGen_io_stage2Redirect_valid',
}


def probe(header):
    values = []
    for suffix in FIELDS.values():
        key = CORE + suffix
        if key + ';' not in header:
            raise ValueError(f'Missing signal {key}')
        values.append(f'static_cast<unsigned long long>(rootp->{key})')
    fmt = ' '.join('%llx' for _ in values)
    return f'''static unsigned cycle = 0;
if (clock) {{
  ++cycle;
  fprintf(stderr, "STAGE %u {fmt}\\n", cycle, {", ".join(values)});
}}'''


if __name__ == '__main__':
    main(probe, __doc__)
