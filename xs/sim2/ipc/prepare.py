"""Build byte-identical boot images and a no-stall Pyrope retirement monitor."""
import argparse
import shutil
from pathlib import Path

XS = Path(__file__).resolve().parents[2]
IMAGES = XS / 'programs'
FORWARD = ['s2s', 's2v', 'v2s', 'v2v', 'mixed', 'partial', 'lowpart', 'warm']
BRANCH = ['calls', 'nested', 'recurse', 'pattern']
REGULAR = ['counter', 'copy']
STRESS = ['widealu', 'chaos', 'poison']
TIMING = [*STRESS, 'calls128', 'nested', 'pattern', 'recurse', *REGULAR, 'dependent', 'hot', 'conflict',
          'throughput', 'replay128']
DEFAULT = ['dependent', 'hot', 'conflict', 'throughput', 'divide', 'integer', 'replay', 'vector', 'vindex', 'vmove',
           'vscalar', 'vmask', 'vquot', *FORWARD, *BRANCH, *REGULAR]


def source(name):
    if name in ('privilege', 'nestedvm', 'pages', 'softirq'):
        return IMAGES / 'exceptions' / f'{name}.hex'
    if name not in DEFAULT + TIMING + ['vrestart', 'vaddWide', 'vexpand', 'vbitmanip', 'vcarry', 'vwide', 'vstream', 'dualGroup', 'groupForward', 'vectorGroupLoad', 'vectorSplit', 'multiReplay', 'multiStore', 'specChain', 'drain', 'spair', 'vrename', 'vgroup', 'vrenameMove', 'vfixed', 'vscale', 'floating', 'fpissue', 'bits', 'vfloat', 'vfmask', 'vfdivide']:
        raise ValueError(f'Unsupported IPC program {name}')
    return next(p for p in [IMAGES / f'{name}.hex', IMAGES / 'ipc' / f'{name}.hex'] if p.is_file())


def emit(out, name, image, signature, arch=False):
    final = '''for j in 0..<32 {
          puts("STATE NAME {j} {d.fImage#[j*64..+64]} {d.vImage#[j*128..+128]}")
        }'''.replace("NAME", name) if arch else ""
    observe = ('puts("RETIRE ' + name + ' {clock} {pc} {d.dest#[5*i..+5]} {d.values#[64*i..+64]}")') if arch else ""
    print(f'''
test Monitor.{name} {{
  mut d = Monitor
  d.reset=true
  d.run=0
  d.load=0
  d.slot=0
  d.word=0
  step
  d.reset=false
  d.load=1''', file=out)
    for i in range(0, len(image), 8):
        word = int.from_bytes(image[i:i+8], 'little')
        print(f'  d.slot={i//8}\n  d.word={word:#x}\n  step', file=out)
    if name in ('privilege', 'nestedvm', 'pages', 'softirq'):
        # Stop at the guest breakpoint. The handler spins on the stock model.
        print('''  d.load=0
  d.run=1
  mut done=false
  tick 11264 {
    d.run=U1(!done)
    step
    if !done {
      if d.flags!=0 { puts("EVENT {clock} {d.flags}") }
      for i in 0..<64 {
        if i<d.count {
          const pc=d.pcs#[64*i..+64]
          puts("COMMIT {clock} {pc}")
        }
      }
    }
    if !done and d.trap!=0 {
      puts("FAULT {clock} {d.trapPC} {d.cause}")
      done=d.cause==3
    }
  }
  assert(done)
}''', file=out)
        return
    print(f'''  d.load=0
  mut done=false
  // Allow the 8192-set OpenLLC directory sweep before guest execution.
  tick {14336 if name == 'chaos' else 12801} {{
    d.run=U1(!done)
    step
    if !done {{
      if d.flags!=0 {{ puts("EVENT {name} {{clock}} {{d.flags}}") }}
      for i in 0..<64 {{
        if i<d.count {{
          const pc=d.pcs#[64*i..+64]
          puts("PC {name} {{clock}} {{pc}}")
          {observe}
        }}
      }}
      if d.trap!=0 {{
        puts("BREAK {name} {{clock}} {{d.trapPC}}")
        puts("END {name} {{clock}} {{d.cause}}")
        {final}
        assert(d.cause==3)
        done=true
      }}
    }}
  }}
  assert(done)
  d.run=0''', file=out)
    for i, word in enumerate(signature):
        value = 16 if word == 'VLENB' else int(word, 16)
        print(f'  d.slot={128+i}\n  step\n  assert(d.readback=={value:#x})', file=out)
    print('}', file=out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--no-load-wake', action='store_true', help='wait for scalar load writeback')
    p.add_argument("--no-load-tlb", action="store_true", help="serialize protected and translated loads")
    p.add_argument('--no-ras', action='store_true', help='disable both Pyrope return predictors')
    p.add_argument('--no-abtb', action='store_true', help='use the micro BTB alone at S1')
    p.add_argument('--no-tage', action='store_true', help='use main BTB base direction counters')
    p.add_argument('--arch', action='store_true', help='compare integer retirement groups and final FP and vector images')
    p.add_argument('work', type=Path)
    p.add_argument('names', nargs='*')
    args = p.parse_args()
    dest = args.work / 'xs'
    for folder in ['core', 'cache', 'common', 'frontend', 'backend', 'mem']:
        shutil.copytree(XS / folder, dest / folder, dirs_exist_ok=True)
    shared = args.work / 'chipyard/pyrope2'
    shared.mkdir(exist_ok=True, parents=True)
    for unit in ['AMOALU', 'CSRMap', 'RVCExpander', 'Float', 'FloatExec', 'FloatMath']:
        shutil.copy(XS.parent / 'chipyard/pyrope2' / f'{unit}.prp', shared)
    monitor = dest / 'sim2/ipc/Monitor.prp'
    monitor.parent.mkdir(exist_ok=True, parents=True)
    with monitor.open('w') as out:
        driver = Path(__file__).with_name('Monitor.prp').read_text()
        disabled = [name + '=false' for name in ('ras', 'abtb', 'tage') if getattr(args, 'no_' + name)]
        if args.no_load_wake:
            disabled.append('specWake=false')
        if args.no_load_tlb:
            disabled.append('specTlb=false')
        if disabled:
            if driver.count('cfg.standard') != 1:
                raise ValueError('Unexpected Monitor system instantiation')
            driver = driver.replace('cfg.standard', 'cfg.params(' + ', '.join(disabled) + ')')
        out.write(driver)
        for name in args.names or DEFAULT:
            path = source(name)
            image = bytes.fromhex(path.read_text())
            (args.work / f'{name}.bin').write_bytes(image)
            emit(out, name, image, [] if name in ('privilege', 'nestedvm', 'pages', 'softirq') else path.with_suffix('.sig').read_text().split(), arch=args.arch)
    if args.arch:
        import arch_monitor
        arch_monitor.instrument(dest)


if __name__ == '__main__':
    main()
