"""Observe transfers at the pinned stock S1 predictor and FTQ redirect input."""
from forward_probe import main

PREFIX = 'SimTop__DOT__cpu__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__frontend__DOT__'


def probe(header):
    def signal(name):
        field = PREFIX + name
        if field + ';' not in header:
            raise ValueError(f'Expected {field} in VSimTop___024root.h')
        return f'static_cast<unsigned long long>(rootp->{field})'

    def bpu(name):
        return signal('inner_bpu__DOT__' + name)

    fields = [bpu(f) for f in ('s1_startPc_dup_0_addr', 's1_firstBlock_cfiPosition',
                               's1_firstBlock_taken', 's1_firstBlock_attribute_branchType',
                               's1_firstBlock_attribute_rasAction', 's1_firstBlock_target_addr',
                               'uras__DOT__isCanUse', 'uras__DOT__topRetAddr_addr', 's1_abtbValid')]
    fields += [signal('_inner_ftq_io_toBpu_redirect_valid'), signal('_inner_ftq_io_toBpu_redirect_bits_target_addr')]
    fmt = ' '.join('%llx' for _ in fields)
    fire = bpu('s1_fire')
    return f'''static unsigned cycle = 0;
if (clock) {{
  ++cycle;
  if ({fire} || {fields[-2]})
    fprintf(stderr, "FETCH %u %llu {fmt}\\n", cycle, {fire}, {", ".join(fields)});
}}'''


if __name__ == '__main__':
    main(probe, __doc__)
