"""Compare two sets of trap_trace timelines by dynamic instruction and trap ordinal."""

import argparse
import csv
import sys
from pathlib import Path


def gaps(path):
    with path.open() as src:
        rows = list(csv.DictReader(src))
    if not rows or rows[-1]["event"] != "trap 3":
        raise ValueError(f"Missing final breakpoint in {path}")
    previous = None
    drift = 0
    for ordinal, row in enumerate(rows, 1):
        now = int(row["xs_cycle"]), int(row["port_cycle"])
        xs, port = (a - b for a, b in zip(now, previous or now))
        delta = port - xs
        drift += delta
        if min(xs, port) < 0 or [ordinal, xs, port, delta, drift] != [
            int(row[k]) for k in ("ordinal", "xs_gap", "port_gap", "gap_delta", "drift")
        ]:
            raise ValueError(f"Inconsistent timing in {path} at {ordinal}")
        previous = now
    return rows


def compare(before, after):
    identity = ("ordinal", "pc", "opcode", "event", "xs_cycle")
    if [[r[k] for k in identity] for r in before] != [
        [r[k] for k in identity] for r in after
    ]:
        raise ValueError("Guest or reference stream changed")
    for rows in (before, after):
        changed = [r for r in rows if int(r["gap_delta"])]
        worst = max(rows, key=lambda r: abs(int(r["gap_delta"])))
        yield [
            len(changed),
            sum(abs(int(r["gap_delta"])) for r in rows),
            rows[-1]["drift"],
            changed[0]["ordinal"] if changed else "",
            worst["pc"] if changed else "",
            worst["gap_delta"],
        ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(
        [
            "guest",
            "version",
            "different_gaps",
            "sum_abs_gap_delta",
            "final_drift",
            "first_difference",
            "largest_gap_pc",
            "largest_gap_delta",
        ]
    )
    for name in ("pages", "nestedvm", "privilege", "softirq"):
        streams = [
            gaps(folder / f"{name}-timing.csv") for folder in (args.before, args.after)
        ]
        for version, row in zip(("before", "after"), compare(*streams)):
            out.writerow([name, version, *row])


if __name__ == "__main__":
    main()
