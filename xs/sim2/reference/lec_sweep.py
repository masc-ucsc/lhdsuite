"""Run the XS interface inventory under LiveHD LEC with per-case deadlines."""

import argparse
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import extension_lec
import lint_pairs as pairs
from lec_report import PROOFS, TIMEOUTS, evidence


def prepare(args, suite, name):
    """Reuse the adapters and test depths of the individual formal drivers."""
    bound = None
    if suite == "extension_lec":
        return extension_lec.run(args, name), extension_lec.CASES[name](name, args.rtl)[2]
    if suite == "blocks":
        if name not in pairs.check_lec.lsu_swap.STAGES:
            args.directory.mkdir()
            ref, impl, top, bound = pairs.check_lec.prepare(name, args.rtl, args.directory, args.small)
            return (ref, "Ref", impl, top), 4 if name == "ICacheReplacer" else bound
        bound = 6
    elif suite == "frontend":
        bound = 10 if name.startswith("Llc") else 4
    elif suite.endswith("children"):
        bound = 10
    elif suite == "swap":
        bound = 10 if name.startswith(("Directory", "DataStorage", "Slice", "MSHR", "SourceB", "MainPipe")) else 4
    elif suite == "fp_lec":
        op, fmt = name.split(".")
        delay = pairs.fp_lec.cases(fmt)[op][1]
        bound = delay + 3 if delay else 18
    elif suite == "fp_small":
        bound = 3
    elif suite == "fp_control":
        bound = pairs.fp_control.CASES[name][1]
    elif suite in ("default", "minimal", "focused", "minimal_focused"):
        if name in pairs.hierarchy.blocks.L2:
            bound = 10
    else:
        for driver in (*pairs.CUTS, *pairs.REDUCED):
            if suite == driver.__name__:
                case = driver.CASES[name]
                bound = case[2] if driver in pairs.REDUCED else case(name, args.rtl)[2]
                break
    return pairs.prepare(args, suite, name), bound


def prove(lhd, work, inputs, bound, timeout):
    ref, rt, impl, it = inputs
    result = work / "result.json"
    cmd = [
        lhd,
        "lec",
        "--ref",
        ref,
        "--ref-top",
        rt,
        "--impl",
        impl,
        "--impl-top",
        it,
        "--workdir",
        work / "lec",
        "--result-json",
        result,
        "--set",
        "formal.effort=proof",
        "--set",
        "formal.solver=cvc5",
        "--set",
        f"formal.work_budget={timeout}",
    ]
    if bound:
        cmd.extend(["--set", "formal.engine=bmc", "--set", f"formal.bound={bound}"])
    if (work / "state.map").exists():
        cmd.extend(["--set", f"formal.lec.match=@{work / 'state.map'}"])
    (work / "cmd").write_text(json.dumps(list(map(str, cmd))))
    # A solver may fork workers. Stop the entire group on a wall deadline.
    start = time.monotonic()
    with (work / "log").open("w") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            return "wall-timeout", proc.returncode, round(time.monotonic() - start, 2)
    verdict = json.loads(result.read_text()).get("lec", {}).get("verdict", "error") if result.exists() else "error"
    return verdict, proc.returncode, round(time.monotonic() - start, 2)


def run(options, job):
    suite, name = job
    args = argparse.Namespace(**vars(options))
    args.work = options.work / suite
    args.directory = args.work / name
    try:
        inputs, bound = prepare(args, suite, name)
        status = prove(args.lhd, args.directory, inputs, bound, args.timeout)
    except Exception:  # noqa: BLE001 - save each diagnostic and keep running other modules
        args.directory.mkdir(exist_ok=True)
        (args.directory / "error").write_text(traceback.format_exc())
        status = ("error", "", "")
    row = [suite, name, *status]
    (args.directory / "done").write_text(json.dumps(row))
    row[2] = evidence(args.directory, job, args.timeout)[0]
    print(*row, flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    for flag in ("rtl", "minimal", "small", "reduced"):
        parser.add_argument("--" + flag, type=Path, required=flag != "minimal")
    parser.add_argument("--livehd", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    parser.add_argument("--select", default=".", help="regex on suite/name")
    parser.add_argument("--extensions", action="store_true", help="Run the supplementary extension cases alone")
    args = parser.parse_args()
    if min(args.timeout, args.jobs) < 1:
        parser.error("Timeout and job count must be positive")
    for key in ("rtl", "minimal", "small", "reduced", "work", "livehd"):
        if getattr(args, key):
            setattr(args, key, getattr(args, key).resolve())
    args.prepare_only = True
    os.environ["LIVEHD"] = str(args.livehd)
    args.sim = args.mutate = False
    inventory = (("extension_lec", name) for name in extension_lec.CASES) if args.extensions else pairs.jobs(args)
    cases = [job for job in inventory if re.search(args.select, "/".join(job))]
    if not cases:
        parser.error("No matching cases")
    args.work.mkdir(parents=True)
    for suite in sorted({s for s, _ in cases}):
        root = args.work / suite
        root.mkdir()
        xs = Path(__file__).resolve().parents[2]
        for part in ("common", "backend", "cache", "frontend", "mem"):
            shutil.copytree(xs / part / "pyrope2", root / "xs" / part / "pyrope2")
        shutil.copytree(xs.parent / "chipyard/pyrope2", root / "chipyard/pyrope2")
        (root / "xs/sim2/reference").mkdir(parents=True)
        shutil.copy(Path(__file__).with_name("ExceptionProbe.prp"), root / "xs/sim2/reference")
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda job: run(args, job), cases))
    with (args.work / "summary.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["suite", "case", "verdict", "exit", "seconds"])
        writer.writerows(rows)
    print(Counter(row[2] for row in rows))
    return int(any(row[2] not in PROOFS | TIMEOUTS for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
