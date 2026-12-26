"""Extract the first cold instruction burst from a DefaultConfig llc_probe log."""

import csv
import sys
from pathlib import Path


def trace(path):
    # The first burst uses distinct sets and fits in the three observed
    # entries per slice. Sample RX data from the new slot on the next edge.
    waiting = {}
    received = []
    sweeping = True
    for raw in path.open():
        if not raw.startswith(("L2 ", "LLC ", "FRONT ")):
            continue
        kind, tick, *rest = raw.split()
        tick = int(tick)
        bank = int(rest.pop(0)) if kind != "FRONT" else 0
        s = {k: int(v, 16) for k, v in (item.split("=") for item in rest)}
        if kind == "L2" and s["chosen"] and s["buffered"] and s["ready"] and sweeping:
            yield tick, "L2.S1", bank + 4 * s["row"]
        if kind == "LLC":
            sweeping = not s["ready"]
            if bank in waiting:
                prev, slot = waiting.pop(bank)
                assert tick == prev + 1 and s["pending"] >> slot & 1
                line = bank + 4 * s[f"slot{slot}"]
                received.append(line)
                yield prev, "LLC.RXREQ", line
            if s["rx"] and s["accept"] and not s["ready"]:
                mask = s["pending"]
                waiting[bank] = (tick, (mask ^ (mask + 1)).bit_length() - 1)
            if s["lookup"] and bank + 4 * s["row"] in received:
                yield tick, "LLC.S1", bank + 4 * s["row"]
            if s["mem"] and bank + 4 * s["mset"] in received:
                yield tick, "LLC.S4", bank + 4 * s["mset"]
            if s["tx"] and s["sent"] and bank + 4 * s["selected"] in received:
                yield tick, "LLC.TXREQ", bank + 4 * s["selected"]
        if kind == "FRONT" and received and s["fill"]:
            line = s["fill_set"]
            yield tick, "I.fill", line
            received.remove(line)
            if not received:
                return
    raise ValueError("Missing cold burst or incomplete trace")


def compare(events, pipeline):
    """Compare both full-core refill streams against the probe, relative to first fill."""
    stock = [(tick, line) for tick, stage, line in events if stage == "I.fill"]
    if not stock:
        raise ValueError("No stock fills")
    with pipeline.open() as source:
        rows = list(csv.DictReader(source))
    for design, prefix in (("xs", "REFILL@"), ("port", "iRefill@")):
        fills = [
            (int(row["cycle"]), int(row["event"].removeprefix(prefix), 16) // 64)
            for row in rows
            if row["design"] == design and row["event"].startswith(prefix)
        ]
        if len(fills) < len(stock):
            raise ValueError(f"{design}: only {len(fills)} fills")
        for i, ((tick, line), (cycle, address)) in enumerate(zip(stock, fills), 1):
            expected = (tick - stock[0][0], line)
            observed = (cycle - fills[0][0], address - 0x80000000 // 64)
            if observed != expected:
                raise ValueError(f"{design} fill {i}: expected {expected}, observed {observed}")


if __name__ == "__main__":
    events = sorted(trace(Path(sys.argv[1])))
    if len(sys.argv) > 2:
        compare(events, Path(sys.argv[2]))
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(("tick", "stage", "line"))
    out.writerows(events)
