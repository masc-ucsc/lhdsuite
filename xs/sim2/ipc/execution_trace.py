"""Correlate integer and vector execute inputs and native ROB retirement with pipeline_trace."""

import argparse
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

import pipeline_trace as pipe


def rtl_events(log, image):
    dispatched = defaultdict(list)
    executing = defaultdict(list)
    eliminated = {(int(t) - 1, int(i)) for t, i in re.findall(r"^MOVE (\d+) (\d+)$", log, re.MULTILINE)}
    users = Counter()
    native = set()
    packets = {}
    for t, head, mask in re.findall(r"^RETIRE (\d+) (\d+) (\d+)$", log, re.MULTILINE):
        for lane in range(8):
            if int(mask) & (1 << lane):
                native.add((int(t), (int(head) + lane) % 160))
    for t, unit, lane, rob, epoch, half, dst, ftq, offset in re.findall(
        r"^EXEC (\d+) (E|ALU|BJU|VFEX) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", log, re.MULTILINE
    ):
        t = int(t)
        row = (int(rob), epoch, half)
        if unit == "E":
            packets[t - 1, int(lane)] = (row, dst, ftq, offset)
        elif unit == "VFEX":
            executing[row, "vector"].append((t, unit + lane))
        else:
            key = (row, dst) if unit == "ALU" else (row, ftq, offset)
            executing[key].append((t, unit + lane))
    owners = set()
    for stage, t, lane, pc, tag in pipe.stock(log, image):
        if stage == "C":
            # The pinned DiffTest endpoint is four registered edges later.
            # Check the real ROB bit for every expanded retirement.
            owners.add((t - 4, tag))
        if stage == "E":
            row, dst, ftq, offset = packets[t, lane]
            if tag != row[0]:
                raise ValueError("ROB tag disagrees with enqueue")
            if (t, lane) in eliminated:
                dispatched[t, pc].append(())
            else:
                keys = ((row, dst), (row, ftq, offset))
                # One OP-V can dispatch many parts with distinct physical
                # destinations. Their ROB identity is shared.
                if image[pc - pipe.BASE] & 0x7f == 0x57:
                    keys += ((row, "vector"),)
                dispatched[t, pc].append(keys)
                users.update((t, key) for key in keys)
    # A compressed row can contain multiple operations with the same
    # destination. Do not use a single execution to explain both.
    for (t, pc), items in dispatched.items():
        if len(items) == 1 and items[0]:
            items[0] = tuple(key for key in items[0] if users[t, key] == 1) or None
    if not owners <= native:
        raise ValueError(f"Missing native commit {sorted(owners - native)[:5]}")
    return dispatched, executing


def port_events(log, name):
    eliminated = set(re.findall(rf"puts:MOVE {name} (\d+) (\d+)", log))
    dispatched = defaultdict(list)
    executing = defaultdict(list)
    for t, index, pc, slot in re.findall(rf"puts:LANE {name} (\d+) (\d+) (\d+) (\d+)", log):
        if 16 <= int(index) < 24:
            packet = () if (t, index) in eliminated else (int(slot),)
            dispatched[int(t), int(pc)].append(packet)
            dispatched[int(t), int(pc), int(slot)].append(packet)
    for t, lane, slot in re.findall(rf"puts:EXEC {name} (\d+) (\d+) (\d+)", log):
        unit = f"ALU{lane}" if int(lane) < 6 else f"BJU{int(lane) - 6}"
        executing[int(slot)].append((int(t), unit))
    for t, lane, slot in re.findall(rf"puts:VFEX {name} (\d+) (\d+) (\d+)", log):
        executing[int(slot)].append((int(t), f"VFEX{lane}"))
    return dispatched, executing


def tag_retirements(log, name, rows):
    # Use the same wrapping instruction pointer as pipeline_trace.port.
    commits = [(int(row["port_commit_tick"]), int(row["pc"], 16)) for row in rows]
    tags = (tag for stage, _, _, _, tag in pipe.port(log, name, commits) if stage == "C")
    for row, tag in zip(rows, tags, strict=True):
        row["port_tag"] = tag


def packets_for(dispatch, tick, pc, row, side):
    packets = dispatch[tick, pc]
    if side == "port" and len(packets) > 1 and "port_tag" in row:
        # Two iterations can dispatch together at the same PC. A tag
        # mismatch or repeated tag stays unresolved.
        return dispatch.get((tick, pc, row["port_tag"]), ())
    return packets


def unique(events, row, pc, side, retire):
    tick = row[side + "_dispatch_tick"]
    if not tick:
        return None, ""
    t = int(tick)
    dispatched, executing = events
    packets = packets_for(dispatched, t, pc, row, side)
    if len(packets) != 1 or packets[0] is None:
        return None, ""
    if not packets[0]:
        return None, "MOVE"
    found = [(at, lane) for key in packets[0] for at, lane in executing[key] if t < at <= retire]
    if len(found) > 1 and any(unit.startswith("VFEX") for _, unit in found):
        return None, ""
    # A busy divider holds the same slot and lane until it finishes.
    # A gap or a change of lane is a separate attempt and stays ambiguous.
    if found and all(item == (found[0][0] + i, found[0][1]) for i, item in enumerate(found)):
        return found[0]
    return None, ""


