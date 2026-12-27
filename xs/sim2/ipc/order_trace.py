"""Compare divider attempts, store address broadcasts and RAW rollback by first decode."""

import argparse
import csv
import re
import sys
from pathlib import Path

from compare import BASE


def stock(log, image=b""):
    # Several PCs can share a physical ROB index. For scalar kernels,
    # identify the load or store only if its row has exactly one such
    # instruction. A new enqueue replaces the previous lap's occupants.
    rows = {}

    def owner(index, opcode):
        candidates = []
        for pc in rows.get(index, (None, []))[1]:
            offset = pc - BASE
            if 0 <= offset <= len(image) - 4 and image[offset] & 127 == opcode:
                candidates.append(hex(pc))
        return candidates[0] if len(candidates) == 1 else ""

    origin = int(re.search(rf"^PIPE (\d+) D \d+ {BASE:x} ", log, re.M)[1])
    owners = {}
    enqueue = {}
    for line in log.splitlines():
        f = line.split()
        if len(f) < 4 or f[0] not in ("PIPE", "EXEC", "STA", "RAW"):
            continue
        t = int(f[1]) - origin
        if t < 0:
            continue
        if f[0] == "PIPE" and f[2] == "E":
            enqueue[t, f[3]] = f[4]
            if rows.get(f[5], (None,))[0] != t:
                rows[f[5]] = (t, [])
            rows[f[5]][1].append(int(f[4], 16))
        if f[0] == "EXEC":
            key = tuple(f[4:8])
            if f[2] == "E":
                owners[key] = enqueue[t, f[3]]
            elif f[2] in ("ALU", "OG") and f[3] == "1":
                pc = owners.get(key)
                yield t, f[2], f[4], "0x" + pc if pc else "", "", "", ""
        if f[0] == "STA":
            # pipeOutBits is registered after the S1 query. The mask
            # and address are already in 16-byte sector coordinates.
            yield t, "STA_OUT", f[3], owner(f[3], 0x23), f[4], hex(int(f[5], 16) & ~15), "0x" + f[6]
        if f[0] == "RAW":
            yield t, "RAW", f[3], owner(f[3], 0x03), "", "", ""


def port(log, name):
    tag = re.escape(name)
    origin = int(re.search(rf"puts:LANE {tag} (\d+) \d+ {BASE} ", log)[1])
    owners = {}
    for kind, t, fields in re.findall(rf"puts:(LANE|OG|EXEC|STA|RAW|TRIM) {tag} (\d+) ([\d ]+)", log):
        t = int(t) - origin
        if t < 0:
            continue
        f = list(map(int, fields.split()))
        if kind == "LANE" and 16 <= f[0] < 24:
            owners[f[2]] = hex(f[1])
        if kind == "OG" or (kind == "EXEC" and f[0] == 1):
            slot = f[0] if kind == "OG" else f[1]
            yield t, ("ALU" if kind == "EXEC" else kind), slot, owners.get(slot, ""), "", "", ""
        if kind in ("RAW", "TRIM"):
            yield t, kind, f[0], owners.get(f[0], ""), "", "", ""
        if kind == "STA":
            _, slot, sq, word, mask = f
            aligned = (word * 8) & ~15
            mask <<= (word & 1) * 8
            for delta in (0, 16):
                part = (mask >> delta) & 0xffff
                if part:
                    yield t, "STA_IN", slot, owners.get(slot, ""), sq, hex(aligned + delta), hex(part)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    p.add_argument("monitor", type=Path)
    p.add_argument("program")
    p.add_argument("--image", type=Path, help="flat scalar RV64 binary at the reset vector for ROB attribution")
    args = p.parse_args()
    image = args.image.read_bytes() if args.image else b""
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["core", "cycle", "event", "rob", "pc", "sq", "sector", "mask"])
    for side, stream in (("xs", stock(args.stock.read_text(), image)), ("port", port(args.monitor.read_text(), args.program))):
        for row in stream:
            out.writerow([side, *row])


if __name__ == "__main__":
    main()
