"""Compare the first decoded successor of each retiring branch with the surviving path."""

import argparse
import csv
from collections import Counter
from pathlib import Path

import pipeline_trace as pipe


def following(events):
    # Use only unique (tick, PC) anchors. A loop can occupy multiple
    # lanes of the same bundle, so its PC alone never identifies a branch.
    previous = None
    result = {}
    for stage, tick, _, pc, _ in events:
        if stage != "D":
            continue
        if previous is not None:
            result[previous] = None if previous in result else (tick, pc)
        previous = tick, pc
    if previous is not None:
        result[previous] = None
    return result


def compare(rows, units, paths):
    for index, (row, unit) in enumerate(zip(rows, units, strict=True)):
        if (row["pc"], row["instruction"]) != (unit["pc"], unit["instruction"]):
            raise ValueError("Execution trace does not match pipeline")
        if index + 1 == len(rows) or not unit["xs_unit"].startswith("BJU"):
            continue
        successor = rows[index + 1]
        info = {"instruction": index + 1, "pc": row["pc"], "successor": successor["pc"]}
        for side in ("xs", "port"):
            tick = row[side + "_decode_tick"]
            live = successor[side + "_decode_tick"]
            sample = paths[side].get((int(tick), int(row["pc"], 16))) if tick else None
            info[side + "_first"] = hex(sample[1]) if sample else None
            info[side + "_first_gap"] = sample[0] - int(tick) if sample else None
            info[side + "_survivor_gap"] = int(live) - int(tick) if tick and live else None
        yield info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("name")
    args = parser.parse_args()
    work, name = args.work, args.name
    image = (work / f"{name}.bin").read_bytes()
    paths = {
        "xs": following(pipe.stock((work / f"{name}.log").read_text(), image)),
        "port": following(pipe.port((work / "run").read_text(), name, [])),
    }
    with (work / f"{name}.pipeline.csv").open() as src, (work / f"{name}.execute.csv").open() as exe:
        rows = list(compare(list(csv.DictReader(src)), csv.DictReader(exe), paths))
    if not rows:
        raise ValueError("No branches with a surviving successor")
    with (work / f"{name}.branches.csv").open("w") as out:
        writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    paired = [r for r in rows if r["xs_first"] and r["port_first"]]
    different = [r for r in paired if r["xs_first"] != r["port_first"]]
    print(len(rows), "branches,", len(paired), "paired observations,", len(different), "different successors")
    totals = Counter(r["pc"] for r in paired)
    mismatches = Counter(r["pc"] for r in different)
    for pc, total in sorted(totals.items()):
        print(f"{pc}  {mismatches[pc]}/{total} different first decoded successors")
    for r in different[:3]:
        print(r)


if __name__ == "__main__":
    main()
