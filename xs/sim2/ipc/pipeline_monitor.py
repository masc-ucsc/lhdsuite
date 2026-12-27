"""Add decode, rename and dispatch probes to a private prepare.py tree."""
import argparse
import re
from pathlib import Path


def boot_slot(log):
    """Require a drained, contiguous firmware prefix before the guest enqueue."""
    first = re.search(r"^PIPE (\d+) E 0 80000000 (\d+) 0$", log, re.MULTILINE)
    if not first:
        raise ValueError("Missing first guest enqueue")
    head = 0
    for tick, start, mask in re.findall(r"^RETIRE (\d+) (\d+) (\d+)$", log[:first.start()], re.MULTILINE):
        count = int(mask).bit_count()
        if int(tick) >= int(first[1]) or int(start) != head or int(mask) != (1 << count) - 1:
            raise ValueError("Unexpected firmware ROB prefix")
        head = (head + count) % 160
    if head != int(first[2]):
        raise ValueError("Guest enqueue does not follow the committed boot prefix")
    return head


def match_boot(root, reference, names):
    slots = {boot_slot((reference / f"{name}.log").read_text()) for name in names}
    if len(slots) != 1:
        raise ValueError(f"Inconsistent firmware ROB slots {slots}")
    slot = slots.pop()
    # Only the private simulation copy starts with an advanced empty ROB.
    # Keep the logical instruction IDs zero-based and change no cycle counts.
    path = root / "backend/pyrope2/RobEntries.prp"
    source = path.read_text()
    for pointer in ("head", "tail"):
        pattern = rf"^(  reg {pointer}:Unsigned\(bits=C.robBits\):\[reset_pin=reset\]\s*= )0$"
        source, n = re.subn(pattern, rf"\g<1>{slot}", source, flags=re.MULTILINE)
        if n != 1:
            raise ValueError(f"Unexpected {pointer} reset in {path}")
    path.write_text(source)
    print(f"Starting the empty physical ROB at firmware slot {slot}")


def inserter(root):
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

    return edit


