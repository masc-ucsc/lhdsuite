"""Supplement the inventory with interconnect round trips and checks isolating reset and rename behavior."""

import argparse
import csv
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import hierarchy_lec as hierarchy
import wiring_ports
from lec_report import PROOFS, TIMEOUTS, evidence
from lec_sweep import prove

PARENTS = ("XSCore", "Frontend", "Backend", "MemBlock")
SUITES = {
    "_wiring": (PARENTS, None),
    "": (("XSCore", "Frontend", "Backend", "CtrlBlock"), 4),
    "_cut": (("XSCore", "Backend", "CtrlBlock"), None),
    "_reset": (("RenameTable_3",), 1),
    "_six": (("RenameTable_3",), 6),
}


def run(args, key):
    config, name = key
    work = args.work / config / name
    work.mkdir(parents=True)
    rtl = args.minimal if config.startswith("minimal") else args.rtl
    ref = work / "ref.sv"
    suffix = config[config.index("_") :] if "_" in config else ""
    _, bound = SUITES[suffix]
    if suffix == "_wiring":
        text, pins = wiring_ports.interconnect(rtl, name)
        hierarchy.write_pins(work, pins)
        ref.write_text(chr(96) + "define SYNTHESIS\n" + text)
        with (work / "compile.log").open("w") as log:
            subprocess.run(
                [
                    args.lhd,
                    "compile",
                    "--reader",
                    "slang",
                    ref,
                    "--top",
                    name,
                    "--emit-dir",
                    f"pyrope:{work}/prp/",
                    "--workdir",
                    work / "compile",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=args.timeout,
            )
        inputs = ref, name, work / "prp" / f"{name}.prp", f"{name}.{name}"
    else:
        cut = suffix == "_cut"
        hierarchy.assemble(
            rtl, work, name, args.lhd, extended=True, full_rename=not cut, fp_literals=True, cut_rename=cut
        )
        inputs = ref, name, work / "impl.sv", name
    status = prove(args.lhd, work, inputs, bound, args.timeout)
    (work / "done").write_text(json.dumps([*key, *status]))
    print(*key, *status, flush=True)
    return [*key, *evidence(work, key, args.timeout)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--rtl", type=Path, required=True)
    parser.add_argument("--minimal", type=Path, required=True)
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--select", default=".")
    args = parser.parse_args()
    if min(args.timeout, args.jobs) < 1:
        parser.error("Timeout and job count must be positive")
    args.rtl = args.rtl.resolve()
    args.minimal = args.minimal.resolve()
    args.work = args.work.resolve()
    jobs = [
        (config + suffix, name)
        for config in ("default", "minimal")
        for suffix, (names, _) in SUITES.items()
        for name in names
    ]
    jobs = [job for job in jobs if re.search(args.select, "/".join(job))]
    if not jobs:
        parser.error("No matching cases")
    args.work.mkdir(parents=True)
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda job: run(args, job), jobs))
    with (args.work / "summary.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["suite", "case", "verdict", "requested_cycles", "proven_cycles", "wall_seconds"])
        writer.writerows(rows)
    return int(any(row[2] not in PROOFS | TIMEOUTS for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
