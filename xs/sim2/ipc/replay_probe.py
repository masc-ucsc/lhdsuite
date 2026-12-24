"""Record new-load MSHR acceptance, queue replay causes and the S2 decisions."""
from forward_probe import PREFIX, main, probe as forward


def probe(header):
    groups = []
    for lane in range(3):
        def signal(suffix):
            key = PREFIX + f'_inner_LoadUnit_{lane}_io_lqWrite_' + suffix
            if key + ';' not in header:
                raise ValueError(f'Expected signal {key}')
            return f'unsigned(rootp->{key})'

        causes = ' | '.join(f'({signal(f"bits_rep_info_cause_{i}")} << {i})'
                            for i in range(12) if i != 7)
        groups.append(f'if ({signal("valid")}) fprintf(stderr, "REPLAY %u {lane} %u %x\\n", '
                      f'cycle, {signal("bits_handledByMSHR")}, {causes});')
        dc = PREFIX + 'inner_dcache__DOT__dcache__DOT__'
        block = dc + f'_wb_io_block_miss_req_{lane+1}'
        nack = dc + f'ldu_{lane}__DOT__s2_nack_no_mshr'
        groups.append(f'if (rootp->{block} || rootp->{nack}) fprintf(stderr, '
                      f'"NACK %u {lane} %u %u\\n", cycle, unsigned(rootp->{block}), unsigned(rootp->{nack}));')
    for i in range(18):
        wb = dc + 'wb__DOT__'
        state = wb + f'entries_{i}__DOT__state'
        addr = wb + f'entries_{i}__DOT__req_addr'
        groups.append(f'if (rootp->{state}) fprintf(stderr, "WBQ %u {i} %u %llx\\n", '
                      f'cycle, unsigned(rootp->{state}), static_cast<unsigned long long>(rootp->{addr}));')
    return forward(header).removesuffix('}') + '\n'.join(groups) + '\n}'


if __name__ == '__main__':
    main(probe, __doc__)
