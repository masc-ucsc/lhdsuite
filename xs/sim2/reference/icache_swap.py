"""Instruction miss unit pins and a two-beat TileLink responder."""


def connect(bind, fields, join, wires, used):
    fields('', 'io_', dict(fence='fencei', flush='flush', sleep='wfi_wfiReq', safe='wfi_wfiSafe',
                           ready='memAcquire_ready', acquire='memAcquire_valid', source='memAcquire_bits_source',
                           address='memAcquire_bits_address', selectWay='victim_req_valid',
                           index='victim_req_bits_vSetIdx', victim='victim_resp_way', response='resp_valid',
                           write='metaWrite_req_valid', metaCode='metaWrite_req_bits_entry_code'))
    for name in ('fetch', 'prefetch'):
        root = 'io_'+name+'Req_'
        fields('', root, {name+'Ready': 'ready', name+'Valid': 'valid'})
        fields(name+'.', root+'bits_', dict(block='blkPAddr', index='vSetIdx'))
    bind('grant.valid', 'io_memGrant_valid')
    fields('grant.', 'io_memGrant_bits_', {k: k for k in ('source', 'opcode', 'data', 'corrupt', 'denied')})
    fields('refill.', 'io_resp_bits_', dict(block='blkPAddr', index='vSetIdx'))
    fields('', 'io_resp_bits_', dict(ways='waymask', data='data', maybe='maybeRvcMap', corrupt='corrupt', denied='denied'))
    bind('dataCode', join(*(f'io_dataWrite_req_bits_entries_{i}_code' for i in reversed(range(8)))))

    def alias(name, expr):
        wires.append(f'  assign {name} = {expr};')
        used.add(name)

    alias('io_memAcquire_bits_user_alias', 'io_victim_req_bits_vSetIdx[7:6]')
    alias('io_dataWrite_req_valid', 'io_metaWrite_req_valid')
    for dst in ('meta', 'data'):
        for field in ('waymask', 'vSetIdx'):
            alias(f'io_{dst}Write_req_bits_{field}', 'io_resp_bits_'+field)
    for i in range(8):
        alias(f'io_dataWrite_req_bits_entries_{i}_data', f'io_resp_bits_data[{64*i}+:64]')
    alias('io_metaWrite_req_bits_entry_meta_phyTag', 'io_resp_bits_blkPAddr[41:6]')
    alias('io_metaWrite_req_bits_entry_meta_maybeRvcMap', 'io_resp_bits_maybeRvcMap')
    alias('gatewayIn_packed_0_bore', join('io_metaWrite_req_valid', "16'b0", 'io_resp_bits_blkPAddr',
                                         "6'b0", 'io_resp_bits_data', "8'hff", "7'b0", 'io_hartId', "8'b0"))
    # Size only feeds the stock TileLink protocol assertion. The responder
    # generates complete, aligned 64-byte lines.
    used.update(('io_hartId', 'io_memGrant_bits_size'))


class Traffic:
    def __init__(self, rng):
        self.rng = rng
        self.outstanding = []
        self.returning = None
        self.held = {}

    def drive(self, cycle):
        rng = self.rng
        values = dict(io_hartId=1, io_fencei=int(not rng.randrange(263)), io_flush=int(not rng.randrange(49)),
                      io_wfi_wfiReq=int(not rng.randrange(17)), io_memAcquire_ready=int(rng.randrange(4) != 0),
                      io_victim_resp_way=rng.randrange(4))
        for kind in ('fetch', 'prefetch'):
            root = 'io_'+kind+'Req_'
            if kind not in self.held and rng.randrange(3):
                line = rng.randrange(12) if rng.randrange(2) else rng.getrandbits(42)
                self.held[kind] = (line, line % 64 + 64*rng.choice((0, 0, 1, 2, 3)))
            line, index = self.held.get(kind, (0, 0))
            values.update({root+'valid': int(kind in self.held), root+'bits_blkPAddr': line, root+'bits_vSetIdx': index})
        if self.returning is None and self.outstanding and rng.randrange(4):
            idx = rng.randrange(len(self.outstanding))
            self.returning = [self.outstanding.pop(idx), 2, int(not rng.randrange(51))]
        if self.returning and rng.randrange(6):
            source, beats, denied = self.returning
            values.update(io_memGrant_valid=1, io_memGrant_bits_opcode=1, io_memGrant_bits_size=6,
                          io_memGrant_bits_source=source, io_memGrant_bits_data=rng.getrandbits(256),
                          io_memGrant_bits_denied=denied, io_memGrant_bits_corrupt=denied or int(not rng.randrange(41)))
            self.returning[1] -= 1
            if beats == 1:
                self.returning = None
        return values

    def advance(self, values, outputs, result):
        if values.get('io_memAcquire_ready') and outputs['io_memAcquire_valid'].get(result):
            self.outstanding.append(outputs['io_memAcquire_bits_source'].get(result))
        for kind in ('fetch', 'prefetch'):
            if outputs['io_'+kind+'Req_ready'].get(result) or values.get('io_fencei') or (kind == 'prefetch' and values.get('io_flush')):
                self.held.pop(kind, None)
