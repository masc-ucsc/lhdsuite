"""Expose committed physical mappings only in prepare.py's private test tree."""
from pipeline_monitor import inserter


def instrument(root):
    edit = inserter(root)
    vector = 'backend/pyrope2/Vector'
    fp = 'backend/pyrope2/FpBackend'
    backend = 'backend/pyrope2/IntBackend'
    commit = 'core/pyrope2/CommitUnit'
    wide = 'core/pyrope2/WideCore'
    system = 'core/pyrope2/WideSystem'
    monitor = 'sim2/ipc/Monitor'
    v = 'vImage:U4096@[], '
    f = 'fImage:U2048@[], '
    for path, anchor, pin in [
        (vector, 'loadPredicted:U1@[]', v), (commit, 'vectorWake:U1@[]', v),
        (fp, 'dirty:U1@[]', f), (backend, 'fpDirty:U1@[]', f),
        (wide, 'vectorWake:U1@[]', v + f), (system, 'vectorWake:U1@[]', v + f),
        (monitor, 'cause:U64@[]', v + f),
    ]:
        edit(path, anchor, pin)
    edit(vector, '  const op = x#[0..+7]', '''  cassert(C.vlen==128)
  for j in 0..<32 {
    vImage#[128*j..+128]=regs[arch[j]%phys]
  }
''')
    edit(fp, '  archNext = restored', '''  for j in 0..<32 {
    fImage#[64*j..+64]=file[committed[j]]
  }
''')
    edit(backend, '  fpDirty = flt.dirty', '  fImage=flt.fImage\n')
    edit(commit, '  vectorWake = vec.loadPredicted', '  vImage=vec.vImage\n')
    edit(wide, '  vectorWake = unit.vectorWake', '  vImage=unit.vImage\n  fImage=back.fImage\n')
    edit(system, '  vectorWake = cpu.vectorWake', '  vImage=cpu.vImage\n  fImage=cpu.fImage\n')
    edit(monitor, '  reg n:U7', '  vImage=core.vImage\n  fImage=core.fImage\n')
