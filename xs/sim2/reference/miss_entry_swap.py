"""Bind a MissEntry including all observation, arbitration and forwarding ports."""


def connect(bind, fields, join, wires, used):
    fields('', 'io_', dict(slot='id', alloc='miss_req_pipe_reg_alloc', merge='miss_req_pipe_reg_merge',
                           acquired='acquire_fired_by_pipe_reg', pf='queryME_0_req_bits_pf_source',
                           acquireReady='mem_acquire_ready', finishReady='mem_finish_ready', hint='l2_hint_valid',
                           mainReady='main_pipe_req_ready', response='main_pipe_resp', refilled='main_pipe_refill_resp',
                           replay='main_pipe_replay', evict='main_pipe_evict_BtoT_way', victim='main_pipe_next_evict_way',
                           storeOnly='l2_pf_store_only', head='rob_head_query_vaddr', check='rob_head_query_query_valid',
                           sleep='wfi_wfiReq', ready='primary_ready', canMerge='load_merge_ready', acquire='mem_acquire_valid',
                           finish='mem_finish_valid', sink='mem_finish_bits_sink', channel='channel_sel', wake='refill_to_ldq_valid',
                           issue='main_pipe_req_valid', refill='refill_info_valid', trainingPC='refill_train_bits_pc',
                           cycles='refill_train_bits_refillLatency', blockProbe='probe_block', blockReplace='replace_block',
                           valid='req_addr_valid', isUpgrade='req_isBtoT', hasStore='req_hasStore', atHead='rob_head_query_resp',
                           prefetch='prefetch_occupied', safe='wfi_wfiSafe'))
    for key in ('probe', 'replace'):
        fields(key+'.', f'io_{key}_req_bits_', dict(addr='addr', vaddr='vaddr'))
    req = 'io_miss_req_pipe_reg_req_'
    main = 'io_main_pipe_req_bits_'
    both = dict(source='source', pf='pf_source', cmd='cmd', addr='addr', vaddr='vaddr', word='word_idx',
                amo='amo_data', mask='amo_mask', compare='amo_cmp', id='id')
    fields('req.', req, both)
    fields('main.', main, both)
    fields('', req, dict(alias='vaddrAlias', pc='pc', full='full_overwrite', state='req_coh_state', upgrade='isBtoT',
                         ways='occupy_way', ntl='isNtl', store='store_data', bytes='store_mask'))
    fields('', main, dict(index='miss_id', occupied='occupy_way', failed='miss_fail_cause_evict_btot', access='access', nonTemporal='isNtl'))
    fields('', 'io_mem_acquire_bits_', dict(opcode='opcode', param='param', source='source', requestAlias='user_alias',
                                           vpn='user_vaddr', origin='user_reqSource', needHint='user_needHint'))
    bind('grant.valid', 'io_mem_grant_valid')
    fields('grant.', 'io_mem_grant_bits_', {n: n for n in ('opcode', 'param', 'size', 'sink', 'denied', 'corrupt', 'data')})
    fields('', 'io_refill_to_ldq_bits_', dict(wakeAddr='addr', raw='data_raw', hasData='hasdata', done='refill_done'))
    fields('', 'io_refill_info_bits_', dict(data='store_data', permission='miss_param', denied='error_tl_denied',
                                          corrupt='error_tl_corrupt', latency='refill_latency'))
    fields('', 'io_forwardInfo_', dict(fromStore='isFromStore', written='store_mask', first='firstbeat_valid', last='lastbeat_valid'))
    bind('claim', join(*(f'io_primary_claim_{i}' for i in reversed(range(4)))))
    for i in range(4):
        fields(f'query.{i}.', f'io_queryME_{i}_req_bits_', dict(source='source', addr='addr', alias='vaddrAlias'))
    for key, suffix in [('secondary', 'secondary_ready'), ('matched', 'block_match')]:
        bind(key, join(*(f'io_queryME_{i}_{suffix}' for i in reversed(range(4)))))
    # Valid/cancel and writeback collision feed only non-synthesis assertions.
    for i in range(4):
        used.update((f'io_wbq_block_miss_req_{i}', f'io_queryME_{i}_req_valid', f'io_queryME_{i}_req_bits_cancel'))
    copies = dict(mem_acquire_bits_address='addr', refill_train_bits_vaddr='vaddr', refill_train_bits_metaSource='pf_source',
                  occupy_way='occupy_way', req_addr_bits='addr', req_vaddr_bits='vaddr', forwardInfo_paddr='addr')
    aliases = {'io_'+k: main+v for k, v in copies.items()}
    aliases.update(io_refill_train_valid='io_refill_info_valid', io_req_vaddr_valid='io_req_addr_valid',
                   io_forwardInfo_inflight='io_req_addr_valid', io_l1Miss='io_req_addr_valid', io_matched='io_queryME_0_block_match',
                   io_forwardInfo_denied='io_refill_info_bits_error_tl_denied', io_forwardInfo_corrupt='io_refill_info_bits_error_tl_corrupt')
    for i in range(32):
        aliases[f'io_forwardInfo_raw_data_{i}'] = f'io_refill_info_bits_store_data[{16*i}+:16]'
    for name, src in aliases.items():
        used.add(name)
        wires.append(f'  assign {name} = {src};')
