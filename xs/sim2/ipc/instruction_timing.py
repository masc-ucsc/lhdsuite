"""Separate inherited clock offsets from new differences along a validated retirement trace."""

import argparse
import csv
from collections import Counter
from pathlib import Path


def offset(row, stage):
    pair = [row[f"{side}_{stage}"] for side in ("xs", "port")]
    return int(pair[1]) - int(pair[0]) if all(pair) else None


def difference(now, before):
    return None if now is None or before is None else now - before


def changes(rows):
    # Positive means Pyrope later. Compare adjacent dynamic instructions
    # for gaps, and two timestamps of the SAME instruction for latency.
    prev_decode = prev_retire = None
    for n, row in enumerate(rows, 1):
        if int(row["instruction"]) != n:
            raise ValueError(f"Missing or unordered retirement at {n}")
        decode, rename, dispatch, execute, retire = (
            offset(row, s) for s in ("decode", "rename", "dispatch", "execute", "retire")
        )
        if retire is None:
            raise ValueError(f"Missing retirement timestamp at {n}")
        yield row | {
            "decode_gap": difference(decode, prev_decode),
            "decode_to_rename": difference(rename, decode),
            "rename_to_dispatch": difference(dispatch, rename),
            "dispatch_to_execute": difference(execute, dispatch),
            "execute_to_retire": difference(retire, execute),
            "retire_gap": difference(retire, prev_retire),
        }
        prev_decode, prev_retire = decode, retire


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="program.execute.csv from execution_trace.py")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--count", type=int, default=16)
    args = parser.parse_args()
    with args.trace.open() as f:
        rows = list(changes(csv.DictReader(f)))
    if not rows or not 1 <= args.start <= len(rows) or args.count < 1:
        parser.error("select a nonempty range within the trace")
    path = args.trace.with_suffix(".timing.csv")
    with path.open("w") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("   #         pc    unit      decode  execute   retire  changes in cycles (Pyrope minus XS)")
    fields = list(rows[0])[-6:]
    for r in rows[args.start - 1 : args.start - 1 + args.count]:
        pairs = [
            "{}/{}".format(r["xs_" + s] or "-", r["port_" + s] or "-")
            for s in ("unit", "decode", "execute", "retire")
        ]
        diff = " ".join(f"{s}={r[s]:+}" for s in fields if r[s])
        print(f"{r['instruction']:>4} {r['pc']} {pairs[0]:>10} {pairs[1]:>8} {pairs[2]:>8} {pairs[3]:>8}  {diff}")
    for key in fields:
        counts = Counter(r[key] for r in rows if r[key] is not None)
        print(key, "paired", counts.total(), "differ", counts.total() - counts[0], "net", sum(counts.elements()))


if __name__ == "__main__":
    main()
