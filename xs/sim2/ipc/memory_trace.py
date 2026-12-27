"""Place S2 probes and cache events on the same first-decode axis as execution_trace."""

import argparse
import csv
from pathlib import Path

from forward_trace import decisions


def timeline(work, name):
    with (work / f"{name}.pipeline.csv").open() as src:
        first = next(csv.DictReader(src))
    xs = int(first["xs_decode_tick"])
    port = int(first["port_decode_tick"])
    # DiffTest prints refill events on its own clock. Only use the
    # independent Verilator probe's clock here.
    log = (work / f"{name}.log").read_text()
    for cycle, lane, address, *bits in decisions(log):
        if cycle >= xs:
            miss, nuke, replay = bits[-3:]
            yield cycle - xs, "xs", "S2", address, lane, miss, nuke, replay
    # The MemBlock register feeds the LRQ. Its source ID addresses an
    # MSHR, so do not infer a physical address from it.
    for line in log.splitlines():
        if line.startswith("L2HINT "):
            _, cycle, channel, _, _ = line.split()
            if int(cycle) >= xs:
                yield int(cycle) - xs, "xs", "l2Hint", "", channel, "", "", ""
    # Pyrope reports concurrent signals, without a lane or an LQ tag.
    # A single row can cover several ports. Never assign it to a specific
    # instruction without checking a serial dependency chain.
    with (work / f"{name}.events.csv").open() as src:
        for row in csv.DictReader(src):
            tick = int(row["cycle"]) - port
            if row["design"] != "port" or tick < 0:
                continue
            event, _, address = row["event"].partition("@")
            if event in {"loadIssue", "loadRetry", "loadBlocked", "forwarded", "l2Hint", "dFill", "dMiss", "storeAccepted"}:
                yield tick, "port", event, address, "", "", "", ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    for name in args.names:
        rows = sorted(timeline(args.work, name))
        with (args.work / f"{name}.memory.csv").open("w") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(["from_decode", "design", "event", "address", "lane", "miss", "nuke", "replay"])
            writer.writerows(rows)


if __name__ == "__main__":
    main()
