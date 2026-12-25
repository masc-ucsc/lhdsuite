"""Compare XiangShan parent modules with explicit child boundaries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from functools import lru_cache
from pathlib import Path
import json
import os
import re
import subprocess

import check_lec
import ifu_swap
import lec_blocks
import lsu_swap

INSTANCE = re.compile(r"^  (\w+) (\w+) \(\n(.*?)^  \);", re.M | re.S)
PORT = re.compile(r"^    \.(\w+)\s*\((.*?)\),?\s*(?=^    \.|\Z)", re.M | re.S)


@lru_cache(None)
def signature(rtl, name):
    text = (rtl / f"{name}.sv").read_text()
    if name == "ClockGate":
        text = text.replace("module ClockGate (", "module ClockGate(").replace("wire ", "")
    return ifu_swap.interface(text, name)


def boundary(rtl, name, children):
    """Expose each cut child's outputs as independent primary inputs. Observe every driven input."""
    text = (rtl / f"{name}.sv").read_text()
    header, _, _ = signature(rtl, name)
    ports, mapping, instances = [], [], []

    def add_port(direction, bits, child, inst, pin):
        port = f"hport_{len(ports)}"
        width = f"[{bits - 1}:0] " if bits > 1 else ""
        ports.append(f"  {direction} {width}{port}")
        mapping.append((port, direction, bits, child, inst, pin))
        return port

    def expose(m):
        child, inst, body = m.groups()
        instances.append((child, inst))
        _, cin, cout = signature(rtl, child)
        pairs = PORT.findall(body)
        names = dict(pairs).keys()
        if len(names) != len(pairs) or names != cin.keys() | cout.keys():
            diff = names ^ (cin.keys() | cout.keys())
            raise ValueError((name, child, inst, len(pairs), sorted(diff)[:5]))
        if child in children:
            extra = []
            for key, direction, bits, sub, path, pin in children[child]:
                port = add_port(direction, bits, sub, f"{inst}.{path}", pin)
                extra.append(f"    .{key} ({port})")
            return m[0] if not extra else m[0].removesuffix("\n  );") + ",\n" + ",\n".join(extra) + "\n  );"
        assigns = []
        for pin, net in pairs:
            to_child = pin in cin
            if net.strip() in ("", "/* unused */"):
                if to_child:
                    raise ValueError(f"Unconnected input {inst}.{pin}")
                continue
            bits = (cin if to_child else cout)[pin].width
            direction = "output" if to_child else "input"
            port = add_port(direction, bits, child, inst, pin)
            lhs, rhs = (port, net) if to_child else (net, port)
            assigns.append(f"  assign {lhs} = {rhs};")
        return "\n".join(assigns)

    text = INSTANCE.sub(expose, text)
    if len(instances) != len({inst for _, inst in instances}):
        raise ValueError(f"Duplicate instance in {name}")
    if not instances or set(children) - {c for c, i in instances}:
        raise ValueError(f"Check {name} hierarchy, found {instances[:5]}")
    if ports:
        expanded = header[:-3] + ",\n" + ",\n".join(ports) + "\n);"
        text = text.replace(header, expanded, 1)
    return text, mapping


PATHS = {
    "XSCore": ("Frontend", "Backend", "MemBlock"),
    "Frontend": ("Ifu", "IBuffer"),
    "Backend": ("Region",),
    "Region": ("ExuBlock",),
    "ExuBlock": ("ExeUnitImp", "ExeUnitImp_1", "ExeUnitImp_2", "ExeUnitImp_4", "ExeUnitImp_6", "ExeUnitImp_7"),
    "ExeUnitImp": ("Alu",),
    "ExeUnitImp_1": ("BranchUnit",),
    "ExeUnitImp_2": ("Alu",),
    "ExeUnitImp_4": ("Alu",),
    "ExeUnitImp_7": ("Alu",),
    "ExeUnitImp_6": ("Alu", "VSetUnit"),
    "VSetUnit": ("VSetFuncUnit",),
    "MemBlock": ("NewLoadUnit",),
}


