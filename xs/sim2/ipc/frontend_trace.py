"""Summarize frontend_probe.py signals relative to first guest decode."""

import argparse
import csv
import sys
from pathlib import Path


def events(path, entry, through):
    origin = None
    samples = []
    for line in path.read_text().splitlines():
        if line.startswith("PIPE "):
            _, tick, phase, _, pc, *_ = line.split()
            if origin is None and phase == "D" and int(pc, 16) == entry:
                origin = int(tick)
        if line.startswith("FRONT "):
            _, tick, *fields = line.split()
            pins = {k: int(v, 16) for k, v in (field.split("=") for field in fields)}
            samples.append((int(tick), pins))
    if origin is None:
        raise ValueError(f"No guest decode for {entry:#x} in {path}")
    started = False
    prior = None
    for tick, pins in samples:
        t = tick - origin
        if t > through:
            break
        if not started:
            if not pins["p0"] or pins["prefetch"] * 2 != entry:
                continue
            started = True
        # AXI valid may remain high while ready is low. Record presentations,
        # not transfers. fill_set is the I-cache response set, not a PA.
        addr = pins["addr"] if pins["ar"] else None
        if addr is not None and addr != prior:
            yield t, "ar_present", hex(addr), ""
        prior = addr
        for event, addr_pin in (("back", "target"), ("p0", "prefetch"), ("m0", "demand")):
            if pins[event]:
                yield t, event, hex(2 * pins[addr_pin]), ""
        if pins["allocate"]:
            yield t, "victim", "", str(pins["index"])
        if pins["fill"]:
            yield t, "fill", "", str(pins["fill_set"])
        for event in ("response", "out", "repair", "train"):
            if pins[event]:
                yield t, event, "", ""
    if not started:
        raise ValueError(f"No guest I-cache prefetch in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    parser.add_argument("--through", type=int, default=40)
    parser.add_argument("--entry", type=lambda s: int(s, 0), default=0x80000000)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["program", "since_decode", "event", "byte_address", "set"])
    for path in args.logs:
        for row in events(path, args.entry, args.through):
            out.writerow((path.stem, *row))


if __name__ == "__main__":
    main()
