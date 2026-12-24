"""DefaultConfig FTQ branch resolution and predictor training ports."""

TRAIN = 'io_bpuTrain_bits_'
COMMON = dict(target='target_addr', taken='taken', miss='mispredict',
              kind='attribute_branchType', ras='attribute_rasAction')
SOURCES = [f'io_backendResolve_{i}_' for i in range(3)] + ['io_ifuResolve_']


def connect(bind, fields, join, pair, wires):
    for i, prefix in enumerate(SOURCES):
        key = f'resolve.{i}.'
        bind(key+'valid', prefix+'valid')
        bind(key+'tag', pair(prefix+'bits_ftqIdx_'))
        fields(key, prefix+'bits_', dict(COMMON, pc='pc_addr', offset='ftqOffset'))
    fields('', 'io_', dict(redirect='backendRedirect', enqueue='bpuEnqueue_0', reused='bpuEnqueuePtr_0_value',
                           accept='bpuTrain_ready', offer='bpuTrain_valid'))
    bind('at', pair('io_backendRedirectPtr_'))
    bind('tag', pair(TRAIN+'ftqIdx_'))
    bind('start', TRAIN+'startPc_addr')
    for i in range(8):
        prefix = TRAIN+f'branches_{i}_'
        key = f'branches.{i}.'
        bind(key+'valid', prefix+'valid')
        fields(key, prefix+'bits_', dict(COMMON, position='cfiPosition'))
    wires.extend(['  wire _GEN_0;', '  wire _GEN_64;'])
    bind('checks', join('_GEN_64', '_GEN_0'))


def traffic(rng, cycle, inputs):
    # Concentrate tags around wrap and revisit them on consecutive cycles.
    # Bursts force the drop threshold, then drain with or without redirects.
    values = {name: rng.getrandbits(p.width) for name, p in inputs.items() if name not in ('clock', 'reset')}
    phase = cycle % 96
    tag = (cycle//2) % 128
    for prefix in SOURCES:
        active = phase < 72 and (phase < 12 or rng.randrange(3) != 0)
        values[prefix+'valid'] = int(active)
        ptr = (tag - rng.choice((0, 0, 1, 2, 3, rng.randrange(128)))) % 128
        values[prefix+'bits_ftqIdx_value'] = ptr % 64
        values[prefix+'bits_ftqIdx_flag'] = ptr // 64
    values['io_bpuTrain_ready'] = int(phase >= 72 or phase >= 12 and rng.randrange(4) != 0)
    values['io_backendRedirect'] = int(not rng.randrange(29))
    values['io_bpuEnqueue_0'] = int(not rng.randrange(4))
    return values
