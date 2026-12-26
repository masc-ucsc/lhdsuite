"""Lint the exact reference/implementation boundaries used by the XS comparison drivers."""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import check_lec
import connected_lec
import copy_lec
import dispatch_lec
import fp_control
import fp_lec
import frontend_hierarchy
import frontend_lec
import hierarchy_lec as hierarchy
import ifu_swap
import lec_blocks
import lec_recovery
import mmu_lec
import recovery_lec
import reduced_lec
import transactions_lec
import vector_float_lec

CUTS = (mmu_lec, frontend_lec, recovery_lec, copy_lec, vector_float_lec, fp_control)
REDUCED = (reduced_lec, connected_lec, transactions_lec, dispatch_lec)


def swap(args, name, work):
    work.mkdir()
    rtl = args.rtl
    top = "Ftq" if name == "FtqQueues" else name
    if name == "FetchPath":
        stock = ifu_swap.fetch_path(rtl)[0]
        roots = ["Ifu", "IBuffer"]
    else:
        stock = ""
        roots = [top]
    if re.fullmatch(r"(Directory|DataStorage)_[1-3]", name):
        base = name.split("_")[0]
        emitted = ifu_swap.emit(base, work, rtl, args.livehd, args.lhd).read_text()
        header = (rtl / f"{name}.sv").read_text().replace(f"module {name}(", f"module {base}(", 1)
        module = "L2DirectoryPipe" if base == "Directory" else "L2DataPipe"
        body = (work / f"{base}.v").read_text().replace(f"module {module}(", f"module {base}(", 1)
        wrapper = ifu_swap.adapter(header, body, base).replace(f"module {base}(", f"module {name}(", 1)
        impl = emitted.split(f"module {base}(")[0] + wrapper
    elif name in ("FetchPath", "FtqQueues"):
        names = roots if name == "FetchPath" else ("ResolveQueue", "PrefetchQueue")
        impl = stock or (rtl / "Ftq.sv").read_text()
        for child in names:
            impl += "\n" + ifu_swap.emit(child, work, rtl, args.livehd, args.lhd).read_text()
    else:
        impl = ifu_swap.emit(name, work, rtl, args.livehd, args.lhd).read_text()
    ref = work / "ref.sv"
    port = work / "impl.sv"
    prefix = chr(96) + "define SYNTHESIS\n"
    reference = stock + "\n" + fp_lec.closure(rtl, roots)
    if "PrintCommitIDModule printCommitIDMod" in reference:
        extra = (rtl / "PrintCommitIDModule.v").read_text()
        reference += "\n" + extra
    ref.write_text(prefix + reference)
    # SimTop's hierarchical performance probes have no outward ports.
    impl = impl.replace("\n".join(ifu_swap.probes()), "")
    # Resolve only explicit external RTL leaves (e.g. SRAMs), never the replaced top.
    seen = set(re.findall(r"^module (\w+)", impl, re.MULTILINE))
    if top not in seen:
        raise ValueError(f"No implementation of {top}")
    pending = [impl]
    while pending:
        for child in re.findall(r"^\s*(\w+)\s+\w+\s*\(", pending.pop(), re.MULTILINE):
            path = rtl / (child + ".sv")
            if child not in seen and path.is_file():
                seen.add(child)
                pending.append(path.read_text())
                impl += "\n" + pending[-1]
    if "PrintCommitIDModule printCommitIDMod" in impl:
        impl += "\n" + (rtl / "PrintCommitIDModule.v").read_text()
    port.write_text(prefix + impl)
    return ref, top, port, top


def jobs(args):
    for name in ("Directory", "DataStorage"):
        for bank in range(1, 4):
            yield "swap", f"{name}_{bank}"
    for suite, rtl in (("children", args.rtl), ("minimal_children", args.minimal)):
        if rtl:
            children = set()
            for parent in (*hierarchy.blocks.FREE, "SourceB"):
                for child, instance, _ in hierarchy.INSTANCE.findall((rtl / (parent + ".sv")).read_text()):
                    if child.startswith("SnapshotGenerator") or instance == "issueArb":
                        children.add(child)
            for name in sorted(children):
                yield suite, name
    for name in ifu_swap.BLOCKS:
        if name != "CachePaths":
            yield "swap", name
    for suite in (*CUTS, *REDUCED):
        for name in suite.CASES:
            yield suite.__name__, name
    for name, (generate, _) in fp_control.CASES.items():
        if generate == fp_control.scheduler:
            yield "fp_small", name
    for fmt in "hsd":
        for op in fp_lec.cases(fmt):
            yield "fp_lec", f"{op}.{fmt}"
    for name in [
        *check_lec.CASES,
        *lec_blocks.SMALL_ICACHE,
        *lec_blocks.SMALL_TYPES,
        *lec_blocks.SMALL_AGES,
        *lec_recovery.REDUCED,
    ]:
        yield "blocks", name
    for name in sorted(frontend_hierarchy.supported_modules()):
        yield "frontend", name
    for name in sorted(hierarchy.supported_modules()):
        yield "default", name
        if name in hierarchy.FOCUSED:
            yield "focused", name
        if args.minimal and (args.minimal / (name + ".sv")).is_file():
            yield "minimal", name
            if name in hierarchy.FOCUSED:
                yield "minimal_focused", name


