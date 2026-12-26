"""Check XiangShan blocks against the pinned split XiangShan RTL."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import ifu_swap
import lsu_swap
import lec_blocks
import lec_recovery
from rob_pointers_pair import bindings

HERE = Path(__file__).resolve().parent
BACK = HERE.parents[1] / "backend/pyrope2"
REV = "d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2"
# Two enqueue ports in all seven issue-queue variants. AgeDetector_36
# is a different design with dequeue and ready inputs.
AGES = {"AgeDetector": (14, 1), "AgeDetector_6": (18, 1),
        "AgeDetector_10": (6, 4), "AgeDetector_11": (10, 2), "AgeDetector_16": (6, 3),
        "AgeDetector_17": (12, 1), "AgeDetector_28": (2, 3)}
CASES = ["Branch", "Alu", "CompressUnit", "Grant", "RobPointers", *AGES, *lec_blocks.CASES, *lec_recovery.STOCK, *lsu_swap.STAGES]


def instantiate(name, pins):
    return name + " dut(\n" + ",\n".join(f"  .{k}({v})" for k, v in pins.items()) + ");\n"


def inputs(text):
    return re.findall(r"^  input\s+(?:\[\d+:0\]\s+)?(\w+)", text, re.M)


def compression(text):
    # Supply the same eligibility interface as CompressUnitPair. Unused
    # instruction metadata must be zero here, never floating Verilog Xs.
    pins = {key: "'0" for key in inputs(text)}
    pins["io_forceNoCompress"] = "forceSingle"
    for i in range(8):
        root = f"io_in_{i}_"
        pins[root + "valid"] = f"valid[{i}]"
        pins[root + "bits_simple"] = f"simple[{i}]"
        pins[root + "bits_debugSerial"] = f"solo[{i}]"
        pins[root + "bits_firstUop"] = pins[root + "bits_lastUop"] = "1'b1"
        pins[f"io_actualValid_{i}"] = f"actual[{i}] & valid[{i}]"
        for field, port, width in [("isEntryHeadLane", "heads", 1), ("isEntryTailLane", "tails", 1),
                                   ("formerSlotMask", "former", 8), ("latterSlotMask", "latter", 8),
                                   ("entryPairType", "kinds", 2)]:
            pins[f"io_out_{field}_{i}"] = f"{port}[{i * width}+:{width}]"
    return """module Ref(input [7:0] valid, actual, simple, solo, input forceSingle,
  output [7:0] heads, tails, output [63:0] former, latter, output [15:0] kinds);
""" + instantiate("CompressUnit", pins)


def grant():
    # A common virtual head and arbitrary offsets reach both sides of the
    # wrap. Within a half, late selects the priority group, then port order.
    body = """module Ref(input clock, reset, input [2:0] valid, input [23:0] offset,
  input [2:0] latter, late, input [7:0] head, output [2:0] grant);
  wire [2:0] ready;
  assign grant = ready & valid;
