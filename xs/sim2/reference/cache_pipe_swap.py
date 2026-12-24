"""Pin bindings for the two XiangShan fetch pipelines."""


def prefetch(bind, fields, join, pair, wires, used):
    fields('', 'io_', dict(enable='csrPfEnable', flush='flush', ready='fromFtq_ready', valid='fromFtq_valid',
                           backendFault='fromFtq_bits_req_0_backendException_value', mode='fromFtq_bits_twoPrefetchCase_value',
                           translate='itlb_req_valid', va='itlb_req_bits_vaddr', full='itlb_req_bits_fullva',
                           cancel='itlbFlushPipe', checkAddr='pmp_req_bits_addr', denied='pmp_resp_instr', mmio='pmp_resp_mmio',
                           read='metaRead_req_valid', metaReady='metaRead_req_ready', first='metaRead_req_bits_vSetIdx_0',
                           second='metaRead_req_bits_vSetIdx_1', both='metaRead_req_bits_isDoubleLine',
                           enqueue='wayLookupWrite_valid', wayReady='wayLookupWrite_ready', extra='wayLookupWrite_bits_blocks_1_valid'))
    fields('', 'io_itlb_resp_bits_', dict(pa='paddr_0', gp='gpaddr_0', pbmt='pbmt_0', retry='miss',
                                          nonLeaf='isForVSnonLeafPTE', pf='excp_0_pf_instr', gpf='excp_0_gpf_instr', af='excp_0_af_instr'))
    fields('', 'io_wayLookupWrite_bits_exceptionEntry_', dict(fault='itlbException_value', guest='gpAddr_addr', pte='isForVSnonLeafPTE'))
    bind('entries', join(*(f'io_metaRead_resp_entries_{i//4}_{i%4}_'+field for i in reversed(range(8))
                           for field in ('valid', 'bits_meta_phyTag', 'bits_meta_maybeRvcMap', 'bits_code'))))
    for i in range(2):
        branch = f'io_flushFromBpu_s{i+2}_'
        bind(f'override{i+2}', branch+'valid')
        bind(f'cut{i+2}', pair(branch+'bits_'))
        key, src = f'req.{i}.', f'io_fromFtq_bits_req_{i}_'
        fields(key, src, dict(pc='startVAddr_addr', nextLine='nextLineVAddr_addr', first='vSetIdx_0',
                              second='vSetIdx_1', cross='isCrossLine', soft='source_value'))
        bind(key+'ptr', pair(src+'ftqIdx_'))
        key, dst = f'lookup.{i}.', f'io_wayLookupWrite_bits_blocks_{i}_bits_'
        bind(key+'ptr', pair(dst+'ftqIdx_'))
        for suffix in ('flag', 'value'):
            name = dst+'entry_debug_ftqIdx_'+suffix
            used.add(name)
            wires.append(f"  assign {name} = {dst}ftqIdx_{suffix};")
        fields(key, dst+'entry_', dict(first='vSetIdx_0', second='vSetIdx_1', tag='pTag', mmio='isMmio',
                                       pbmt='itlbPbmt', pc='debug_startVAddr_addr'))
        for j in range(2):
            fields(key+f'lines.{j}.', dst+'entry_', dict(ways=f'waymask_{j}', mapping=f'maybeRvcMap_{j}', parity=f'metaCodes_{j}'))


def misses(bind, fields, block):
    fields('', 'io_missReq_', dict(missReady='ready', request='valid'))
    fields('line.', 'io_missReq_bits_', dict(block='blkPAddr', index='vSetIdx'))
    fields('refill.', 'io_missResp_', dict(valid='valid', block='bits_blkPAddr', index='bits_vSetIdx',
                                           mapping='bits_maybeRvcMap', corrupt='bits_corrupt'))
    bind("refill.ways", "io_missResp_bits_waymask" if block == "ICachePrefetchPipe" else "4'b0")


