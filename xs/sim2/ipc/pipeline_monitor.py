"""Add decode, rename and dispatch probes to a private prepare.py tree."""
import re
import sys
from pathlib import Path


def instrument(directory):
    root = Path(directory) / 'xs'
    bundle = 'trace:U1960@[], '

    def edit(path, anchor, before):
        path = root / (path + '.prp')
        text = path.read_text()
        if text.count(anchor) != 1:
            raise ValueError(f'{path}: expected one {anchor}')
        path.write_text(text.replace(anchor, before + anchor))

    backend = 'backend/pyrope2/IntBackend'
    core = 'core/pyrope2/WideCore'
    system = 'core/pyrope2/WideSystem'
    monitor = 'sim2/ipc/Monitor'
    for path in (backend, core):
        edit(path, 'sample:[', bundle)
    edit(system, 'stages:U8@[]', bundle)
    edit(monitor, 'cause:U64@[]', bundle)
    edit(backend, '  fire       = issue', '''  cassert(C.renameWidth == 8 and C.decodeWidth == 8 and C.opSlots == 1280)
  mut lanes:U1960 = ring.head << 1944
  for j in 0..<8 {
    if take#[j] != 0 and rat.accept != 0 {
      lanes |= ((batch[j].pc << 1) | 1) << (81*j)
    }
    if rat.fire#[j] != 0 {
      lanes |= ((rat.ops[j].slot << 65) | (rat.ops[j].inst.pc << 1) | 1) << (81*(8+j))
    }
    if issue#[j] != 0 {
      lanes |= ((dispatch[j].slot << 65) | (dispatch[j].inst.pc << 1) | 1) << (81*(16+j))
    }
  }
  trace = lanes
''')
    edit(core, '  sample     = back.sample', '  trace = back.trace\n')
    edit(system, '  stages      = cpu.stages', '  trace = cpu.trace\n')
    edit(monitor, '  reg n:U7', '''  reg sampled:U1960 = nil
  trace = sampled
  sampled = core.trace
''')
    path = root / (monitor + '.prp')
    names = re.findall(r'puts\("EVENT (\w+) ', path.read_text())
    if not names:
        raise ValueError('Expected prepare.py IPC tests')
    for name in names:
        edit(monitor, f'      if d.flags!=0 {{ puts("EVENT {name} ', '''      for i in 0..<24 {
        const sample = d.trace#[i*81..+81]
        if sample#[0] != 0 {
          const pc = sample#[1..+64]
          const tag = sample#[65..+16]
          puts("LANE NAME {clock} {i} {pc} {tag}")
        }
      }
      if d.count != 0 {
        const head = d.trace#[1944..+16]
        puts("HEAD NAME {clock} {head}")
      }
'''.replace('NAME', name))


if __name__ == '__main__':
    instrument(sys.argv[1])
