"""Generate Pyrope host transactions from little-endian memory images."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'programs'


def emit(program, vlen):
    name = program.stem
    image = bytes.fromhex(program.read_text())
    if len(image) > 1024:
        raise ValueError(f'{name} overlaps the signature')
    print(f'''
test Boot.{name} {{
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
    for i in range(0, len(image), 8):
        word = int.from_bytes(image[i:i+8], 'little')
        print(f'  d.slot={i//8}\n  d.word={word:#x}\n  step')
    print('  d.load=0')
    print('  const recover=' + ('true' if name in ('machine', 'machineBase') else 'false'))
    print('''  mut served=false
  mut finished=false
  mut count:U32=0
  tick 2048 {
    d.run=U1(!finished)
    d.fetchEnable=U1(clock%4!=0)
    d.dataEnable=U1(clock%8>=3)
    if recover {
      if d.pc==0x80000100 {served=true}
      d.injectFault=U1(!served and d.vstart==2 and d.request!=0 and d.store==0)
    }
    step
    if !finished and d.commit!=0 {wrap count+=1}
    if !finished and d.trap!=0 {
      puts("trap at {d.pc} cause {d.cause} tval {d.tval} after {count} retired")
      if d.cause==3 {finished=true}
      else {assert(recover and (d.cause==2 or d.cause==5))}
    }
  }
  assert(finished and count!=0)''')
    words = program.with_suffix('.sig').read_text().split()
    for i, word in enumerate(words):
        if word == 'VLENB':
            word = f'{vlen // 8:x}'
        print(f'  d.slot={128+i}\n  step\n  assert(d.readback==0x{word},"{name} signature word {i}")')
    print('}')


if __name__ == '__main__':
    profile = sys.argv[1]
    config = {
        'standard': 'cfg.standard',
        'wide': 'cfg.params(vlen=256)',
        'base': 'cfg.params(hasM=false,hasVPU=false,hasC=false,hasA=false)',
    }[profile]
    print('''const cfg=import("../common/pyrope2/XSConfig")
const system=import("../core/pyrope2/XSSystem.XSSystem")''')
    print('''
pub mod Boot(clock:Clock,reset:Reset,run:U1,load:U1,slot:U9,word:U64,fetchEnable:U1,dataEnable:U1,injectFault:U1)
 -> (pc:U64@[],commit:U1@[],trap:U1@[],cause:U64@[],tval:U64@[],vstart:U17@[],request:U1@[],store:U1@[],readback:U64@[]) {
  const profile=CONFIG
  const cpu=system<C=profile>(clock,reset,run,load,slot,word,fetchEnable,dataEnable,injectFault)
  pc=cpu.pc
  commit=cpu.commit
  trap=cpu.trap
  cause=cpu.cause
  tval=cpu.tval
  vstart=cpu.vstart
  request=cpu.request
  store=cpu.store
  readback=cpu.readback
}'''.replace('CONFIG', config))
    for path in sorted(ROOT.glob('*.hex')):
        if (path.stem == 'machineBase') != (profile == 'base'):
            continue
        emit(path, 256 if profile == 'wide' else 128)
