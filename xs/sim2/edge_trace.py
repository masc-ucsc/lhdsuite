"""Emit the Pyrope half of rtl.py or compare both engines at each active edge."""
import argparse
from itertools import zip_longest
from pathlib import Path

MONITOR = '''const system=import("../core/pyrope2/WideSystem.WideSystem")
pub mod Edge(clock:Clock, reset:Reset, run:U1, load:U1, slot:U9, word:U64, fetchEnable:U1, dataEnable:U1, injectFault:U16)
 -> (present:U1@[], pc:U64@[], vstart:U17@[], request:U1@[], store:U1@[], readback:U64@[],
     count:U7@[], pcs:U4096@[], issued:U16@[], trap:U1@[], cause:U64@[], tval:U64@[]) {
  const cpu=system(clock, reset, run, load, slot, word, fetchEnable, dataEnable, injectFault, probe=0, probeKey=0)
  present=U1(cpu.occupancy!=0)
  pc=cpu.pc
  vstart=cpu.vstart
  request=cpu.request
  store=cpu.store
  readback=cpu.readback
  // Sample exactly what the Verilog monitor sees before the rising edge.
  reg n:U7=nil
  reg paths:U4096=nil
  reg mask:U16=nil
  reg exception:U1=nil
  reg reason:U64=nil
  reg value:U64=nil
  count=n
  pcs=paths
  issued=mask
  trap=exception
  cause=reason
  tval=value
  n=cpu.retired
  paths=cpu.pcs
  mask=cpu.issued
  exception=cpu.trap
  reason=cpu.cause
  value=cpu.tval
}'''


def emit(images, no_stalls, words=512):
    print(MONITOR.replace("slot:U9", f"slot:U{words.bit_length()-1}").replace("system(clock", f"system<words={words}>(clock"))
    for path in images:
        name = path.stem
        print(f'''
test Edge.{name} {{
  mut d=Edge
  d.run=0
  d.load=0
  d.fetchEnable=0
  d.dataEnable=0
  d.injectFault=0
  d.slot=0
  d.word=0
  d.reset=true
  step
  d.reset=false
  d.load=1
  tick {words} {{
    d.slot=clock
    step
  }}''')
        if name == 'partial':
            print('  d.slot=136\n  step\n  d.slot=137\n  step')
        data = bytes.fromhex(path.read_text())
        for i in range(0, len(data), 8):
            word = int.from_bytes(data[i:i+8], 'little')
            print(f'  d.slot={i//8}\n  d.word={word:#x}\n  step')
        print(f'''  d.load=0
  mut done=false
  mut breaks:U3=0
  mut served=false
  const recover={str(name in ('machine', 'machineFirst')).lower()}
  // The default LLC initializes 8192 sets before the first refill.
  tick 11264 {{
    d.run=U1(!done)
    d.fetchEnable={1 if no_stalls else 'U1(clock%4!=0)'}
    d.dataEnable={1 if no_stalls else 'U1(clock%8>=3)'}
    if recover {{
      if d.present!=0 and d.pc==0x80000100 {{served=true}}
      d.injectFault=if !served and d.request!=0 and d.store==0 and d.vstart<=2 {{
        (256 >> (4*d.vstart#[0..+2]))#[0..+16]
      }} else {{ 0 }}
    }}
    step
    if !done {{
      puts("EDGE {name} {{clock}} {{d.count}} {{d.issued}} {{d.trap}} {{d.cause}}")
      for i in 0..<64 {{
        if i<d.count {{
          const pc=d.pcs#[64*i..+64]
          puts("PC {name} {{clock}} {{pc}}")
        }}
      }}
      if d.trap!=0 {{
        if d.cause==5 {{assert(d.tval==0x80000408)}}
        if d.cause==3 {{
          if breaks=={4 if name == 'machineTriggers' else 0} {{done=true}}
          wrap breaks+=1
        }}
        else {{assert(recover and (d.cause==2 or d.cause==5))}}
      }}
    }}
  }}
  assert(done)
  d.run=0''')
        for i, word in enumerate(path.with_suffix('.sig').read_text().split()):
            value = 16 if word == 'VLENB' else int(word, 16)
            print(f'  d.slot={128+i}\n  step\n  assert(d.readback=={value:#x})')
        print('}')


def native(lines):
    current = None
    for line in lines:
        fields = line.rsplit(':puts:', 1)[-1].split()
        if not fields:
            continue
        if fields[0] == 'EDGE':
            if current:
                yield current
            _, name, cycle, count, mask, trap, cause = fields
            current = name, int(cycle), int(count), [], int(mask), int(trap), int(cause) if int(trap) else 0
        if fields[0] == 'PC':
            _, name, cycle, pc = fields
            if not current or current[:2] != (name, int(cycle)):
                raise ValueError(line)
            current[3].append(int(pc))
    if current:
        yield current


def rtl(lines):
    for line in lines:
        if line.startswith('TRACE,'):
            _, name, cycle, count, pcs, mask, trap, cause = line.split(',')
            yield name, int(cycle), int(count), [int(pc, 16) for pc in pcs.split('|') if pc], int(mask, 16), int(trap), int(cause, 16)


def compare(sim, verilog):
    cycles = commits = 0
    seen = {}
    for a, b in zip_longest(native(sim), rtl(verilog)):
        if a != b:
            raise ValueError(f'First differing edge\nlhd sim {a}\nVerilator {b}')
        name, cycle, count, pcs, *_ = a
        if cycle != seen.get(name, 0) or len(pcs) != count:
            raise ValueError(f'Malformed edge {a}')
        seen[name] = cycle + 1
        cycles += 1
        commits += count
    for lines, prefix in ((sim, 'Edge.'), (verilog, '')):
        passed = [line.strip()[5+len(prefix):] for line in lines if line.strip().startswith('PASS ' + prefix)]
        if not seen or sorted(passed) != sorted(seen):
            raise ValueError(f'Incomplete signatures {passed} for {list(seen)}')
    print(f'{len(seen)} image(s), {cycles} matching edges, {commits} retired instructions')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sim', type=Path)
    parser.add_argument('verilator', type=Path)
    args = parser.parse_args()
    compare(args.sim.read_text().splitlines(), args.verilator.read_text().splitlines())
