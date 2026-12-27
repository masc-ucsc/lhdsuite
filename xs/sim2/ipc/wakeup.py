"""Compare two validated pipeline runs that differ only in load wakeup."""

import argparse
import csv
import sys
from pathlib import Path


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def compare(enabled, disabled):
    rows = read(enabled / "summary.csv")
    prior = {r["program"]: r for r in read(disabled / "summary.csv")}
    for current in rows:
        name = current["program"]
        old = prior.pop(name)
        for suffix in ("bin", "txt"):
            if (enabled / f"{name}.{suffix}").read_bytes() != (disabled / f"{name}.{suffix}").read_bytes():
                raise ValueError(f"{name} has a different reference trace or image")
        if old["retired"] != current["retired"] or old["xs_span"] != current["xs_span"]:
            raise ValueError(f"{name} has inconsistent retirement windows")
        if read(disabled / f"{name}.wakeup.csv"):
            raise ValueError(f"{name} issued early with load wakeup disabled")
        attempts = read(enabled / f"{name}.wakeup.csv")
        yield [
            name, current["retired"], current["xs_span"], old["port_span"], current["port_span"],
            len(attempts), sum(int(r["canceled"]) for r in attempts),
        ]
    if prior:
        raise ValueError(f"Unmatched programs {sorted(prior)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("enabled", type=Path)
    parser.add_argument("disabled", type=Path)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["program", "retired", "xs_span", "disabled_span", "enabled_span", "attempts", "canceled"])
    writer.writerows(compare(args.enabled, args.disabled))