def wakeups(work, name, log, rows, port):
    """Attribute speculative integer attempts to the matching committed dispatch only."""
    signals = defaultdict(set)
    for kind, tick, lane, slot in re.findall(rf"puts:(SPEC|CANCEL|EXEC) {name} (\d+) (\d+) (\d+)", log):
        signals[int(tick), int(lane), int(slot)].add(kind)
    attempts = defaultdict(list)
    for (tick, lane, slot), events in sorted(signals.items()):
        if "CANCEL" in events and ("SPEC" not in events or "EXEC" in events):
            raise ValueError(f"{name} slot {slot} has inconsistent cancellation on cycle {tick}")
        if "SPEC" in events:
            if not events & {"CANCEL", "EXEC"}:
                raise ValueError(f"{name} slot {slot} is missing its response on cycle {tick}")
            attempts[slot].append((tick, lane, "CANCEL" in events))

    dispatched, executing = port
    with (work / f"{name}.wakeup.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["instruction", "pc", "slot", "lane", "dispatch", "attempt", "canceled", "execute", "retire"])
        for row in rows:
            if not row["port_dispatch_tick"]:
                continue
            dispatch = int(row["port_dispatch_tick"])
            retire = int(row["port_commit_tick"])
            packets = packets_for(dispatched, dispatch, int(row["pc"], 16), row, "port")
            if len(packets) != 1 or not packets[0]:
                continue
            slot, = packets[0]
            for tick, lane, canceled in attempts[slot]:
                if dispatch < tick <= retire:
                    execute = next((t for t, _ in executing[slot] if tick <= t <= retire), "")
                    writer.writerow([row["instruction"], row["pc"], slot, lane, dispatch, tick, int(canceled), execute, retire])


def vector_keys(candidates):
    """Multiple XiangShan enqueue lanes can describe one OP-V."""
    if not candidates or not all(candidates):
        return ()
    if len(candidates) == 1:
        return candidates[0]
    shared = set.intersection(*(set(keys) for keys in candidates))
    return tuple(key for key in shared if isinstance(key, tuple) and key[-1] == "vector")


def vector_parts(work, name, rows, rtl, port, origin):
    """Report all observed vector parts without pairing by issue order."""
    with (work / f"{name}.vfex.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["instruction", "pc", "core", "cycle", "lane"])
        for row in rows:
            pc = int(row["pc"], 16)
            for side, (dispatch, execution), delay, start in zip(("xs", "port"), (rtl, port), (4, 0), origin):
                tick = row[side + "_dispatch_tick"]
                if not tick:
                    continue
                candidates = packets_for(dispatch, int(tick), pc, row, side)
                # Decode precedes the whole group. The dispatch probe
                # points at its final micro-op in the reference.
                begin = int(row[side + "_decode_tick"] or tick)
                end = int(row[side + "_commit_tick"]) - delay
                for key in vector_keys(candidates):
                    for t, unit in execution[key]:
                        if begin < t <= end and unit.startswith("VFEX"):
                            writer.writerow([row["instruction"], row["pc"], side, t - start, unit])


def analyze(work, name, log):
    image = (work / f"{name}.bin").read_bytes()
    rtl = rtl_events((work / f"{name}.log").read_text(), image)
    port = port_events(log, name)
    with (work / f"{name}.pipeline.csv").open() as src:
        rows = list(csv.DictReader(src))
    tag_retirements(log, name, rows)
    wakeups(work, name, log, rows, port)
    origin = [int(rows[0][side + "_decode_tick"]) for side in ("xs", "port")]
    vector_parts(work, name, rows, rtl, port, origin)
    first = ["-", "-"]
    matched = 0
    with (work / f"{name}.execute.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            ["instruction", "pc", "xs_unit", "port_unit"]
            + [
                f"{side}_{stage}"
                for stage in ("decode", "rename", "dispatch", "execute", "retire")
                for side in ("xs", "port")
            ]
        )
        for row in rows:
            pc = int(row["pc"], 16)
            ticks = []
            units = []
            for side, events, delay, start in zip(("xs", "port"), (rtl, port), (4, 0), origin):
                retire = int(row[side + "_commit_tick"]) - delay
                ex, unit = unique(events, row, pc, side, retire)
                transfer = [
                    int(row[side + "_" + s + "_tick"] or 0) or None for s in ("decode", "rename", "dispatch")
                ]
                ticks.append([t - start if t is not None else None for t in [*transfer, ex, retire]])
                units.append(unit)
            pairs = list(zip(*ticks))
            writer.writerow([row["instruction"], row["pc"], *units, *[t for pair in pairs for t in pair]])
            matched += None not in pairs[3]
            for i, (a, b) in enumerate(pairs[3:]):
                if first[i] == "-" and a is not None and b is not None and a != b:
                    first[i] = f"{row['instruction']}@{pc:#x}({a}/{b})"
    return [name, len(rows), matched, *first]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    log = (args.work / "run").read_text()
    with (args.work / "execute.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["program", "retired", "paired_execute", "first_execute", "first_retire"])
        for name in args.names:
            writer.writerow(analyze(args.work, name, log))


if __name__ == "__main__":
    main()