INTACT = {"Alu", "BranchUnit", "Ifu", "IBuffer", "NewLoadUnit"}
REPLACEMENTS = {"AluDataModule", "BranchModule", "VTypeGen", "IfuUncacheUnit", "RvcExpander", "VSetFuncUnit", *lsu_swap.STAGES}


def compiled_adapter(work, name, lhd, stock, source, pins, entry=None):
    header, inputs, outputs = ifu_swap.interface(stock, name)
    lec_blocks.adapt(stock, name, pins)
    entry = entry or source.stem
    path = work / (source.stem + ".v")
    subprocess.run([lhd, "compile", source, "--top", f"{source.stem}.{entry}", "--workdir", work / ("compile_" + source.stem),
                    "--emit", path, "--diag-fmt", "pretty"], check=True)
    generated = path.read_text()
    _, in_prp, out_prp = ifu_swap.interface(generated, entry)
    if pins.keys() != in_prp.keys() | out_prp.keys():
        raise ValueError(f"Review {source.stem} pins")
    connections = []
    for key, net in pins.items():
        lanes = [net] if isinstance(net, str) else net
        stock_side, prp_side = (inputs, in_prp) if key in in_prp else (outputs, out_prp)
        # Only the implementation selects low function bits. Keep the
        # entire twelve-bit opcode symbolic on the Chisel side.
        if net == "io_func":
            width = {"Alu": 7, "decide": 6}[entry]
            if stock_side[net].width != 12 or prp_side[key].width != width:
                raise ValueError(f"Review {name} function encoding")
            connections.append(f"    .{key}(io_func[{width-1}:0])")
            continue
        if sum(stock_side[lane].width for lane in lanes) != prp_side[key].width:
            raise ValueError(f"Review {name}.{key} width")
        expr = lsu_swap.join(reversed(lanes)) if len(lanes) > 1 else lanes[0]
        connections.append(f"    .{key}({expr})")
    return (ifu_swap.namespace(generated, name) + "\n" + header + f"\n  XsPrp{name}_{entry} translated(\n"
            + ",\n".join(connections) + "\n  );\nendmodule\n")


def swap(rtl, work, name, lhd):
    stock = (rtl / f"{name}.sv").read_text()
    if name == "AluDataModule":
        body = compiled_adapter(work, name, lhd, stock, lec_blocks.BACK / "Alu.prp",
                                dict(a="io_src_0", b="io_src_1", op="io_func", result="io_result"))
    elif name == "BranchModule":
        body = compiled_adapter(work, name, lhd, stock, lec_blocks.BACK / "Branch.prp",
                                dict(a="io_src_0", b="io_src_1", func="io_func", predicted="io_predTaken",
                                     taken="io_taken", mispredict="io_mispredict"), "decide")
    elif name == "RvcExpander":
        body = compiled_adapter(work, name, lhd, stock, lec_blocks.HERE / "RvcCheck.prp",
                                dict(x="io_in", fsOff="io_fsIsOff", bits="io_out_bits", illegal="io_ill"))
    elif name == "VTypeGen":
        body = compiled_adapter(work, name, lhd, stock, lec_blocks.HERE / "TypeCheck.prp", lec_blocks.vtype_pins(8))
    elif name == "IfuUncacheUnit":
        body = compiled_adapter(work, name, lhd, stock, lec_blocks.HERE / "UncacheCheck.prp", lec_blocks.uncache_pins())
    elif name in lsu_swap.STAGES:
        source = None
        if name == "LoadUnitS2":
            _, inputs, _ = signature(rtl, name)
            widths = (inputs["io_pipeIn_bits_uop_robIdx_value"].width,
                      inputs["io_staNukeQueryReq_0_bits_sqIdx_value"].width,
                      inputs["io_pipeIn_bits_paddr"].width)
            rob, sq = {(6, 4, 48): (48, 16), (8, 6, 48): (160, 64)}[widths]
            source = lec_blocks.specialize(work, lec_blocks.XS / "mem/pyrope2/LoadReplay.prp",
                                           robSize=rob, storeQueue=sq)
        body = lsu_swap.emit(name, work, rtl, lhd, ifu_swap.interface, ifu_swap.write_swap,
                             ifu_swap.namespace, source).read_text()
    elif name == "VSetFuncUnit":
        body = ifu_swap.serial_swap.emit(name, work, rtl, lhd, ifu_swap.interface, ifu_swap.write_swap).read_text()
    else:
        raise ValueError(f"No substitution for {name}")
    return stock, body, []


