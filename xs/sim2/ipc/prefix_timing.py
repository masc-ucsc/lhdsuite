"""Check a fixed retired prefix, with one common origin per core for every stage."""

import argparse
import csv
from itertools import islice
from pathlib import Path


def summarize(name, rows, goal):
    rows = list(islice(rows, goal))
    if not rows or any(int(row["instruction"]) != i for i, row in enumerate(rows, 1)):
        raise ValueError(f"{name}: missing or out-of-order retirements")
    summary = {"program": name, "goal": goal, "checked": len(rows)}
    summary["both_eliminated"] = sum(r["xs_unit"] == r["port_unit"] == "MOVE" for r in rows)
    for stage in ("execute", "retire"):
        first = "-"
        equal = missing = different = 0
        for row in rows:
            x, p = row["xs_" + stage], row["port_" + stage]
            if stage == "execute" and row["xs_unit"] == row["port_unit"] == "MOVE":
                if x or p:
                    raise ValueError(f"{name}: execution on a mutually eliminated move")
                continue
            if not x or not p:
                if stage == "retire":
                    raise ValueError(f"{name}: missing retirement for {row['instruction']}")
                missing += 1
            elif int(x) == int(p):
                equal += 1
            else:
                different += 1
                if first == "-":
                    first = f"{row['instruction']}@{row['pc']}({x}/{p})"
        summary[stage + "_equal"] = equal
        summary[stage + "_different"] = different
        if stage == "execute":
            summary["execute_unpaired"] = missing
        summary["first_" + stage] = first
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--goal", type=int, default=128)
    parser.add_argument("--check", action="store_true", help="require complete coverage and exact cycles")
    args = parser.parse_args()
    if args.goal < 1:
        parser.error("--goal must be positive")
    summaries = []
    instructions = []
    for name in args.names:
        with (args.work / f"{name}.execute.csv").open() as src:
            rows = list(islice(csv.DictReader(src), args.goal))
            summaries.append(summarize(name, rows, args.goal))
            instructions.extend({"program": name, **row} for row in rows)
    with (args.work / "prefix-instructions.csv").open("w") as out:
        writer = csv.DictWriter(out, list(instructions[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(instructions)
    with (args.work / "prefix.csv").open("w") as out:
        writer = csv.DictWriter(out, list(summaries[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(summaries)
    if args.check and any(
        r["execute_equal"] + r["both_eliminated"] != args.goal or r["retire_equal"] != args.goal for r in summaries
    ):
        raise SystemExit("Timing goal incomplete. See prefix.csv for mismatches, gaps and short runs.")


if __name__ == "__main__":
    main()
