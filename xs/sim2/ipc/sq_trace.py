"""Record physical store queue progress and load attempts relative to first decode."""

import argparse
import csv
from pathlib import Path
import re

# Samples from the two pipelines can differ in count. Keep each core's
# events independent, including replays and subsequently squashed work.
HEADER = ("core", "cycle", "commit_ptr", "read_ptr", "dequeue_ptr",
          "pipe", "address", "load_mask", "sq_mask", "cause", "handled", "limit")


def stock(text, origin):
    writes = {(int(t) - 1, int(lane)): (int(cause, 16), handled)
              for t, lane, handled, cause in re.findall(r"^REPLAY (\d+) (\d+) (\d+) ([0-9a-f]+)$", text, re.M)}
    last = None
    for line in text.splitlines():
        if line.startswith("SQPTR "):
            _, tick, commit, read, deq = line.split()
            current = commit, read, deq
            if int(tick) >= origin and current != last:
                yield ("xs", int(tick) - origin, *current, *([""] * 7))
                last = current
        elif line.startswith("FORWARD2 "):
            _, tick, lane, addr, need, sq, *_ = line.split()
            tick = int(tick)
            if tick < origin:
                continue
            cause, handled = writes.get((tick, int(lane)), (None, ""))
            # The S3 write is absent on a fast retry or cancellation.
            code = "" if cause is None else hex(cause & -cause)
            yield ("xs", tick - origin, "", "", "", lane, "0x" + addr,
                   "0x" + need, "0x" + sq, code, handled, "")


def port(log, name, origin):
    for match in re.finditer(rf"puts:LSU {re.escape(name)} ((?:\d+ ){{10}}\d+(?: [01] [01])?)", log):
        tick, lane, addr, need, sq, _, selected, limit, deq, _, handled, *split = map(int, match[1].split())
        if tick < origin:
            continue
        # Rebase the word masks onto the same 16-byte segment as RTL.
        shift = addr & 8
        yield ("port", tick - origin, "", "", deq, lane, hex(addr),
               hex(need << shift), hex(sq << shift), "" if split and split[0] else hex(selected), handled, limit)
    # The port monitor emits every nonzero pointer. A gap means reset
    # or wrap to zero, even when the next nonzero value is unchanged.
    previous = None
    last = 0
    for tick, deq in re.findall(rf"puts:SQPTR {re.escape(name)} (\d+) (\d+)", log):
        if previous is not None and int(tick) > previous + 1:
            last = 0
            if previous + 1 >= origin:
                yield ("port", previous + 1 - origin, "", "", 0, *([""] * 7))
        previous = int(tick)
        if int(tick) >= origin and int(deq) != last:
            last = int(deq)
            yield ("port", int(tick) - origin, "", "", deq, *([""] * 7))


def transfers(log, name, origin):
    """Keep idle payloads out of the trace. The second sector shares the line tag."""
    for match in re.finditer(rf"puts:TRANSFER {re.escape(name)} ((?:\d+ ){{9}}\d+)", log):
        tick, push, send, ready, credit, address, lanes, pair, sector, more = map(int, match[1].split())
        if tick >= origin:
            yield (tick - origin, push, send, ready, credit, hex(address) if send else "",
                   hex(lanes) if send else "", hex((address & ~63) | (sector << 4)) if send and pair else "",
                   hex(more) if send and pair else "")


def analyze(work, name, log):
    with (work / f"{name}.pipeline.csv").open() as file:
        row = next(csv.DictReader(file))
    with (work / f"{name}.transfers.csv").open("w") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(("cycle", "enqueue", "send", "accept", "credits", "address", "mask", "second", "second_mask"))
        out.writerows(transfers(log, name, int(row["port_decode_tick"])))
    text = (work / f"{name}.log").read_text()
    with (work / f"{name}.sq.csv").open("w") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(HEADER)
        out.writerows(sorted(stock(text, int(row["xs_decode_tick"])), key=lambda r: r[1]))
        out.writerows(sorted(port(log, name, int(row["port_decode_tick"])), key=lambda r: r[1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    log = (args.work / "run").read_text()
    for name in args.names:
        analyze(args.work, name, log)
