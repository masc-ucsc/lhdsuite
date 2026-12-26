"""Report speculative predictor events through a retired prefix without pairing wrong paths by PC."""

import argparse
import csv
import re
from itertools import islice
from pathlib import Path

from compare import BASE

SOURCES = ("ras", "ittage", "sc", "tage", "mbtb", "fallthrough")
ADDRESSES = {"pc", "bank0", "bank1", "target"}
MASKS = {"aheadMask", "takenMask", "fast", "tage", "sc", "hits", "base"}


def records(log, name, origin, end):
    rtl = name is None
    prefix = "^BPU " if rtl else f"puts:BPU {re.escape(name)} "
    live = False
    for tick, stage, fields in re.findall(prefix + r"(\d+) (\w+) ([^\n]+)", log, re.MULTILINE):
        cycle = int(tick) - origin
        if cycle > end:
            break
        values = {}
        for item in fields.split():
            key, value = item.split("=")
            x = int(value, 16 if rtl else 10)
            if key in ADDRESSES:
                # PrunedAddr on the pinned Verilator pins omits bit zero.
                values[key] = hex(x << int(rtl))
            elif key == "source":
                values[key] = SOURCES[x]
            elif key in MASKS:
                values[key] = hex(x)
            else:
                values[key] = x
        live |= stage == ("s1" if rtl else "lookup") and values.get("pc") == hex(BASE)
        if not live:
            continue
        # On a micro-BTB miss the raw target can be stale RAM data.
        if stage == "lookup" and not values["taken"]:
            del values["target"], values["pos"]
        yield dict(cycle=cycle, design="xs" if rtl else "port", tick=int(tick), stage=stage, **values)
    if not live:
        raise ValueError(f"Missing guest predictor events for {name or 'RTL'}")


def analyze(work, name, log, goal):
    with (work / f"{name}.pipeline.csv").open() as src:
        first = next(csv.DictReader(src))
    with (work / f"{name}.execute.csv").open() as src:
        last = list(islice(csv.DictReader(src), goal))[-1]
    events = []
    for side, source, kernel in (("xs", (work / f"{name}.log").read_text(), None), ("port", log, name)):
        start = int(first[side + "_decode_tick"])
        end = int(last[side + "_retire"])
        events.extend(records(source, kernel, start, end))
    events.sort(key=lambda event: event["cycle"])
    with (work / f"{name}.predictor.csv").open("w") as out:
        header = ["cycle", "design", "tick", "stage", "pc", "taken", "pos", "target", "override", "kill"]
        header.extend(sorted(set().union(*(row.keys() for row in events)) - set(header)))
        writer = csv.DictWriter(out, header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--goal", type=int, default=128)
    args = parser.parse_args()
    if args.goal < 1:
        parser.error("--goal must be positive")
    log = (args.work / "run").read_text()
    for name in args.names:
        analyze(args.work, name, log, args.goal)


if __name__ == "__main__":
    main()
