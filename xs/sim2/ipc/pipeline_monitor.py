"""Add decode, rename and dispatch probes to a private prepare.py tree."""
import re
import sys
from pathlib import Path


def instrument(directory):
    root = Path(directory) / 'xs'
    bundle = 'trace:U2068@[], '

    def edit(path, anchor, before):
        path = root / (path + '.prp')
        text = path.read_text()
        # The Pyrope formatter realigns neighbouring port assignments.
        pattern = r'[ \t]+'.join(re.escape(piece) for piece in re.split(r'[ \t]+', anchor))
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1:
            raise ValueError(f'{path}: expected one {anchor}')
        offset = matches[0].start()
        path.write_text(text[:offset] + before + text[offset:])

    backend = 'backend/pyrope2/IntBackend'
    core = 'core/pyrope2/WideCore'
    system = 'core/pyrope2/WideSystem'
    monitor = 'sim2/ipc/Monitor'
    dp = 'backend/pyrope2/IntDatapath'
    edit(dp, '  wb:[C.exus]u.Result<C>@[]', '  executing:U108@[],\n')
    edit(dp, '  mut capture:', '  cassert(C.exus == 9)\n  executing = 0\n')
    edit(dp, '    const op    = pipeOps[i]', '''    executing#[12*i..+12] = (pipeOps[i].slot << 1) | valid
''')
    for path in (backend, core):
        edit(path, 'sample:[', bundle)
    edit(system, 'stages:U8@[]', bundle)
    edit(monitor, 'cause:U64@[]', bundle)
    edit(backend, '  fire       = issue', '''  cassert(C.renameWidth == 8 and C.decodeWidth == 8 and C.opSlots == 1280)
  mut lanes:U2068 = ring.head << 1944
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
  trace = lanes | (dp.executing << 1960)
''')
    edit(core, '  sample     = back.sample', '  trace = back.trace\n')
    edit(system, '  stages      = cpu.stages', '  trace = cpu.trace\n')
    edit(monitor, '  reg n:U7', '''  reg sampled:U2068 = nil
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
      for j in 0..<9 {
        const ex = d.trace#[(1960+j*12)..+12]
        if ex#[0] != 0 {
          const tag = ex#[1..+11]
          puts("EXEC NAME {clock} {j} {tag}")
        }
      }
      if d.count != 0 {
        const head = d.trace#[1944..+16]
        puts("HEAD NAME {clock} {head}")
      }
'''.replace('NAME', name))


if __name__ == '__main__':
    instrument(sys.argv[1])