def instrument(directory, reference=None, predictor=False, rom=None):
    root = Path(directory) / 'xs'
    bundle = 'trace:U2881@[], '

    edit = inserter(root)
    backend = 'backend/pyrope2/IntBackend'
    core = 'core/pyrope2/WideCore'
    system = 'core/pyrope2/WideSystem'
    monitor = 'sim2/ipc/Monitor'
    dp = 'backend/pyrope2/IntDatapath'
    edit(dp, '  wb:[C.exus]u.Result<C>@[]', '  executing:U108@[],\n')
    edit(dp, '  mut capture:', '  cassert(C.exus == 9)\n  executing = 0\n')
    edit(dp, '    const a = ra.value', '''    executing#[12*i..+12] = (pipeOps[i].slot << 1) | valid
''')
    for path in (backend, core):
        edit(path, 'sample:[', bundle)
    edit(system, 'stages:U8@[]', bundle)
    edit(monitor, 'cause:U64@[]', bundle)
    load = 'mem/pyrope2/LoadQueue'
    edit(load, '  again:U1@[]', '  attempts:U392@[],\n')
    edit(load, '  comptime const n = C.loadQueue', '  cassert(C.loads == 3 and C.storeQueue <= 128)\n  attempts = 0\n')
    edit(load, '  mut drain ', '  attempts#[384..+8] = dequeued\n')
    edit(load, '    const hazard =', """    attempts#[128*j..+128] = U1(active) | (addr << 1) | (entry.mask#[0..+8] << 65)
      | (f.mask << 73) | (cause.causes << 81) | (why << 94) | (op.limit << 107) | (dequeued << 115)
      | (route.direct << 123) | (serviced#[j] << 124) | (lead << 125) | (route.fromHead << 126)
""")
    edit(backend, '  fire       = issue', '''  cassert(C.renameWidth == 8 and C.decodeWidth == 8 and C.opSlots == 1280)
  mut lanes:U2881 = ring.head << 1944
  for j in 0..<8 {
    if take#[j] != 0 and rat.accept != 0 {
      lanes |= ((batch[j].pc << 1) | 1) << (81*j)
    }
    if rat.fire#[j] != 0 {
      lanes |= ((rat.ops[j].slot << 65) | (rat.ops[j].inst.pc << 1) | 1) << (81*(8+j))
    }
    if issue#[j] != 0 {
      lanes |= ((U1(u.move(inst=dispatch[j].inst)) << 80) | (dispatch[j].slot << 65) | (dispatch[j].inst.pc << 1) | 1) << (81*(16+j))
    }
  }
  cassert(C.storePipes == 2)
  for j in 0..<2 {
    const storeSample = sq.resolved[j]
    lanes#[(2630+j*100)..+100] = storeSample.valid | (storeSample.entry.slot << 1) | (storeSample.idx << 12) | (storeSample.entry.word << 19) | (storeSample.entry.mask << 80)
  }
  const alu1 = queues.issue[1]
  if queues.divRetry != 0 or alu1.valid != 0 {
    lanes#[2856..+13] = 1 | (queues.divRetry << 1) | (alu1.op.slot << 2)
  }
  lanes#[2869..+12] = ring.truncate | (cut.slot << 1)
  lanes#[2830..+23] = raw.train.valid | (raw.train.ld << 1) | (raw.train.st << 12)
  for j in 0..<3 {
    lanes#[2853+j] = watch[j].valid
  }
  reg predicted:U9 = nil
  trace = lanes | (dp.executing << 1960) | (dp.revoke << 2068) | (predicted << 2077) | (lq.attempts << 2134)
  predicted = dp.tentative
''')
    vector = 'backend/pyrope2/Vector'
    unit = 'core/pyrope2/CommitUnit'
    for path in (vector, unit):
        edit(path, 'readySlots:vr.Ready<C>@[]', 'vfex:U48@[], ')
    edit(vector, '  readySlots = 0', '  vfex = 0\n')
    edit(vector, '      const t = lane.tags', '      vfex#[12*i..+12] = (lane.slot << 1) | lane.valid\n')
    edit(unit, '  readySlots = if vectorEnabled', '  vfex = vec.vfex\n')
    edit(core, '  sample     = back.sample', '  trace = back.trace | (unit.vfex << 2086)\n')
    edit(system, '  stages      = cpu.stages', '  const arrived = transfers.accept.ready & (transfers.accept.bad ^ 1)\n'
         '  const moved:U104 = arrived | (transfers.send << 1) | (readyStore << 2) | (released << 3)\n'
         '    | (transfers.address << 5) | (transfers.primary.mask << 69) | (transfers.secondary.valid << 85)\n'
         '    | (transfers.sector << 86) | (transfers.secondary.mask << 88)\n'
         '  trace = cpu.trace | (moved << 2526)\n')
    edit(monitor, '  reg n:U7', '''  reg sampled:U2881 = nil
  trace = sampled
  sampled = core.trace
''')
    path = root / (monitor + '.prp')
    names = re.findall(r'puts\("EVENT (\w+) ', path.read_text())
    if not names:
        raise ValueError('Expected prepare.py IPC tests')
    if reference is not None:
        match_boot(root, reference, names)
    if rom is not None:
        from boot_rom import install
        install(root, rom, names)
    if predictor:
        import predictor_monitor
        predictor_monitor.instrument(edit, names)
    for name in names:
        edit(monitor, f'      if d.flags!=0 {{ puts("EVENT {name} ', '''      for i in 0..<24 {
        const sample = d.trace#[i*81..+81]
        if sample#[0] != 0 {
          const pc = sample#[1..+64]
          const tag = sample#[65..+15]
          if i >= 16 and sample#[80] != 0 { puts("MOVE NAME {clock} {i}") }
          puts("LANE NAME {clock} {i} {pc} {tag}")
        }
      }
      for j in 0..<9 {
        const ex = d.trace#[(1960+j*12)..+12]
        if ex#[0] != 0 {
          const tag = ex#[1..+11]
          if d.trace#[2077+j] != 0 { puts("SPEC NAME {clock} {j} {tag}") }
          if d.trace#[2068+j] != 0 {
            puts("CANCEL NAME {clock} {j} {tag}")
          } else {
            puts("EXEC NAME {clock} {j} {tag}")
          }
        }
      }
      for j in 0..<4 {
        const sampleV = d.trace#[(2086+j*12)..+12]
        if sampleV#[0] != 0 {
          const slotV = sampleV#[1..+11]
          puts("VFEX NAME {clock} {j} {slotV}")
        }
      }
      for j in 0..<2 {
        const st = d.trace#[(2630+j*100)..+100]
        if st#[0] != 0 {
          const tagS = st#[1..+11]
          const ptrS = st#[12..+7]
          const wordS = st#[19..+61]
          const maskS = st#[80..+16]
          puts("STA NAME {clock} {j} {tagS} {ptrS} {wordS} {maskS}")
        }
      }
      if d.trace#[2856] != 0 {
        const tagQ = d.trace#[2858..+11]
        const retryQ = d.trace#[2857]
        puts("OG NAME {clock} {tagQ} {retryQ}")
      }
      if d.trace#[2869] != 0 {
        const boundary = d.trace#[2870..+11]
        puts("TRIM NAME {clock} {boundary}")
      }
      if d.trace#[2830] != 0 {
        const ldTag = d.trace#[2831..+11]
        const stTag = d.trace#[2842..+11]
        puts("RAW NAME {clock} {ldTag} {stTag}")
      }
      const watching = d.trace#[2853..+3]
      if watching != 0 { puts("WATCH NAME {clock} {watching}") }
      const moved = d.trace#[2526..+104]
      if moved#[0..+5] != 0 {
        const inputStore = moved#[0]
        const sent = moved#[1]
        const accepted = moved#[2]
        const credit = moved#[3..+2]
        const primary = moved#[5..+64]
        const lanes = moved#[69..+16]
        const paired = moved#[85]
        const sector = moved#[86..+2]
        const more = moved#[88..+16]
        puts("TRANSFER NAME {clock} {inputStore} {sent} {accepted} {credit} {primary} {lanes} {paired} {sector} {more}")
      }
      const sqPtr = d.trace#[2518..+8]
      if sqPtr != 0 { puts("SQPTR NAME {clock} {sqPtr}") }
      for j in 0..<3 {
        const attempt = d.trace#[(2134+j*128)..+128]
        if attempt#[0] != 0 {
          const address = attempt#[1..+64]
          const need = attempt#[65..+8]
          const sq = attempt#[73..+8]
          const causes = attempt#[81..+13]
          const selected = attempt#[94..+13]
          const limit = attempt#[107..+8]
          const drained = attempt#[115..+8]
          const direct = attempt#[123]
          const mshr = attempt#[124]
          const lead = attempt#[125]
          const joined = attempt#[126]
          puts("LSU NAME {clock} {j} {address} {need} {sq} {causes} {selected} {limit} {drained} {direct} {mshr} {lead} {joined}")
        }
      }
      if d.count != 0 {
        const head = d.trace#[1944..+16]
        puts("HEAD NAME {clock} {head}")
      }
'''.replace('NAME', name))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    boot = parser.add_mutually_exclusive_group()
    boot.add_argument("--boot-rom", type=Path, help="execute the SimTop reset stub and verify its reference image")
    boot.add_argument("--boot-reference", type=Path, help="match the empty ROB after firmware retirement")
    parser.add_argument("--predictor", action="store_true", help="log prediction stages, corrections and training")
    args = parser.parse_args()
    instrument(args.directory, args.boot_reference, args.predictor, args.boot_rom)
