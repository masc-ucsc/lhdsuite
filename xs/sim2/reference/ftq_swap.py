"""DefaultConfig FTQ pin layout and SimTop logger hierarchy."""
from resolve_swap import COMMON

CHECKS = ('_GEN', '_GEN_0', '_GEN_1', '_GEN_133', 'resolveQueue._GEN_0',
          'resolveQueue._GEN_64', 'prefetchQueue._GEN_8',
          '_perf_backendRedirectBlame_T_24_probe', '_perf_backendRedirectBlame_T_27_probe',
          '_GEN_220', '_GEN_221', '_GEN_224', '_GEN_225')


def connect(bind, fields, join, pair, wires, used, outputs):
    def alias(dst, src):
        wires.append(f'  assign {dst} = {src};')
        used.add(dst)

    bpu = 'io_fromBpu_'
    backend = 'io_fromBackend_'
    ic = 'io_toICache_'
    pred = bpu+'prediction_bits_'
    fields('', bpu, dict(predict='prediction_valid', ready='prediction_ready', metaValid='meta_valid'))
    fields('block.', pred+'blocks_0_bits_', dict(pc='startPc_addr', taken='taken', position='endPosition'))
    bind('pointer', pair('io_toBpu_bpuPtr_'))
    for stage in ('s2', 's3'):
        bind('override'+stage[1], pred+stage+'Override')
        ptr = bpu+stage+'FtqPtr_'
        bind(stage, pair(ptr))
        for dst in ([ic, 'io_toIfu_'] if stage == 's3' else [ic]):
            root = dst+'flushFromBpu_'+stage+'_'
            alias(root+'valid', pred+stage+'Override')
            for suffix in ('flag', 'value'):
                alias(root+'bits_'+suffix, ptr+suffix)
    fields('', 'io_toBackend_', dict(put='wen_0', dest='ftqIdx_0'))
    alias('io_toBackend_startPc_0_addr', pred+'blocks_0_bits_startPc_addr')

    # Pair every predictor field by suffix. Only the low two commit
    # bits have semantics inside the FTQ (redirect RAS action).
    for src, dst, incoming, outgoing in [('redirectMeta_0', 'redirect', 'recovery', 'recovered'),
                                         ('resolveMeta', 'train', 'history', 'trained'),
                                         ('commitMeta', 'commit', 'retirement', 'retired')]:
        root = 'io_toBpu_'+dst+'_bits_meta_'
        names = sorted(n[len(root):] for n in outputs if n.startswith(root))
        if dst == 'commit':
            names.remove('attribute_rasAction')
            names.append('attribute_rasAction')
        bind(incoming, join(*(bpu+'meta_bits_'+src+'_'+n for n in names)))
        bind(outgoing, join(*(root+n for n in names)))
    bind('top', bpu+'meta_bits_redirectMeta_0_ras_topRetAddr_addr')
    perf = bpu+'perfMeta_'
    fields('stats.', perf, dict(source='bpSource_s3Source', enabled='rasEnable',
                                use2='bpSource_s2Override', use3='bpSource_s3Override'))
    bind('stats.prediction', join(*(perf+f's{i}Prediction_cfiPosition' for i in (3, 2, 1))))
    entries = [perf+f'mbtbMeta_entries_{i//5}_{i%5}_' for i in range(10)]
    for i, entry in enumerate(entries):
        fields(f'stats.entries.{i}.', entry, dict(position='position', kind='attribute_branchType', ras='attribute_rasAction'))
    bind('stats.hits', join(*(entry+'rawHit' for entry in reversed(entries))))

    for key, src in [('raw.', backend+'redirect_'), ('wb.', 'io_fromIfu_wbRedirect_')]:
        bind(key+'valid', src+'valid')
        root = src+'bits_'
        bind(key+'tag', pair(root+'ftqIdx_'))
        fields(key, root, dict(pc='pc[50:1]', target='target[50:1]', offset='ftqOffset', taken='taken',
                               rvc='isRVC', kind='attribute_branchType', ras='attribute_rasAction'))
    fields('', 'io_fromIfu_wbRedirect_bits_', dict(canTrain='canTrain', missed='isMisPred'))
    fields('', backend+'redirect_bits_', dict(level='level', ipf='backendIPF', igpf='backendIGPF',
                                              iaf='backendIAF', satpFlush='satpFlush'))
    fields('', backend, dict(aheadValid='ftqIdxAhead_valid', commitValid='commit_valid'))
    bind('ahead', pair(backend+'ftqIdxAhead_bits_'))
    bind('committed', pair(backend+'commit_bits_'))
    bind('backValid', 'io_toIfu_redirect_valid')
    bind('redirect', 'io_toBpu_redirect_valid')
    alias(ic+'redirectFlush', 'io_toBpu_redirect_valid')
    fields('', 'io_toBpu_redirect_bits_', dict(cfi='cfiPc_addr', target='target_addr', taken='taken',
                                              kind='attribute_branchType', ras='attribute_rasAction'))
    fields('', 'io_toBpu_', dict(commit='commit_valid', train='train_valid', trainReady='train_ready'))
    for i in range(3):
        key = f'resolve.{i}.'
        root = backend+f'resolve_{i}_'
        bind(key+'valid', root+'valid')
        bind(key+'tag', pair(root+'bits_ftqIdx_'))
        fields(key, root+'bits_', dict(COMMON, pc='pc_addr', offset='ftqOffset'))
    train = 'io_toBpu_train_bits_'
    for i in range(8):
        key = f'branches.{i}.'
        root = train+f'branches_{i}_'
        bind(key+'valid', root+'valid')
        fields(key, root+'bits_', dict(COMMON, position='cfiPosition'))
    vec = train+'startPcVec_dup_'
    bind('start', vec+'0_0_addr')
    bind('aligned', vec+'2_1_addr')
    for i in (1, 2):
        alias(vec+f'{i}_0_addr', vec+'0_0_addr')

    sw = [f'io_softPrefetch_{i}_' for i in (2, 1, 0)]
    bind('sw', join(*(p+'valid' for p in sw)))
    bind('addr', join(*(join(p+'bits_vaddr[49]', p+'bits_vaddr[49:1]') for p in sw)))
    bind('two', 'io_fromICache_fromMainPipe_realTwoFetchValid')
    pf = ic+'toPrefetch_'
    main = ic+'toMainPipe_'
    fields('', pf, dict(pfValid='valid', pfReady='ready', pairing='bits_twoPrefetchCase_value',
                        fault='bits_req_0_backendException_value'))
    fields('', main, dict(mainValid='valid', mainReady='ready', dual='bits_req_1_valid',
                          exception='bits_req_0_hasBackendException', satp='bits_req_0_hasSatpFlush'))
    bind('pfTag', join(*(pair(pf+f'bits_req_{i}_ftqIdx_') for i in (1, 0))))
    for i in range(2):
        fields(f'pfReq.{i}.', pf+f'bits_req_{i}_',
               dict(pc='startVAddr_addr', nextLine='nextLineVAddr_addr', crosses='isCrossLine',
                    index='vSetIdx_0', second='vSetIdx_1', software='source_value'))
        key = f'fetchReq.{i}.'
        root = main+f'bits_req_{i}_'
        fields(key+'block.', root, dict(pc='vAddr_0_addr', taken='taken', position='endPosition'))
        fields(key, root, dict(nextLine='vAddr_1_addr', index='vSetIdx_0', second='vSetIdx_1'))
        bind(key+'tag', pair(root+'ftqIdx_'))
        bind(key+'banks', join(root+'bankSel_1', root+'bankSel_0'))
    wires.append('  wire [12:0] checks;')
    bind('checks', 'checks')
    for i, name in enumerate(CHECKS):
        if '.' not in name:
            wires.append(f'  wire {name} = checks[{i}];')
    for child in ('resolveQueue', 'prefetchQueue'):
        wires.append(f'  if (1) begin : {child}')
        for i, name in enumerate(CHECKS):
            if name.startswith(child+'.'):
                wires.append(f'    wire {name.split(".")[1]} = checks[{i}];')
        wires.append('  end')
