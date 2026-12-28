"""Expose vector stage handshakes in prepare.py's private simulation tree."""
import argparse
from pathlib import Path
from pipeline_monitor import inserter

FIELDS = (
    'head', 'configReady', 'setupForward', 'waitSet', 'issue', 'candidate', 'preview', 'ahead',
    'request', 'sample', 'check', 'ready', 'retry', 'wake', 'flush', 'hit',
)


def instrument(root):
    edit = inserter(root)
    wide = 'core/pyrope2/WideCore'
    system = 'core/pyrope2/WideSystem'
    monitor = 'sim2/ipc/Monitor'
    rename = 'backend/pyrope2/VecRename'
    vector = 'backend/pyrope2/Vector'
    commit = 'core/pyrope2/CommitUnit'
    for path in (rename, vector, commit):
        edit(path, 'setupAge:U2@[]', 'vecState:U64@[], ')
    edit(rename, '  const requested = instruction', """  vecState=used | (renamed<<8) | (allocated<<16) | (partial<<24)
    | (storeParts<<28) | (storeReady<<32) | (issued<<40) | (U1(readySlots!=0)<<47)
""")
    edit(vector, '  mut collected', '  vecState=0\n')
    edit(vector, '    // The two VSTD', '    vecState=q.vecState\n')
    edit(vector, '      mut pending:U8', '      vecState |= (seen<<48) | (collected.count<<56)\n')
    edit(commit, '  setupAge = vec.setupAge', '  vecState=vec.vecState\n')
    edit(wide, 'vectorWake:U1@[]', 'vecTrace:U144@[], ')
    edit(system, 'vectorWake:U1@[]', 'vecTrace:U144@[], ')
    edit(monitor, 'cause:U64@[]', 'vecTrace:U144@[], ')
    edit(wide, '  nextLoad ', '''  vecTrace=(unit.vecState << 80) | (op.inst.x << 48) | (preview.address#[0..+16]<<32) | (unit.mem.address#[0..+16]<<16)
    | back.ordered.valid | (U1(setupAge>=2)<<1) | (issue.forwarding<<2) | (issue.waitingForSet<<3) | (issue.grant<<4)
    | (back.ahead.valid<<5) | (preview.valid<<6) | (ahead.valid<<7) | (back.flush<<14)
''')
    edit(system, '  vectorChecked ', '''  vecTrace=cpu.vecTrace | (vlane.dual<<143) | (vlane.checkPair<<142) | (loadVector<<8) | (vlane.sampleRead[0].valid<<9) | (vlane.checked<<10)
    | (vlane.ready<<11) | (vlane.retry<<12) | (vlane.notice<<13) | (vlane.paired<<15)
''')
    edit(monitor, '  reg n:U7', '''  reg capture:U144=nil
  vecTrace=capture
  capture=core.vecTrace
''')
    p = root/'sim2/ipc/Monitor.prp'
    source = p.read_text()
    anchor = 'if d.flags!=0'
    if anchor not in source:
        raise ValueError(f'{p}: missing flags check')
    trace = 'if d.vecTrace#[0..+16]!=0 or d.vecTrace#[80..+8]!=0 { puts("VEC {clock} {d.vecTrace}") }'
    p.write_text(source.replace(anchor, trace + '\n      ' + anchor))


def report(log):
    """Show the window, issued VFEX ports, store collection and load handshakes."""
    with log.open() as rows:
        for row in rows:
            if 'puts:VEC ' not in row:
                continue
            tick, word = map(int, row.split('puts:VEC ')[1].split())
            state = word >> 80
            flags = [name for i, name in enumerate(FIELDS) if word >> i & 1]
            for bit, name in ((47, 'retirable'), (62, 'dualCheck'), (63, 'dualReturn')):
                if state >> bit & 1:
                    flags.append(name)
            print(tick, f'inst={(word >> 48) & 0xffffffff:08x}',
                  f'preview={(word >> 32) & 65535:04x}', f'addr={(word >> 16) & 65535:04x}',
                  f'used={state & 255}', f'renamed={state >> 8 & 255}', f'allocated={state >> 16 & 255}',
                  f'partial={state >> 24 & 7}', f'issued={state >> 40 & 127:02x}',
                  f'parts={state >> 28 & 15}', f'ready={state >> 32 & 255:02x}',
                  f'seen={state >> 48 & 255:02x}', f'collected={state >> 56 & 15}', *flags)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='prepared xs directory to instrument or simulation log to decode')
    args = parser.parse_args()
    if args.path.is_dir():
        instrument(args.path)
    else:
        report(args.path)