def prepare(args, suite, name):
    work = args.work / name
    if suite.endswith("children"):
        work.mkdir()
        rtl = args.rtl if suite == "children" else args.minimal
        _, impl, _ = hierarchy.swap(rtl, work, name, args.lhd)
        ref = fp_lec.closure(rtl, [name])
        for side, text in (("ref", ref), ("impl", impl)):
            (work / f"{side}.sv").write_text(chr(96) + "define SYNTHESIS\n" + text)
        return work / "ref.sv", name, work / "impl.sv", name
    if suite == "swap":
        return swap(args, name, work)
    if suite == "blocks":
        return check_lec.check(name, args.work, args.rtl, args)
    if suite == "frontend":
        return frontend_hierarchy.check(args, name)
    if suite in ("minimal", "default", "focused", "minimal_focused"):
        work.mkdir()
        rtl = args.minimal if suite.startswith("minimal") else args.rtl
        hierarchy.assemble(
            rtl,
            work,
            name,
            args.lhd,
            focused=suite.endswith("focused"),
            extended=True,
            full_rename=True,
            fp_literals=True,
        )
        return work / "ref.sv", name, work / "impl.sv", name
    if suite == "fp_small":
        args.small = True
        return fp_control.run(args, name)
    if suite == "fp_lec":
        return fp_lec.run(args, name)
    for driver in CUTS:
        if suite == driver.__name__:
            args.small = False
            return driver.run(args, name)
    for driver in REDUCED:
        if suite == driver.__name__:
            args.small = args.minimal if driver == dispatch_lec else args.reduced
            return reduced_lec.run(args, name, driver.CASES)
    raise ValueError(suite)


def ports(path, top):
    # Only parse LiveHD's normalized Verilog writer, including escaped tuple paths.
    body = re.search(rf"^module {re.escape(top)}\(\n(.*?)^\);", path.read_text(), re.DOTALL | re.MULTILINE)
    if not body:
        raise ValueError(f"Missing {top} in {path}")
    result = {}
    for line in body[1].splitlines():
        match = re.fullmatch(
            r"\s*,?(input|output|inout)\s+(?:reg\s+)?(?:signed\s+)?(?:\[(\d+):0\]\s+)?\\?(\S+)\s*", line
        )
        if not match or match[3] in result:
            raise ValueError(f"Unexpected port {line!r} in {path}")
        result[match[3]] = (match[1], int(match[2] or 0) + 1)
    if not result:
        raise ValueError(f"No ports on {top}")
    return result


def lint(args, path, top, side):
    work = args.directory / side
    work.mkdir()
    emitted = work / "design.v"
    with (work / "compile.log").open("w") as log:
        subprocess.run(
            [args.lhd, "compile", path, "--top", top, "--workdir", work, "--emit", emitted, "--diag-fmt", "pretty"],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=args.timeout,
        )
    report = json.loads((work / "lint.json").read_text())
    counts = Counter(issue["code"] for issue in report["issues"])
    messages = (work / "compile.log").read_text().splitlines()
    warnings = sum(line.startswith("livehd:") and ":warning:" in line for line in messages)
    if warnings:
        counts["compiler-warning"] = warnings
    module = top.split(".")[-1]
    src = emitted if path.suffix == ".prp" else path
    with (work / "verilator.log").open("w") as log:
        subprocess.run(
            [
                "verilator",
                "--lint-only",
                "-Wno-fatal",
                "-I" + str(args.livehd / "tech/rtl"),
                "--top-module",
                module,
                src,
            ],
            cwd=work,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=args.timeout,
        )
    counts.update(
        "v-" + item
        for item in re.findall(r"^%Warning-([\w]+):", (work / "verilator.log").read_text(), re.MULTILINE)
    )
    return ports(emitted, module), report["graph_checks_complete"], counts


def run(options, job):
    suite, name = job
    args = argparse.Namespace(**vars(options))
    args.work = options.work / suite
    args.directory = args.work / name
    row = [suite, name, "error", "", "", "", ""]
    try:
        ref, rt, impl, it = prepare(args, suite, name)
        sides = []
        for i, (label, path, top) in enumerate([("stock", ref, rt), ("port", impl, it)]):
            pins, full, counts = lint(args, path, top, label)
            sides.append(pins)
            row[5 + i] = " ".join(f"{key}={n}" for key, n in sorted(counts.items()))
            if not full:
                row[5 + i] += " incomplete"
        a, b = sides
        diff = {key: (a.get(key), b.get(key)) for key in sorted(a.keys() | b.keys()) if a.get(key) != b.get(key)}
        if diff:
            (args.directory / "delta.json").write_text(json.dumps(diff, indent=2))
        row[2] = "different" if diff else "match"
        row[3:5] = [len(a), len(b)]
    except Exception:  # noqa: BLE001 - retain traceback and continue independent checks
        (args.work / (name + ".error")).write_text(traceback.format_exc())
    print(*row[:5], flush=True)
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
    args = parser.parse_args()
    for key in ("rtl", "minimal", "small", "reduced", "work", "livehd"):
        if getattr(args, key):
            setattr(args, key, getattr(args, key).resolve())
    args.prepare_only = True
    os.environ["LIVEHD"] = str(args.livehd)
    args.sim = args.mutate = False
    cases = [job for job in jobs(args) if re.search(args.select, "/".join(job))]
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
        writer.writerow(
            [
                "suite",
                "case",
                "ports",
                "reference",
                "implementation",
                "reference_findings",
                "implementation_findings",
            ]
        )
        writer.writerows(rows)
    print(Counter(r[2] for r in rows))
    return int(any(r[2] != "match" for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