def assemble(rtl, work, root, lhd, focused=False):
    """Keep one definition per type, but give each cut instance its own pins."""
    modules = {}
    paths = PATHS.copy()
    replacements = REPLACEMENTS.copy()
    if focused:
        paths["Frontend"] = ("Ifu",)
        replacements.remove("AluDataModule")

    def build(name, intact=False):
        if name in modules:
            return modules[name][2]
        if name in replacements:
            modules[name] = swap(rtl, work, name, lhd)
            return []
        if intact or name in INTACT:
            text = (rtl / f"{name}.sv").read_text()
            for child, _, _ in INSTANCE.findall(text):
                build(child, True)
            modules[name] = text, text, []
            return []
        keep = paths[name]
        children = {child: build(child) for child in keep}
        text, pins = boundary(rtl, name, children)
        modules[name] = text, text, pins
        return pins

    pins = build(root)
    changed = sorted(replacements.intersection(modules))
    if not changed:
        raise ValueError(f"No Pyrope block under {root}")
    # Include stock dependencies only on the reference side when the
    # implementation replaces their parent. The ALU and branch share SubModule.
    for name in list(modules):
        if name not in changed:
            continue
        for child, _, _ in INSTANCE.findall(modules[name][0]):
            if child not in modules:
                modules[child] = (rtl / f"{child}.sv").read_text(), "", []
    for index, side in enumerate(("ref", "impl")):
        (work / f"{side}.sv").write_text(chr(96) + "define SYNTHESIS\n" +
                                         "\n".join(mod[index] for mod in modules.values()))
    write_pins(work, pins)
    (work / "replacements.json").write_text(json.dumps(changed, indent=2) + "\n")
    return len(pins)