def traffic(rng, inputs):
    values = {name: rng.getrandbits(p.width) for name, p in inputs.items() if name not in ('clock', 'reset')}
    for name, period in [('flush', 37), ('flushFromBpu_s2_valid', 17), ('flushFromBpu_s3_valid', 13),
                         ('missResp_valid', 6), ('fromFtq_bits_req_0_source_value', 8),
                         ('pmp_resp_instr', 37), ('pmp_resp_mmio', 29), ('fromFtq_bits_req_0_backendException_value', 23),
                         ('itlb_resp_bits_pbmt_0', 9), ('itlb_resp_bits_excp_0_pf_instr', 19),
                         ('itlb_resp_bits_excp_0_af_instr', 17), ('itlb_resp_bits_excp_0_gpf_instr', 13)]:
        if 'io_'+name in inputs and rng.randrange(period):
            values['io_'+name] = 0
    # Use a small shared working set in most cycles so refills actually
    # match outstanding demand misses and the prefetch tag comparison hits.
    if rng.randrange(5):
        for name in values:
            if name.endswith(('pTag', 'phyTag')):
                values[name] = rng.randrange(2)
            elif 'vSetIdx' in name:
                values[name] = rng.randrange(4)
            elif name.endswith('blkPAddr'):
                values[name] &= 127
            elif name == 'io_itlb_resp_bits_paddr_0':
                values[name] &= 8191
            elif name.endswith(('isMmio', 'itlbPbmt', 'itlbException_value')) and rng.randrange(12):
                values[name] = 0
            elif 'waymask' in name:
                values[name] = rng.choice((0, 1, 2, 4, 8))
        values['io_missResp_valid'] = rng.getrandbits(1)
    return values


