"""Probe LoadQueue S2/S3 forwarding in an isolated prepare.py monitor tree."""

import re
import sys
from pathlib import Path


def instrument(directory):
    root = Path(directory) / "xs"

    def insert(path, anchor, addition):
        path = root / (path + ".prp")
        text = path.read_text()
        if text.count(anchor) != 1:
            raise ValueError(f"{path}: expected one {anchor}")
        path.write_text(text.replace(anchor, addition + anchor))

    backend = "backend/pyrope2/IntBackend"
    core = "core/pyrope2/WideCore"
    system = "core/pyrope2/WideSystem"
    monitor = "sim2/ipc/Monitor"
    for path, pin in (
        (backend, "sample:["),
        (core, "sample:["),
        (system, "stages:U8@[]"),
        (monitor, "cause:U64@[]"),
    ):
        insert(path, pin, "trace:U480@[], ")
    insert(
        backend,
        "  fire       = issue",
        """  cassert(C.loads==3)
  for j in 0..<3 {
    const fwd=sq.forward[j]
    const result=lq.wb[j]
    comptime const k=j%C.storePipes
    const sta=sq.addrRequest[k]
    const stdReq=sq.dataRequest[k]
    const launch=sta.valid & dp.addrGrant#[k]
    const data=stdReq.valid & granted#[k]
    const written=sq.resolved[k]
    trace#[160*j..+160] = lq.reads[j].valid | (lq.reads[j].address<<1) | (fwd.mask<<65)
       | (fwd.blocked<<73) | (fwd.fresh<<74) | (fwd.nuke<<75) | (reply[j].ready<<76)
       | (handled#[j]<<77) | (bankRetry#[j]<<78) | (lq.loads[j].slot<<79) | (result.valid<<90)
       | (result.slot<<91) | (lq.fpWrite#[j]<<102) | (lq.again<<103) | (lq.forwarded<<104)
       | ((lq.tags[j].valid & dp.loadGrant#[j])<<105) | (lq.tags[j].slot<<106)
       | (launch<<117) | (sta.slot<<118) | (data<<129) | (stdReq.slot<<130)
       | (written.valid<<141) | (written.entry.slot<<142)
  }
""",
    )
    insert(core, "  sample     = back.sample", "  trace=back.trace\n")
    insert(system, "  stages      = cpu.stages", "  trace=cpu.trace\n")
    insert(monitor, "  reg n:U7", "  reg lastTrace:U480=nil\n  trace=lastTrace\n  lastTrace=core.trace\n")
    for name in re.findall(r'puts\("EVENT (\w+) ', (root / (monitor + ".prp")).read_text()):
        insert(
            monitor,
            '      if d.flags!=0 { puts("EVENT ' + name + " ",
            """      for j in 0..<3 {
        const event=d.trace#[160*j..+160]
        if event#[105]!=0 {
          const tag=event#[106..+11]
          puts("LDA NAME {clock} {j} {tag}")
        }
        if j<2 {
          if event#[117]!=0 {
            const slotA=event#[118..+11]
            puts("STA NAME {clock} {j} {slotA}")
          }
          if event#[129]!=0 {
            const slotD=event#[130..+11]
            puts("STD NAME {clock} {j} {slotD}")
          }
          if event#[141]!=0 {
            const slotPA=event#[142..+11]
            puts("STPA NAME {clock} {j} {slotPA}")
          }
        }
        if event#[0]!=0 {
          const addr=event#[1..+64]
          const mask=event#[65..+8]
          const slot=event#[79..+11]
          const ready=event#[76]
          const miss=event#[77]
          const block=event#[73]
          const fresh=event#[74]
          const nuke=event#[75]
          const conflict=event#[78]
          puts("LOAD2 NAME {clock} {j} {slot} {addr} {mask} {ready} {miss} {block} {fresh} {nuke} {conflict}")
        }
        if event#[102]!=0 {
          const slot=event#[91..+11]
          puts("FPWB NAME {clock} {j} {slot}")
        }
      }
""".replace("NAME", name),
        )


if __name__ == "__main__":
    instrument(sys.argv[1])
