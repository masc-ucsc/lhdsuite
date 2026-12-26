"""Instrument only a private prepare.py build, tracing LLC and RAS requests."""

import re
import sys
from pathlib import Path


def instrument(directory):
    root = Path(directory) / "xs"

    def inject(unit, port, wire, body):
        p = root / (unit + ".prp")
        s = p.read_text()
        for marker, add in ((port, "  diag:U160@[],\n"), (wire, body + "\n")):
            hits = list(re.finditer(r"^  " + marker, s, re.MULTILINE))
            if len(hits) != 1:
                raise ValueError((unit, marker, len(hits)))
            index = hits[0].start()
            s = s[:index] + add + s[index:]
        p.write_text(s)

    inject(
        "cache/pyrope2/SharedL2",
        "conflict:U1@",
        r"allow\s*=",
        """  diag = pending | (outer.lookups << 4) | (outer.dispatch << 8) | (outer.tx << 12)
  for j in 0..<4 {
    diag#[(16+4*j)..+4] = ids[j]
    diag#[(32+4*j)..+4] = outer.rows[j]
  }""",
    )
    inject(
        "cache/pyrope2/Hierarchy",
        "events:Events@",
        r"events\s*=",
        """  diag=l2.diag | (i.request.valid<<48) | (i.request.key#[0..+12]<<49)
       | (i.prefetch<<61) | (i.miss<<62) | (l2.iAccepted<<63)""",
    )
    inject(
        "frontend/pyrope2/FetchPipeline",
        "events:U9@",
        r"stages\s*=",
        """  diag=fire3 | (late.cfi.action<<1) | (late.taken<<3) | (response.taken<<4)
       | (s3.miss<<5) | (override3<<6) | (flush<<7) | (start#[0..+16]<<8)
       | (actual#[0..+16]<<24) | (ret.late#[0..+16]<<40) | (ret.early#[0..+16]<<56)
       | (queue.train.branch.valid<<72) | (queue.train.miss<<73)
       | (queue.train.branch.start#[0..+8]<<74) | (queue.train.branch.position<<82)
       | (queue.train.branch.taken<<88) | (queue.train.branch.attr<<89)""",
    )
    inject("core/pyrope2/WideCore", "fetchRedirect:U1@", r"fetchRedirect\s*=", "  diag=front.diag")
    inject("core/pyrope2/WideSystem", "events:memory.Events@", r"events\s*=", "  diag=cache.diag | (cpu.diag<<64)")
    p = root / "sim2/ipc/Monitor.prp"
    s = (
        p.read_text()
        .replace("cause:U64@[]", "diag:U160@[],cause:U64@[]")
        .replace("  const e    = core.events", "  const e    = core.events\n  diag=core.diag")
    )

    def sample(m):
        return (
            """      if (d.diag & 0x4000000000000fff)!=0 or d.diag#[64]!=0 or d.diag#[71]!=0 or d.diag#[136]!=0 {
        const bus=d.diag#[0..+64]
        const cfi=d.diag#[64..+96]
        puts("BUS """
            + m[1]
            + """ {clock} {bus} {cfi}")
      }
"""
            + m[0]
        )

    s = re.sub(r'^      if d.flags!=0 \{ puts\("EVENT (\w+) ', sample, s, flags=re.MULTILINE)
    if 'puts("BUS ' not in s:
        raise ValueError("Missing event trace")
    p.write_text(s)


if __name__ == "__main__":
    instrument(sys.argv[1])
