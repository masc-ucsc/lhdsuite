"""Generate Pyrope host transactions from little-endian memory images."""
import sys
from pathlib import Path

from ipc.prepare import BRANCH, FORWARD, REGULAR, source

ROOT = Path(__file__).resolve().parents[1] / 'programs'


def emit(program, vlen, profile, training=False, long=False):
    ooo = profile.startswith("ooo")
    name = program.stem
    path = ROOT / 'training' / ('long.hex' if long else program.name) if training or long else program
    image = bytes.fromhex(path.read_text())
    if len(image) > 1024:
        raise ValueError(f'{name} overlaps the signature')
    print(f'''
test Boot.{name}{'Training' if training else 'Long' if long else ''} {{
  mut d=Boot
  d.run=0
  d.fetchEnable=0
  d.dataEnable=0
  d.injectFault=0
  d.load=0
  d.slot=0
  d.word=0
  d.reset=true
  step
  d.reset=false
  d.load=1''')
    if name == 'partial':
        print('  d.slot=136\n  d.word=0\n  step\n  d.slot=137\n  step')
    for i in range(0, len(image), 8):
        word = int.from_bytes(image[i:i+8], 'little')
        print(f'  d.slot={i//8}\n  d.word={word:#x}\n  step')
    print('  d.load=0')
    print('  const recover=' + ('true' if name in ('machine', 'machineBase', 'machineFirst') else 'false'))
    # The injected fault is at byte 8 of the four-element e32 load.
    # An aligned wide request can cover that byte before vstart reaches 2.
    inject = '(256 >> (4*d.vstart#[0..+2]))#[0..+16]' if ooo else 'U1(d.vstart==2)'
    print('''  mut served=false
  mut finished=false
  mut breaks:U3=0
  mut count:U32=0
  mut lineAllocations:U16=0
  mut peak:U16=0
  mut seen:U17=0
  mut retries:U16=0
  tick 10240 {
    d.run=U1(!finished)
    d.fetchEnable=U1(clock%4!=0)
    d.dataEnable=U1(clock%8>=3)
    if recover {
      if d.present!=0 and d.pc==0x80000100 {served=true}
      d.injectFault=if !served and d.request!=0 and d.store==0 and d.vstart<=2 { ''' + inject + ''' } else { 0 }
    }
    step
    if !finished {
      seen|=d.events
      wrap retries+=d.events#[3]
      wrap count+=d.retired
      wrap lineAllocations+=d.events#[6]
      if d.retired>peak {peak=d.retired}
    }
    if !finished and d.trap!=0 {
      puts("trap at {d.pc} cause {d.cause} tval {d.tval} after {count} retired")
      if d.cause==5 {assert(d.tval==0x80000408,"fault address inside load beat")}
      if d.cause==3 {
        if breaks==''' + ('4' if name == 'machineTriggers' else '0') + ''' {finished=true}
        wrap breaks+=1
      }
      else {assert(recover and (d.cause==2 or d.cause==5))}
    }
  }
  assert(finished and count!=0)''')
    if name in ('specChain', 'machineSpec') and ooo:
        print('  puts("Wakeup events {seen}")')
    if ooo and name == 'specChain':
        if profile == 'oooNoWake':
            print('  assert((seen & 0x7f80)==0,"no early consumer when disabled")')
        else:
            print('  assert((seen & 0x7f80)==0x7f80,"integer, branch, FP and LSQ wake/cancel paths")')
    if ooo and name in ('vectorSplit', 'vectorGroupLoad'):
        print(f'  assert(seen#[16]=={int(profile != "oooNoWake")},"vector load wakeup")')
    if ooo and name == 'machineSpec':
        print('  assert(seen#[15]!=0,"speculative TLB miss and replay")')
    if name == 'replay' and ooo:
        print('  puts("LSQ events {seen} retries {retries}")')
        if training:
            # Divider retries allow the later trained store to resolve first.
            # Waiting for that store still leaves an older alias and retrains the pair.
            expected = 0 if profile == 'ooo256' else 2
            print(f'  assert(retries=={expected},"learn the repeated load/store pair")')
        print('  assert(seen#[0]!=0,"store forwarding")')
        if profile == 'ooo256':
            print('  assert((seen & 14)==0,"speculation disabled")')
        elif training or long:
            print('  assert((seen & 14)==14,"speculate, detect and replay")')
    if ooo and name in ('s2v', 'v2v', 'mixed'):
        print('  assert(seen#[4]!=0,"fully forwarded vector load")')
    if ooo and name == 'partial':
        print('  assert(seen#[5]!=0,"partially forwarded vector load")')
    if name == 'copy' and profile in ('ooo', 'ooo256'):
        # Four destination lines fit below the nine-line eviction threshold.
        # Loads at the ROB head must not split a line by draining it early.
        print('  assert(lineAllocations==4,"copy must coalesce all eight stores per line")')
    if name == 'throughput':
        print('  assert(count==426)')
        if ooo:
            print('  assert(peak>=2)')
    words = program.with_suffix('.sig').read_text().split()
    for i, word in enumerate(words):
        if word == 'VLENB':
            word = f'{vlen // 8:x}'
        print(f'  d.slot={128+i}\n  step\n  assert(d.readback==0x{word},"{name} signature word {i}")')
    print('}')


