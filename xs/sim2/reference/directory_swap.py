"""XSCache directory controller, reusing the four physical arrays and test logic."""
import re

META = ('dirty', 'state', 'clients', 'alias', 'prefetch', 'prefetchSrc', 'accessed', 'tagErr', 'dataErr', 'cdpPfDepth')


def controls():
    for bank in ('tagArray', 'metaArray', 'replacer_sram_opt', 'origin_bit_opt'):
        for op in ('r', 'w'):
            yield f'{bank}.io_{op}_req_valid', 1
            yield f'{bank}.io_{op}_req_bits_setIdx', 10
    yield 'tagArray.io_w_req_bits_data_0', 37
    yield 'replacer_sram_opt.io_w_req_bits_data_0', 16
    yield 'origin_bit_opt.io_w_req_bits_data_0', 1
    yield 'origin_bit_opt.io_w_req_bits_waymask', 8


def connect(stock, bind, fields, join, wires, used, inputs):
    def metadata(prefix):
        return join(*(prefix+field for field in reversed(META)))

    fields('', 'io_', dict(valid='read_valid', ready='read_ready', metaWrite='metaWReq_valid', metaSet='metaWReq_bits_set',
                           tagWrite='tagWReq_valid', tagSet='tagWReq_bits_set', writeTag='tagWReq_bits_wtag', response='resp_valid',
                           hit='resp_bits_hit', index='resp_bits_set', error='resp_bits_error', snoopError='errOnSnp', selected='wayOH',
                           cmoInvalid='cmoHitInvalid', replacing='replResp_valid', id='replResp_bits_mshrId', retry='replResp_bits_retry',
                           hold='replResp_bits_validHold', replMask='replWayOH', earlyRetry='retryFastFwd'))
    fields('req.', 'io_read_bits_', dict(tag='tag', index='set', refill='refill', id='mshrId', all='cmoAll', way='cmoWay'))
    for key, prefix in [('req.policy.', 'io_read_bits_'), ('policy.', 'io_resp_bits_')]:
        fields(key, prefix+'replacerInfo_', dict(channel='channel', opcode='opcode', source='reqSource', prefetch='refill_prefetch'))
    for key, prefix in [('result.', 'io_resp_bits_'), ('victim.', 'io_replResp_bits_')]:
        fields(key, prefix, dict(tag='tag', way='way'))
        bind(key+'meta', metadata(prefix+'meta_'))
    bind('onHit', metadata('io_metaOnHit_'))
    used.add('io_replResp_bits_set')
    wires.append('  assign io_replResp_bits_set = io_resp_bits_set;')
    # dontTouch keeps the whole MSHR status record. Only these five
    # fields participate in reservation. wayMask is a performance probe.
    used.add('io_read_bits_wayMask')
    for i in range(16):
        prefix = f'io_msInfo_{i}_'
        used.update(name for name in inputs if name.startswith(prefix))
        fields(f'busy.{i}.', prefix, dict(valid='valid', index='bits_set', way='bits_way', block='bits_blockRefill', hit='bits_dirHit'))
    wires.extend(['  wire [36:0] tagWrite;', '  wire launched, replacerWen;', '  wire [15:0] newAges;'])
    for key, net in [('read', 'launched'), ('encoded', 'tagWrite'), ('update', 'replacerWen'), ('nextAges', 'newAges'),
                     ('ages', '_replacer_sram_opt_io_r_resp_data_0')]:
        bind(key, net)
    bind('meta', join(*(metadata(f'_metaArray_io_r_resp_data_{i}_') for i in reversed(range(8)))))
    for key, bank in [('tags', 'tagArray'), ('origin', 'origin_bit_opt')]:
        bind(key, join(*(f'_{bank}_io_r_resp_data_{i}' for i in reversed(range(8)))))
    # Keep the original macro wiring. Replace every computed SRAM input.
    harness = re.findall(r'^  wire [^;]*?\b(?:childBd_\w+|bd_\w+|_\w+_io_r_resp_data_\w+)(?: = boreChildrenBd_bore_\w+)?;$', stock, re.M)
    harness += re.findall(r'^  assign boreChildrenBd_bore_\w+ = bd_\w+;$', stock, re.M)
    harness.append(re.search(r'^  L2Directory(?:_[123])? mbistPl \(.*?^  \);', stock, re.M | re.S)[0])
    for i, bank in enumerate(("tagArray", "metaArray", "replacer_sram_opt", "origin_bit_opt"), 3):
        inst = re.search(rf'^  SplittedSRAM_\d+ {bank} \(.*?^  \);', stock, re.M | re.S)[0]
        if i == 5:
            inst, count = re.subn(r'\.io_w_req_bits_data_0\n.*?(?=^    \.boreChildrenBd_)',
                                  '.io_w_req_bits_data_0 (newAges),\n', inst, flags=re.M | re.S)
            if count != 1:
                raise ValueError('unrecognized RRIP memory port')
        harness.append(inst.replace('tagArray_io_r_req_valid', 'launched').replace('req_s3_set', 'io_resp_bits_set')
                       .replace('hit_s3', 'io_resp_bits_hit').replace('io_wayOH_0', 'io_wayOH'))
    used.update(name for name in re.findall(r'\b(?:boreChildrenBd_|sigFromSrams_|io_metaWReq_bits_|io_tagWReq_bits_)\w+', '\n'.join(harness)) if name in inputs or name in ("boreChildrenBd_bore_ack", "boreChildrenBd_bore_outdata"))
    wires.extend(harness)
