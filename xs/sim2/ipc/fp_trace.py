"""Check the first FSD/FLD pair of floating.S and compare replay offsets."""

import csv
import re
import sys
from pathlib import Path

import miss_trace
from forward_trace import decisions


def compare(work):
    text = (work / "floating.log").read_text(errors="replace")
    address, _, _, _, hint, grant, attempts = miss_trace.stock(text)
    first = next(decisions(text))
    if first[2] != address or first[3:5] != ["00ff", "0000"] or first[-3:] != [1, 1, 1]:
        raise ValueError(f"Expected an unforwarded first load with miss and nuke, got {first}")
    if not re.search(rf"REPLAY {first[0] + 1} {first[1]} 1 40\b", text):
        raise ValueError("Stock S3 did not select the cache miss")
    for unit in ("STA", "LDA"):
        if not re.search(rf"{unit} {first[0] - 1} \d+ {address[2:]}\b", text):
            raise ValueError(f"Missing concurrent {unit} for {address}")
    with (work / "floating.events.csv").open() as events:
        _, port_hint, fill = miss_trace.port(csv.DictReader(events), address)
    run = (work / "run").read_text()
    loads = [list(map(int, line.split())) for line in re.findall(r"LOAD2 floating ([0-9 ]+)", run)]
    start, lane, tag, addr, *fields = loads[0]
    if addr != int(address, 16) or fields != [0, 0, 1, 0, 0, 1, 0]:
        raise ValueError(f"Unexpected S2 mask, ready, miss, blocked, fresh, nuke or conflict: {loads[0]}")
    launch = re.search(rf"LDA floating (\d+) {lane} {tag}\b", run)
    if not launch or not re.search(rf"STA floating {launch[1]} \d+ {tag - 1}\b", run):
        raise ValueError("The adjacent FSD and FLD did not issue together")
    retries = []
    for t, pipe, slot, line, mask, ready, miss, blocked, *_ in loads:
        if slot == tag and line == addr:
            retries.append(t - start)
            if ready and not miss and not blocked and re.search(rf"FPWB floating {t + 1} {pipe} {slot}\b", run):
                break
    else:
        raise ValueError("First load never wrote back")
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["design", "address", "s2_attempts", "hint", "last_grant_or_fill"])
    out.writerow(["DefaultConfig", address, attempts, hint, grant])
    out.writerow(["WideCore", address, "|".join(map(str, retries)), port_hint, fill])


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