def write_pins(work, pins):
    with (work / "pins.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["port", "direction", "width", "module", "instance", "pin"])
        writer.writerows(pins)


def wiring(args):
    """Round-trip just the core interconnect through the Pyrope writer and reader."""
    label = "XSCore-wiring"
    work = args.work / label
    work.mkdir()
    text, pins = boundary(args.rtl, "XSCore", {})
    if {pin[3] for pin in pins} != set(PATHS["XSCore"]):
        raise ValueError("Review XSCore boundaries")
    write_pins(work, pins)
    ref = work / "ref.sv"
    ref.write_text(chr(96) + "define SYNTHESIS\n" + text)
    result = work / "result.json"
    with (work / "log").open("w") as out:
        subprocess.run([args.lhd, "compile", "--reader", "slang", ref, "--top", "XSCore",
                        "--emit-dir", f"pyrope:{work}/prp/", "--workdir", work / "compile"],
                       stdout=out, stderr=subprocess.STDOUT, check=True)
        proc = subprocess.run([args.lhd, "lec", "--ref", ref, "--ref-top", "XSCore",
                               "--impl", work / "prp/XSCore.prp", "--impl-top", "XSCore.XSCore",
                               "--workdir", work / "lec", "--result-json", result,
                               "--set", "formal.effort=proof", "--set", "formal.solver=cvc5"],
                              stdout=out, stderr=subprocess.STDOUT)
    ok, row = check_lec.assess(label, result, None, proc.returncode)
    return ok, (*row, len(pins))


CASES = ("Ifu", "IBuffer", "Alu", "BranchUnit", "VSetUnit", "NewLoadUnit",
         "ExuBlock", "Frontend", "Backend", "MemBlock", "XSCore")
FOCUSED = ("Frontend", "Backend", "XSCore")


# A negative control per major interface. Require an actual solver witness.
MUTATIONS = {"Ifu": ".fsOff(io_fsIsOff)", "BranchUnit": ".predicted(io_predTaken)",
             "NewLoadUnit": r".\ready (io_fastReplay_ready)"}


def check(args, name, focused=False, mutate=False):
    label = name + ("-focused" if focused else "")
    if mutate:
        label += "-mutated"
    work = args.work / label
    work.mkdir()
    count = assemble(args.rtl, work, name, args.lhd, focused)
    if mutate:
        path = work / "impl.sv"
        net = MUTATIONS[name]
        text = path.read_text()
        if text.count(net) != 1:
            raise ValueError(f"Review mutation of {name}")
        path.write_text(text.replace(net, net.replace("(", "(~")))
    result = work / "result.json"
    cmd = [args.lhd, "lec", "--ref", work / "ref.sv", "--impl", work / "impl.sv",
           "--ref-top", name, "--impl-top", name, "--workdir", work / "lec", "--result-json", result,
           "--set", "formal.effort=proof", "--set", "formal.solver=cvc5"]
    # Let the proof engine solve combinational substitutions just once.
    bound = args.bound if name in {"Frontend", "Ifu", "IfuUncacheUnit", "IBuffer", "VTypeGen",
                                   "LoadUnitS2", "LoadUnitS3", "NewLoadUnit", "MemBlock", "XSCore"} else None
    if bound:
        cmd.extend(["--set", "formal.engine=bmc", "--set", f"formal.bound={bound}"])
    with (work / "log").open("w") as out:
        proc = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT)
    if mutate:
        verdict = json.loads(result.read_text())["lec"]["verdict"]
        ok = verdict == "refuted-cex"
        print(label, verdict, "(expected refutation)" if ok else "FAIL", flush=True)
        return ok, (label, verdict, "", count)
    ok, row = check_lec.assess(label, result, bound, proc.returncode)
    return ok, (*row, count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("cases", nargs="*", help=", ".join(CASES))
    parser.add_argument("--rtl", type=Path, required=True, help="Unmodified split MinimalConfig or DefaultConfig RTL")
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    parser.add_argument("--bound", type=int, default=4)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--focused", action="store_true", help="Also isolate IFU and branch/vector setup paths")
    parser.add_argument("--wiring", action="store_true", help="Also round-trip the XSCore interconnect through Pyrope")
    parser.add_argument("--mutations", action="store_true", help="Also require three deliberately wrong adapters to refute")
    args = parser.parse_intermixed_args()
    if args.jobs < 1 or args.bound < 1:
        parser.error("jobs and bound must be positive")
    cases = args.cases or CASES
    if len(set(cases)) != len(cases) or set(cases) - (set(CASES) | set(PATHS) | REPLACEMENTS):
        parser.error("Choose distinct module names from the supported hierarchy")
    args.work = args.work.resolve()
    args.rtl = args.rtl.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    jobs = [(name, False) for name in cases]
    if args.focused:
        jobs.extend((name, True) for name in FOCUSED if name in cases)
    if args.mutations:
        jobs.extend((name, False, True) for name in MUTATIONS)
    success = True
    with (args.work / "summary.csv").open("x", newline="") as out, ThreadPoolExecutor(args.jobs) as workers:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["block", "verdict", "cycles", "cut_pins"])
        checks = [workers.submit(check, args, *job) for job in jobs]
        if args.wiring:
            checks.append(workers.submit(wiring, args))
        for future in checks:
            ok, row = future.result()
            writer.writerow(row)
            out.flush()
            success &= ok
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
