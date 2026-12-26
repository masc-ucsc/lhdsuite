"""Compare complete frontend interfaces with swap modules emitted from Pyrope."""

import argparse
import csv
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import control_cuts
import hierarchy_lec as hier
import ifu_swap
import llc_swap
import ras_swap

BLOCKS = (
    "PrefetchQueue",
    "ResolveQueue",
    "ICacheMissUnit",
    "ICacheMainPipe",
    "ICachePrefetchPipe",
    "FrontendTrigger",
    "IfuUncacheUnit",
    "Ftq",
    "IBuffer",
    "Ifu",
)


CLUSTERS = {
    "ICacheCluster": ("ICache", ("ICacheMainPipe", "ICachePrefetchPipe", "ICacheMissUnit", "ICacheReplacer")),
    "FtqCluster": ("Ftq", ("PrefetchQueue", "ResolveQueue")),
    "Bpu": ("Bpu", ("FallThroughPredictor",)),
}
CLUSTERS["Frontend"] = (
    "Frontend",
    ("Ifu", "IBuffer", *(block for _, targets in CLUSTERS.values() for block in targets)),
)
CLUSTERS["FrontendLeaves"] = ("Frontend", ("FallThroughPredictor", "PrefetchQueue", "IfuUncacheUnit"))
CLUSTERS["FrontendDecode"] = ("Frontend", (*CLUSTERS["FrontendLeaves"][1], "RvcExpander", "VTypeGen"))
CLUSTERS["BpuReturns"] = ("Bpu", ("MicroRas", "FallThroughPredictor"))
CLUSTERS["FrontendReturns"] = ("Frontend", (*CLUSTERS["FrontendLeaves"][1], "MicroRas"))
CLUSTERS["FrontendStack"] = ("Frontend", (*CLUSTERS["FrontendReturns"][1], "Ras"))
CLUSTERS["FrontendInstructions"] = ("Frontend", (*CLUSTERS["FrontendReturns"][1], "RvcExpander", "VTypeGen"))
CLUSTERS["BpuStack"] = ("Bpu", (*CLUSTERS["BpuReturns"][1], "Ras"))


def closure(rtl, root, swaps):
    """Retain all stock wiring, stopping only at a translated definition."""
    modules = {}

    def visit(name):
        if name in modules:
            return
        if name in swaps:
            modules[name] = swaps[name]
            return
        src = (rtl / f"{name}.sv").read_text()
        modules[name] = src
        for child, _, _ in hier.INSTANCE.findall(src):
            visit(child)

    visit(root)
    if swaps.keys() - modules.keys():
        raise ValueError(f"Unused replacements under {root}: {swaps.keys() - modules.keys()}")
    return modules


def check(args, name):
    work = args.work / name
    work.mkdir()
    root, targets = CLUSTERS.get(name, (name, [name]))
    if name in control_cuts.BLOCKS:
        control_cuts.emit(args, work, name)
        return prove(args, work, root, targets)
    substitutions = {}
    for block in targets:
        if block in ("MicroRas", "RasStack", "Ras"):
            substitutions[block] = ras_swap.emit(args, work, block)
            continue
        if block in llc_swap.BLOCKS:
            substitutions[block] = llc_swap.emit(args, work, block)
            continue
        if block == "FallThroughPredictor":
            substitutions[block] = hier.compiled_adapter(
                work,
                block,
                args.lhd,
                (args.rtl / f"{block}.sv").read_text(),
                Path(__file__).with_name("FallThroughCheck.prp"),
                {
                    "clock": "clock",
                    "advance": "io_stageCtrl_s0_fire",
                    "pc": "io_startPc_addr",
                    "position": "io_prediction_cfiPosition",
                    "target": "io_prediction_target_addr",
                },
            )
            continue
        if block in ("ICacheReplacer", "RvcExpander", "VTypeGen"):
            substitutions[block] = hier.swap(args.rtl, work, block, args.lhd)[1]
            continue
        emitted = ifu_swap.emit(block, work, args.rtl, args.livehd, args.lhd)
        substitutions[block] = emitted.read_text().replace("\n".join(ifu_swap.probes()), "")
    for side, swaps in (("ref", {}), ("impl", substitutions)):
        modules = closure(args.rtl, root, swaps)
        (work / f"{side}.sv").write_text(chr(96) + "define SYNTHESIS\n" + "\n".join(modules.values()))
        (work / f"{side}.json").write_text(json.dumps(list(modules), indent=2))
    return prove(args, work, root, targets)


def prove(args, work, root, targets):
    if getattr(args, "prepare_only", False):
        return work / "ref.sv", root, work / "impl.sv", root
    result = work / "result.json"
    cmd = [
        args.lhd,
        "lec",
        "--ref",
        work / "ref.sv",
        "--impl",
        work / "impl.sv",
        "--ref-top",
        root,
        "--impl-top",
        root,
        "--workdir",
        work / "lec",
        "--result-json",
        result,
        "--set",
        "formal.solver=cvc5",
        "--set",
        "formal.effort=test" if args.sample else "formal.effort=proof",
        "--set",
        f"formal.work_budget={args.budget}",
        "--set",
        "formal.engine=bmc",
        "--set",
        f"formal.bound={args.bound}",
    ]
    with (work / "log").open("w") as out:
        proc = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT, timeout=args.timeout, check=False)
    if not result.exists():
        raise ValueError(f"lec failed with exit {proc.returncode}")
    data = json.loads(result.read_text())["lec"]
    return data["verdict"], data.get("bound", ""), " ".join(targets)


def supported_modules():
    return {
        "MicroRas",
        "RasStack",
        "Ras",
        *llc_swap.BLOCKS,
        *control_cuts.BLOCKS,
        *BLOCKS,
        *CLUSTERS,
        "FallThroughPredictor",
        "ICacheReplacer",
        "RvcExpander",
        "VTypeGen",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--rtl", type=Path, required=True)
    parser.add_argument("--livehd", type=Path, default=os.getenv("LIVEHD"))
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--bound", type=int, default=4)
    parser.add_argument("--budget", type=int, default=90)
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument(
        "--sample", action="store_true", help="Run vector checks and save any witnesses instead of asking for proof"
    )
    args = parser.parse_args()
    if min(args.jobs, args.budget, args.timeout, args.bound) < 1:
        parser.error("jobs, budget, timeout and bound must be positive")
    allowed = supported_modules()
    if len(set(args.cases)) != len(args.cases) or set(args.cases) - allowed:
        parser.error("Select distinct cases from " + ", ".join(sorted(allowed)))
    args.work.mkdir(parents=True)

    def run(name):
        try:
            row = check(args, name)
        except subprocess.TimeoutExpired:
            row = "wall-timeout", "", ""
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            row = "error", "", str(exc)[:240]
        print(name, *row, flush=True)
        return name, *row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(run, args.cases or (*BLOCKS, "FallThroughPredictor", *CLUSTERS)))
    with (args.work / "summary.csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("case", "verdict", "bound", "replacements"))
        writer.writerows(results)
    # Exit 2 distinguishes inconclusive checks from an actual refutation or tool failure.
    verdicts = [row[1] for row in results]
    if any(not v.startswith(("proven", "timeout-", "wall-timeout", "tested-")) for v in verdicts):
        return 1
    return 2 if any("timeout" in v for v in verdicts) else 0


if __name__ == "__main__":
    raise SystemExit(main())