if __name__ == '__main__':
    profile = sys.argv[1]
    config = {
        'ooo': 'cfg.standard',
        'oooWait': 'cfg.params(storeSets=false)',
        'oooNoWake': 'cfg.params(specWake=false)',
        'oooSmall': 'cfg.small',
        'ooo256': ('cfg.params(vlen=256,loadSpeculation=false,storeSets=false,decodeWidth=4,renameWidth=4,commitWidth=4,rabWidth=4,'
                   'alus=4,branches=2,muls=1,intPregs=80,robSize=40,branchEntries=6,issueEntries=8)'),
        'oooBase': 'cfg.params(ubtb=false,hasH=false,fLen=0,hasB=false,hasZbc=false,hasZbkb=false,hasZbkx=false,hasZicond=false,hasZimop=false,hasM=false,hasVPU=false,hasC=false,hasA=false)',
        'standard': 'cfg.standard',
        'wide': 'cfg.params(vlen=256)',
        'base': 'cfg.params(hasH=false,fLen=0,hasB=false,hasZbc=false,hasZbkb=false,hasZbkx=false,hasZicond=false,hasZimop=false,hasM=false,hasVPU=false,hasC=false,hasA=false)',
    }[profile]
    ooo = profile.startswith('ooo')
    events = ('lsq.forwarded', 'lsq.speculative', 'lsq.violation', 'lsq.replay', 'vectorFull', 'vectorPartial',
              'storeAccepted & (cpu.combined ^ 1)', 'lsq.predicted', 'lsq.canceled', 'lsq.rejected', 'lsq.baseCancel',
              'lsq.addrCancel', 'lsq.dataCancel', 'lsq.fpPredicted', 'lsq.fpCanceled', 'lsq.tlbRetry', 'vectorWake')
    event_mask = ' | '.join(f'((cpu.{signal}) << {bit})' for bit, signal in enumerate(events))
    module = 'WideSystem' if ooo else 'XSSystem'
    print('const cfg=import("../common/pyrope2/XSConfig")')
    print(f'const system=import("../core/pyrope2/{module}.{module}")')
    print('''
pub mod Boot(clock:Clock,reset:Reset,run:U1,load:U1,slot:U9,word:U64,fetchEnable:U1,dataEnable:U1,injectFault:FAULTWIDTH)
 -> (events:U17@[],present:U1@[],retired:U16@[],pc:U64@[],trap:U1@[],cause:U64@[],tval:U64@[],vstart:U17@[],request:U1@[],store:U1@[],readback:U64@[]) {
  const profile=CONFIG
  const cpu=system<C=profile>(clock,reset,run,load,slot,word,fetchEnable,dataEnable,injectFaultPROBE)
  reg sampled:U17:[reset_pin=reset]=0
  events=sampled
  sampled=EVENTS
  present=PRESENT
  // Sample the transfer at the edge. A new memory stall can change
  // combinational retirement before the next step.
  reg accepted:U16:[reset_pin=reset]=0
  retired=accepted
  accepted=RETIRED
  pc=cpu.pc
  trap=cpu.trap
  cause=cpu.cause
  tval=cpu.tval
  vstart=cpu.vstart
  request=cpu.request
  store=cpu.store
  readback=cpu.readback
}'''.replace('CONFIG', config).replace('FAULTWIDTH', 'U16' if ooo else 'U1')
       .replace('PROBE', ',probe=0,probeKey=0' if ooo else '')
       .replace('EVENTS', event_mask if ooo else '0')
       .replace('PRESENT', 'U1(cpu.occupancy!=0)' if ooo else '1')
       .replace('RETIRED', 'cpu.retired' if ooo else 'cpu.commit'))
    images = sorted(ROOT.glob('*.hex'))
    if profile not in ('base', 'oooBase', 'oooWait'):
        images.extend(source(name) for name in (*FORWARD, *BRANCH, *REGULAR))
    for path in images:
        if profile == 'oooNoWake' and path.stem not in ('specChain', 'machineSpec', 'copy', 'fpports', 'vectorSplit', 'vectorGroupLoad'):
            continue
        if (path.stem == 'machineBase') != (profile in ('base', 'oooBase')):
            continue
        vlen = 256 if profile in ('wide', 'ooo256') else 128
        if profile != 'oooWait':
            emit(path, vlen, profile)
        if ooo and path.stem == 'replay':
            emit(path, vlen, profile, training=True)
            if profile != 'oooWait':
                emit(path, vlen, profile, long=True)