def demand(bind, fields, join, pair, wires, used):
    fields('', 'io_', dict(flush='flush', ecc='eccEnable', ftq='fromFtq_valid', way='fromWayLookup_valid',
                           ftqPair='fromFtq_bits_req_1_valid', wayPair='fromWayLookup_bits_wayLookupInfo_1_valid',
                           backend='fromFtq_bits_req_0_hasBackendException', satp='fromFtq_bits_req_0_hasSatpFlush',
                           dataReady='dataRead_req_ready', mmio='pmp_resp_mmio', denied='pmp_resp_instr', ifuReady='toIfu_req_ready',
                           busError='missResp_bits_denied', fillData='missResp_bits_data', ready='fromFtq_ready',
                           wayReady='fromWayLookup_ready', read='dataRead_req_valid', dual='dataRead_req_bits_1_valid',
                           checkAddr='pmp_req_bits_addr', valid='toIfu_req_valid', pending='perf_pendingMiss', error='error_valid',
                           address='error_bits_errorPaddr', source='error_bits_errorSource', severity='error_bits_severity'))
    for link in ('WayLookup', 'Ftq'):
        name = f'io_to{link}_realTwoFetchValid'
        used.add(name)
        wires.append(f'  assign {name} = io_dataRead_req_bits_1_valid;')
    fields('', 'io_toIfu_req_bits_', dict(pair='info_1_valid', first='firstRange', total='totalRange',
                                         mapping='maybeRvcMap', cross='info_0_perf_isCrossLine'))
    fields('', 'io_toIfu_req_bits_info_0_icacheMeta_', dict(physical='pAddr_addr', isMmio='pmpMmio', isBackend='isBackendException',
                                                            hasSatp='hasSatpFlush', attr='itlbPbmt'))
    lookup = 'io_fromWayLookup_bits_wayLookupInfo_'
    fields('', lookup+'0_bits_entry_', dict(tag='pTag', pbmt='itlbPbmt'))
    bind('device', join(*(lookup+f'{i}_bits_entry_isMmio' for i in (1, 0))))
    bind('raw', join('io_perf_rawHits_1', 'io_perf_rawHits_0'))
    for key, field in [('data', 'datas'), ('codes', 'codes')]:
        bind(key, join(*(f'io_dataRead_resp_{i//8}_{field}_{i%8}' for i in reversed(range(16)))))
    for key, fmt in [('sets', 'io_fromFtq_bits_req_{}_vSetIdx_{}'), ('banks', 'io_fromFtq_bits_req_{}_bankSel_{}'),
                     ('indexes', lookup+'{}_bits_entry_vSetIdx_{}'), ('readBanks', 'io_dataRead_req_bits_{}_bits_bankSel_{}'),
                     ('readSets', 'io_dataRead_req_bits_{}_bits_vSetIdx_{}'), ('readWays', 'io_dataRead_req_bits_{}_bits_waymask_{}'),
                     ('corrupt', 'io_toIfu_corrupt_{}_{}')]:
        bind(key, join(*(fmt.format(i//2, i%2) for i in reversed(range(4)))))
    for i in range(2):
        branch = f'io_flushFromBpu_s{i+2}_'
        bind(f'override{i+2}', branch+'valid')
        bind(f'cut{i+2}', pair(branch+'bits_'))
        key, src = f'req.{i}.', f'io_fromFtq_bits_req_{i}_'
        fields(key, src, dict(pc='vAddr_0_addr', nextLine='vAddr_1_addr', taken='taken', endPos='endPosition'))
        bind(key+'ptr', pair(src+'ftqIdx_'))
        entry = lookup+f'{i}_bits_'
        fields(key, entry+'exceptionEntry_', dict(fault='itlbException_value', guest='gpAddr_addr', pte='isForVSnonLeafPTE'))
        # The non-synthesis FTQ consistency assertions alone consume these.
        used.update(entry+'entry_debug_'+field for field in ('ftqIdx_flag', 'ftqIdx_value', 'startVAddr_addr'))
        for j in range(2):
            fields(f'meta.{2*i+j}.', entry+'entry_', dict(ways=f'waymask_{j}', mapping=f'maybeRvcMap_{j}', parity=f'metaCodes_{j}'))
            fields(f'touch.{2*i+j}.', f'io_replacerTouch_req_{i}_{j}_', dict(valid='valid', index='bits_vSetIdx', way='bits_way'))
        key, dst = f'info.{i}.', f'io_toIfu_req_bits_info_{i}_'
        bind(key+'ptr', pair(dst+'ftqIdx_'))
        fields(key, dst, dict(pc='startVAddr_addr', taken='takenCfiOffset_valid', offset='takenCfiOffset_bits', size='size', data='data',
                              fault='icacheMeta_exception_value', guest='icacheMeta_gpAddr_addr', pte='icacheMeta_isForVSnonLeafPTE'))


class FetchTraffic:
    """Paired FTQ streams, a single translated page and two-beat grants."""

    def __init__(self, rng):
        self.rng = rng
        self.sequence = 0
        self.lookahead = []
        self.returns = []
        self.beat = 0

    def drive(self, cycle):
        rnd = self.rng
        issue = len(self.lookahead) < 12
        values = dict(io_toIfu_req_ready=int(bool(rnd.randrange(4))), io_csrPfEnable=1,
                      io_fromFtq_toPrefetch_valid=int(issue), io_fromFtq_toMainPipe_valid=int(bool(self.lookahead)),
                      auto_client_out_a_ready=int(bool(rnd.randrange(4))), io_itlb_resp_bits_paddr_0=0x80000000,
                      io_itlb_resp_bits_miss=int(not rnd.randrange(10)))
        for stream, seq in [('Prefetch', self.sequence), ('MainPipe', self.lookahead[0] if self.lookahead else None)]:
            if seq is None:
                continue
            # Walk a page twice before jumping to a different line. Reuse
            # and cross-line fetches exercise both the arrays and refill path.
            row = (seq + (seq//128)*13) % 64
            start = 24 if seq % 4 == 0 else 0
            pc = 0x40000000 + row*32 + start
            following = 0x40000000 + ((row+1) % 64)*32 + start
            prefix = 'io_fromFtq_to'+stream+'_bits_req_0_'
            fields = dict(ftqIdx_flag=(seq//64) % 2, ftqIdx_value=seq % 64, vSetIdx_0=row, vSetIdx_1=(row+1) % 64)
            if stream == 'Prefetch':
                fields.update(startVAddr_addr=pc, nextLineVAddr_addr=following, isCrossLine=int(bool(start)))
            else:
                fields.update(vAddr_0_addr=pc, vAddr_1_addr=following, endPosition=(start % 16)+15,
                              bankSel_0=0xc0 if start else 0xf, bankSel_1=3 if start else 0)
            values.update({prefix+k: v for k, v in fields.items()})
        if self.returns and self.returns[0][0] <= cycle and rnd.randrange(5):
            _, source, address = self.returns[0]
            values.update(auto_client_out_d_valid=1, auto_client_out_d_bits_opcode=1, auto_client_out_d_bits_size=6,
                          auto_client_out_d_bits_source=source,
                          auto_client_out_d_bits_data=sum((address+self.beat*32+4*j) << (32*j) for j in range(8)))
        return values

    def advance(self, cycle, values, outputs, result):
        if self.lookahead and outputs['io_fromFtq_toMainPipe_ready'].get(result):
            self.lookahead.pop(0)
        if values['io_fromFtq_toPrefetch_valid'] and outputs['io_fromFtq_toPrefetch_ready'].get(result):
            self.lookahead.append(self.sequence)
            self.sequence += 1
        if values['auto_client_out_a_ready'] and outputs['auto_client_out_a_valid'].get(result):
            self.returns.append((cycle+self.rng.randrange(3, 14), outputs['auto_client_out_a_bits_source'].get(result),
                                 outputs['auto_client_out_a_bits_address'].get(result)))
        if values.get('auto_client_out_d_valid'):
            self.beat ^= 1
            if not self.beat:
                self.returns.pop(0)