"""
    pins = {"clock": "clock", "reset": "reset"}
    for i in range(3):
        body += f"  wire [8:0] pos{i} = {{1'b0,head}} % 9'd160 + {{1'b0,offset[{8*i}+:8]}} % 9'd160;\n"
        root = f"io_in_{i}_"
        pins[root + "valid"] = f"valid[{i}]"
        pins[root + "ready"] = f"ready[{i}]"
        fields = dict(addr="'0", issueValid=f"valid[{i}]", robIdx_flag=f"pos{i} >= 9'd160",
                      robIdx_value=f"8'(pos{i} % 9'd160)", robIdx_isFormer=f"!latter[{i}]",
                      chanelIdx=f"{{late[{i}],2'd{i}}}")
        for field, value in fields.items():
            pins[root + "bits_" + field] = value
    return body + instantiate("OldestArbiter_42", pins)


def pointers(text):
    _, enq, deq = bindings("destination")
    deq.extend(f".{key}(1'b0)" for key in inputs(text) if "excpVec" in key)
    # notCommit enters via replayInst, ORed with excpVec inside the RTL.
    return """module Ref(input clock, reset, allow, blocked, blockCommit, exception, idle, interrupt,
  input interruptSafe, noSpecExec, notCommit, onlyOne,
  input [7:0] committed, enqueue, ready, valid, exc, target,
  input excFlag, redirect, selfFlush, flag, former,
  output [8:0] cond, output [239:0] ptr);
  wire [7:0] destination = target % 8'd160;
  wire [239:0] refPtr;
  wire [8:0] refCond;
  assign ptr = refPtr;
  assign cond = refCond;
  RobEnqPtrWrapper enq(""" + ",\n".join(enq) + ");\n" + (
        "  RobDeqPtrWrapper deq(" + ",\n".join(deq) + ");\n")


def age(name, work, sizes=None):
    n, d, e = (*AGES[name], 2) if sizes is None else sizes
    src = (BACK / "AgeDetector.prp").read_text()
    signature = "<N=18, E=2, D=2>"
    if src.count(signature) != 1:
        raise ValueError("Review AgeDetector parameters")
    impl = work / "AgeDetector.prp"
    impl.write_text(src.replace(signature, f"<N={n}, E={e}, D={d}>"))
    pins = {"clock": "clock", "reset": "reset"}
    for src, dest, count in [("enq", "enq", e), ("canIssue", "eligible", d), ("out", "oldest", d)]:
        for i in range(count):
            pins[f"io_{src}_{i}"] = f"{dest}[{i*n}+:{n}]"
    return impl, f"""module Ref(input clock, reset, input [{n*d-1}:0] eligible,
  input [{e*n-1}:0] enq, output [{n*d-1}:0] oldest);
""" + instantiate(name, pins)


def prepare(name, rtl, work, small=None):
    if name in lec_recovery.STOCK or name in lec_recovery.REDUCED:
        return lec_recovery.prepare(name, small if name in lec_recovery.REDUCED else rtl, work, instantiate)
    if name in lec_blocks.SMALL_AGES:
        text = (small / (name + ".sv")).read_text()
        impl, body = age("AgeDetector", work, lec_blocks.SMALL_AGES[name])
        ref = work / "ref.sv"
        ref.write_text("`define SYNTHESIS\n" + text + body + "endmodule\n")
        return ref, impl, "AgeDetector.AgeDetector", 6
    if name in lec_blocks.SMALL_ICACHE or name in lec_blocks.SMALL_TYPES:
        if name in lec_blocks.SMALL_ICACHE:
            lec_blocks.check_cache_ports(small, rtl)
        return lec_blocks.prepare(name, small, work, instantiate)
    if name in lec_blocks.CASES:
        return lec_blocks.prepare(name, rtl, work, instantiate)

    def stock(module):
        return (rtl / (module + ".sv")).read_text() + "\n"

    bound = None
    impl = BACK / (name + ".prp")
    if name == "Alu":
        text = stock("AluDataModule")
        for sub in sorted(set(re.findall(r"^  ([A-Z]\w+) \w+ \(", text, re.M))):
            text += stock(sub)
        body = """module Ref(input [63:0] a, b, input [6:0] op, output [63:0] result);
  AluDataModule dut(a, b, {5'b0,op}, result);
"""
    elif name == "Branch":
        text = stock("BranchModule") + stock("SubModule")
        body = """module Ref(input [63:0] a, b, input [5:0] func, input predicted,
  output mispredict, taken);
  BranchModule dut(a, b, {6'b0,func}, predicted, taken, mispredict);
"""
    elif name == "CompressUnit":
        text = stock(name)
        body = compression(text)
    elif name == "Grant":
        impl = HERE / "GrantCheck.prp"
        text, body, bound = stock("OldestArbiter_42"), grant(), 6
    elif name == "RobPointers":
        impl = HERE / "RobCheck.prp"
        text = stock("RobEnqPtrWrapper") + stock("RobDeqPtrWrapper")
        body, bound = pointers(text), 4
    else:
        text = stock(name)
        impl, body = age(name, work)
        if name != "AgeDetector_28":
            bound = 4
    ref = work / "ref.sv"
    ref.write_text("`define SYNTHESIS\n" + text + body + "endmodule\n")
    module = "decide" if name == "Branch" else impl.stem
    return ref, impl, impl.stem + "." + module, bound


def check(name, root, rtl, args):
    work = root / name
    work.mkdir()
    ref_top = "Ref"
    if name in lsu_swap.STAGES:
        # Keep the surrounding stage intact and swap only its replay decisions.
        impl = lsu_swap.emit(name, work, rtl, args.lhd, ifu_swap.interface, ifu_swap.write_swap, ifu_swap.namespace)
        ref = rtl / (name + ".sv")
        top = ref_top = name
        bound = 6
    else:
        ref, impl, top, bound = prepare(name, rtl, work, args.small)
    if getattr(args, "prepare_only", False):
        return ref, ref_top, impl, top
    if name == "ICacheReplacer":
        bound = args.cache_bound
    result = work / "result.json"
    cmd = [args.lhd, "lec", "--ref", ref, "--ref-top", ref_top, "--impl", impl, "--impl-top", top,
           "--workdir", work / "build", "--result-json", result,
           "--set", "formal.effort=proof", "--set", "formal.solver=cvc5"]
    if bound:
        cmd.extend(["--set", "formal.engine=bmc", "--set", f"formal.bound={bound}"])
    with (work / "log").open("w") as out:
        proc = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT)
    return assess(name, result, bound, proc.returncode)


def assess(name, result, bound, returncode):
    work = result.parent
    data = json.loads(result.read_text()) if result.exists() else {}
    lec = data.get("lec", {})
    verdict = lec.get("verdict", "error")
    cycles = lec.get("bound", 0)
    passed = verdict == "proven-full" or (bound is not None and verdict == "proven-bounded" and cycles >= bound)
    timed_out = verdict in ("timeout-budget", "timeout-memory")
    # Timeout results omit the proof metadata. Successful proofs must report it.
    empty = [] if timed_out else None
    ok = (returncode == 0 and (passed or timed_out)
          and lec.get("trusted_definitions", empty) == [] and lec.get("ignored_memories", empty) == [])
    print(name, verdict, cycles or "", "" if ok else f"FAIL, see {work / 'log'}", flush=True)
    return ok, (name, verdict, cycles or "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("cases", nargs="*", help=", ".join(CASES))
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    parser.add_argument("--noop-home", type=Path, default=os.getenv("NOOP_HOME"))
    parser.add_argument("--rtl", type=Path, default=os.getenv("RTL"))
    parser.add_argument("--small", type=Path, help="Include Chisel variants emitted by EmitLecReference")
    parser.add_argument("--cache-bound", type=int, default=4, help="Cycles for the stock ICacheReplacer")
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent LEC processes")
    args = parser.parse_intermixed_args()
    if args.cache_bound < 1:
        parser.error("--cache-bound must be positive")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if not args.noop_home or subprocess.check_output(
            ["git", "-C", args.noop_home, "rev-parse", "HEAD"], text=True).strip() != REV:
        parser.error(f"Set NOOP_HOME to the pinned XiangShan checkout at {REV}")
    rtl = args.rtl or args.noop_home / "build/rtl"
    variants = [*lec_blocks.SMALL_ICACHE, *lec_blocks.SMALL_AGES, *lec_blocks.SMALL_TYPES, *lec_recovery.REDUCED]
    available = CASES + (variants if args.small else [])
    cases = args.cases or available
    if set(cases) - set(available) or len(set(cases)) != len(cases):
        parser.error("Choose distinct cases from " + ", ".join(available))
    if args.small and args.cases:
        for family, variants in [("ICacheReplacer", lec_blocks.SMALL_ICACHE), ("VTypeGen", lec_blocks.SMALL_TYPES),
                                 ("AgeDetector", lec_blocks.SMALL_AGES),
                                 ("AgeDetector_36", ["ReplayAge3x1", "ReplayAge4x2"]),
                                 ("SourceB", ["SourceB2", "ProbeBurst", "ProbeArb"])]:
            if family in cases or (family == "AgeDetector" and set(cases).intersection(AGES)):
                cases.extend(name for name in variants if name not in cases)
    root = args.work.resolve()
    root.mkdir(parents=True, exist_ok=True)
    failed = False
    with (root / "summary.csv").open("x", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["block", "verdict", "cycles"])
        with ThreadPoolExecutor(max_workers=args.jobs) as workers:
            jobs = {name: workers.submit(check, name, root, rtl, args) for name in cases}
            for name in cases:
                ok, row = jobs[name].result()
                writer.writerow(row)
                out.flush()
                failed |= not ok
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
