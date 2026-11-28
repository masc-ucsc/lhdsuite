"""Run Verilator and LiveHD on the native mixed SoC with the same boot ROM."""

import argparse
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Each payload is defined while its channel is valid, also during backpressure.
SIGNALS = {
    "ar_valid": (
        "ar_addr",
        "ar_id",
        "ar_len",
        "ar_size",
        "ar_burst",
        "ar_lock",
        "ar_cache",
        "ar_prot",
        "ar_qos",
    ),
    "r_valid": ("r_id", "r_data", "r_last"),
    "aw_valid": (
        "aw_addr",
        "aw_id",
        "aw_len",
        "aw_size",
        "aw_burst",
        "aw_lock",
        "aw_cache",
        "aw_prot",
        "aw_qos",
    ),
    "w_valid": ("w_data", "w_strb", "w_last"),
    "b_valid": ("b_id",),
    "serial_out_valid": ("serial_out_data",),
}
ALWAYS = (
    "ar_ready",
    "r_ready",
    "aw_ready",
    "w_ready",
    "b_ready",
    "uart_tx",
    "mem_ticks",
    "tap_ticks",
    "landed",
    "jtag_tdo",
    "serial_in_ready",
)


def drivers(work, cycles):
    fields = list(ALWAYS)
    cpp = [f"dut.{f}" for f in ALWAYS]
    py = []
    for valid, payload in SIGNALS.items():
        fields.append(valid)
        cpp.append(f"dut.{valid}")
        for f in payload:
            fields.append(f)
            cpp.append(f"(dut.{valid} ? dut.{f} : 0)")
            py.extend(
                [f"    mut {f}:U64 = 0", f"    if dut.{valid} != 0 {{ {f} = dut.{f} }}"]
            )
    for f in [*ALWAYS, *SIGNALS]:
        py.append(f"    const {f} = dut.{f}")
    row = " ".join("{" + f + "}" for f in fields)
    (work / "native_tb.prp").write_text(
        'const top = import("lg:NativeMixedSoc")\n'
        f"test top.boot(cycles:U32={cycles}, trace_rows:U32=1) {{\n"
        "  mut dut = top\n  mut sum:U64 = 0\n  tick cycles {\n"
        "    dut.reset = clock < 32\n    step\n" + "\n".join(py) + "\n"
        "    wrap sum = (sum * 31 + landed + ar_addr + w_strb) & 0x7fffffffffffffff\n"
        f'    if trace_rows != 0 {{ puts("edge {{clock}} {row}") }}\n  }}\n'
        '  puts("checksum {sum}")\n  assert(dut.landed == 0xffff)\n}\n'
    )
    (work / "native_tb.cpp").write_text(
        '#include "VNativeMixedSoc.h"\n#include <cstdio>\n#include <cstring>\n'
        "int main(int argc, char **argv) {\n  VNativeMixedSoc dut;\n"
        '  const bool trace = argc < 2 || std::strcmp(argv[1], "+trace_rows=0") != 0;\n'
        "  unsigned long long sum = 0;\n"
        f"  for (unsigned long long cycle=0; cycle<{cycles}; ++cycle) {{\n"
        "    dut.reset=cycle<32; dut.clock=0; dut.eval(); dut.clock=1; dut.eval();\n"
        "    sum = (sum * 31 + dut.landed + (dut.ar_valid ? dut.ar_addr : 0) + "
        "(dut.w_valid ? dut.w_strb : 0)) & 0x7fffffffffffffffULL;\n"
        '    if (trace) std::printf("edge %llu'
        + " %llu" * len(fields)
        + '\\n", cycle, '
        + ", ".join("(unsigned long long)" + e for e in cpp)
        + ");\n  }\n"
        '  std::printf("checksum %llu\\n", sum);\n  dut.final(); return dut.landed != 0xffff;\n}\n'
    )
    return fields


def rows(path, fields):
    with path.open() as log:
        for line in log:
            if line.startswith("edge ") or ":puts:edge " in line:
                values = list(map(int, line.split("edge ", 1)[1].split()))
                if len(values) != len(fields) + 1:
                    raise ValueError(f"incomplete sample in {path}: {line}")
                yield values


def compare(a, b, fields, cycles):
    left, right = rows(a, fields), rows(b, fields)
    for cycle in range(cycles):
        ref, dut = next(left, []), next(right, [])
        if not ref or not dut or ref[0] != cycle or dut[0] != cycle:
            raise ValueError(f"missing or out-of-order sample at cycle {cycle}")
        for name, x, y in zip(fields, ref[1:], dut[1:]):
            if x != y:
                raise ValueError(f"cycle {cycle}, {name}: {a.name}={x}, {b.name}={y}")
    if next(left, None) is not None or next(right, None) is not None:
        raise ValueError("extra samples")
    if ref[fields.index("landed") + 1] != 0xFFFF:
        raise ValueError("the workload did not complete on all sixteen harts")
    print(f"PASS {cycles} edges, {len(fields)} observed fields per edge")


def run(cmd, log):
    print("CMD", shlex.join(map(str, cmd)), flush=True)
    start = time.perf_counter()
    with log.open("w") as out:
        if log.suffix == ".trace":
            # Runtime diagnostics on stderr can split a buffered trace row.
            with log.with_suffix(".stderr").open("w") as err:
                result = subprocess.run(
                    list(map(str, cmd)), check=False, stdout=out, stderr=err
                )
        else:
            result = subprocess.run(
                list(map(str, cmd)), check=False, stdout=out, stderr=subprocess.STDOUT
            )
    elapsed = time.perf_counter() - start
    if log.suffix != ".trace":
        print(
            f"METRIC {log.stem.replace('.', '_').replace('-', '_')} {elapsed:.3f} s",
            flush=True,
        )
    if result.returncode:
        diagnostics = log.with_suffix(".stderr") if log.suffix == ".trace" else log
        raise SystemExit(f"{cmd[0]} exited {result.returncode}, see {diagnostics}")


def simulate(cmd, work, name, cycles):
    timed = work / (name + "_sim.log")
    trace = work / (name + ".trace")
    run([*cmd, "+trace_rows=0"], timed)
    run(cmd, trace)
    # Use the Verilator oracle for the standard workload and require the timed
    # and fully observed executions to produce the same checksum at any length.
    checksum = re.compile(r"(?:^|:puts:)checksum (\d+)$", re.MULTILINE)
    summary = timed.read_text()
    if re.search(r"(?:^|:puts:)edge ", summary, re.MULTILINE):
        raise ValueError(f"{name}: the timed simulator emitted trace rows. See {timed}")
    result = checksum.findall(summary)
    if (
        len(result) != 1
        or result != checksum.findall(trace.read_text())
        or (cycles == 36000 and result != ["8582514245089663771"])
    ):
        raise ValueError(
            f"{name}: unexpected checksum {result}. See {timed} and {trace}"
        )


def verilate(w, sources, name, jobs, cycles):
    obj = w / ("obj" if name == "reference" else "obj-" + name)
    run(
        [
            "verilator",
            "--cc",
            "--exe",
            "--build",
            "--assert",
            "--top-module",
            "NativeMixedSoc",
            "--Mdir",
            obj,
            "-j",
            jobs,
            "-Wno-fatal",
            "-Wno-PINMISSING",
            "--timescale",
            "1ns/1ps",
            "-DSYNTHESIS",
            *sources,
            w / "native_tb.cpp",
        ],
        w / (name + ".build.log"),
    )
    simulate([obj / "VNativeMixedSoc"], w, name, cycles)


def hybrid(w, lhd, jobs, cycles):
    files = [Path(line) for line in (w / "reference.f").read_text().splitlines()]
    for name in ("RocketALU", "RocketALU_12"):
        target = w / (name + ".sv")
        run(
            [
                lhd,
                "compile",
                HERE / "units" / (name + ".prp"),
                "--top",
                name,
                "--emit",
                target,
                "--workdir",
                w / (name + "-work"),
            ],
            w / (name + ".compile.log"),
        )
        if name == "RocketALU_12":
            # The private BOOM implementation has the same name as the public RV32 ALU.
            target.write_text(
                re.sub(r"\bRocketALU\b", "NativeBoomIntegerALU", target.read_text())
            )
        hits = [i for i, p in enumerate(files) if p.name == target.name]
        if len(hits) != 1:
            raise ValueError(
                f"expected one definition of {name} in the native filelist"
            )
        files[hits[0]] = target
    filelist = w / "hybrid.f"
    filelist.write_text("".join(str(p) + "\n" for p in files))
    verilate(w, ["-F", filelist, HERE / "NativeMixedSoc.sv"], "hybrid", jobs, cycles)


def bind_units(tree):
    # Keep the native Chisel enum interface on the caller side. The maintained
    # ALUs take that same operation as a packed five-bit word.
    enum = "(e4:U1, e3:U1, e2:U1, e1:U1, e0:U1)"
    bits = " | ".join(f"(io_fn.e{i} << {i})" for i in range(5))
    for name, width, outputs in (
        ("RocketALU", 32, (("io_out", 32), ("io_adder_out", 32), ("io_cmp_out", 1))),
        ("RocketALU_12", 64, (("io_out", 64),)),
    ):
        native = tree / (name + ".prp")
        if (
            not native.is_file()
            or f"io_in1:U{width}" not in native.read_text().splitlines()[0]
        ):
            raise ValueError(
                f"expected the native {width}-bit {name} before binding its Pyrope implementation"
            )
        unit = os.path.relpath(HERE / "units" / name, tree.resolve())
        dw = "io_dw:U1, " if width == 64 else ""
        args = "io_dw, " if width == 64 else ""
        returns = ", ".join(f"{key}:U{size}" for key, size in outputs)
        (tree / (name + ".prp")).write_text(
            f'const alu = import("{unit}.{name}")\n\n'
            f"pub comb {name}({dw}io_fn:{enum}, io_in2:U{width}, io_in1:U{width}) -> ({returns}) {{\n"
            f"  const opcode = {bits}\n"
            f"  const result = alu({args}io_fn=opcode, io_in2, io_in1)\n"
            + "".join(f"  {key} = result.{key}\n" for key, _ in outputs)
            + "}\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="output directory from prepare.py")
    parser.add_argument("--lhd", required=True, type=Path)
    parser.add_argument("--cycles", type=int, default=36000)
    parser.add_argument("-j", type=int, default=6)
    parser.add_argument(
        "--leg",
        choices=(
            "reference",
            "source",
            "direct",
            "translated",
            "hybrid",
            "pyrope",
            "compare",
            "all",
        ),
        default="all",
    )
    parser.add_argument(
        "--verify-rtl",
        action="store_true",
        help="emit Verilog from the translated Pyrope and check it against the reference with Verilator",
    )
    parser.add_argument("--pyrope-dir", type=Path)
    args = parser.parse_args()
    if args.verify_rtl and args.leg != "translated":
        parser.error("--verify-rtl requires --leg translated")
    if args.cycles < 1 or args.j < 1:
        parser.error("cycles and build jobs must be positive")
    w = args.work.resolve()
    if args.verify_rtl and not (w / "reference.trace").is_file():
        parser.error(
            "--verify-rtl needs reference.trace from chisel-verilator in the same workdir"
        )
    if args.leg == "source":
        source = (args.pyrope_dir or w / "translated").resolve() / "NativeMixedSoc.prp"
        if not source.is_file():
            parser.error(
                f"missing {source}. Supply --pyrope-dir or run chisel-pyrope-livehd first"
            )
    fields = drivers(w, args.cycles)
    if args.leg in ("reference", "all"):
        verilate(
            w,
            ["-F", w / "reference.f", HERE / "NativeMixedSoc.sv"],
            "reference",
            args.j,
            args.cycles,
        )
    if args.leg == "hybrid":
        hybrid(w, args.lhd, args.j, args.cycles)
        compare(w / "reference.trace", w / "hybrid.trace", fields, args.cycles)
    if args.leg in ("source", "direct", "translated", "pyrope", "all"):
        leg = "pyrope" if args.leg == "all" else args.leg
        if leg == "source":
            design = source
        elif leg == "direct":
            directory = w / "native-ln"
            output = f"ln:{directory}"
            design = output
        else:
            directory = w / leg
            output = f"pyrope:{directory}"
            design = directory / "NativeMixedSoc.prp"
        read = "translate" if leg == "pyrope" else leg + "-read"
        setup = "setup" if leg == "pyrope" else leg + "-setup"
        work = w / ("sim-work" if leg == "pyrope" else leg + "-work")
        if leg != "source":
            run(
                [
                    args.lhd,
                    "compile",
                    "verilog",
                    "--top",
                    "NativeMixedSoc",
                    "--emit-dir",
                    output,
                    "--workdir",
                    w / read,
                    "--",
                    "-F",
                    w / "pyrope.f",
                    HERE / "NativeMixedSoc.sv",
                    "--timescale=1ns/1ps",
                    "-DSYNTHESIS",
                ],
                w / (read + ".log"),
            )
        if leg == "pyrope":
            bind_units(directory)
        run(
            [
                args.lhd,
                "sim",
                design,
                w / "native_tb.prp",
                "--workdir",
                work,
                "--set",
                "compile.unknown_zero=true",
                "--set",
                "sim.init_zero=true",
                "--set",
                "sim.vcd=false",
                "--setup-only",
            ],
            w / (setup + ".log"),
        )
        phases = json.loads((w / (setup + ".log")).read_text().splitlines()[-1])[
            "phases"
        ]
        codegen = sum(
            phase["ms"]
            for phase in phases
            if phase["name"] in ("pass.lnast_sim", "sim.tbgen")
        )
        compile_ms = sum(phase["ms"] for phase in phases) - codegen
        print(
            f"  compile {compile_ms / 1000:.3f} s, simulator code generation {codegen / 1000:.3f} s",
            flush=True,
        )
        simulate(
            [
                args.lhd.resolve().with_name("lhd_simrt"),
                work / "sim",
                "--init-zero",
                "--set",
                "sim.unknown_zero=true",
                "--no-checkpoint",
            ],
            w,
            leg,
            args.cycles,
        )
        if leg in ("source", "direct", "translated"):
            if (w / "reference.trace").is_file():
                compare(
                    w / "reference.trace", w / (leg + ".trace"), fields, args.cycles
                )
            else:
                print(
                    f"Completed {args.cycles} cycles. Trace: {w / (leg + '.trace')}. "
                    "Run chisel-verilator in this workdir for a reference trace."
                )
    if args.leg in ("compare", "all"):
        compare(w / "reference.trace", w / "pyrope.trace", fields, args.cycles)

    if args.verify_rtl:
        rtl = w / "roundtrip.sv"
        includes = Path(
            os.environ.get("LIVEHD_RTL", HERE.parents[2] / "livehd/ware/rtl")
        )
        run(
            [
                args.lhd,
                "compile",
                w / "translated/NativeMixedSoc.prp",
                "--top",
                "NativeMixedSoc",
                "--emit",
                rtl,
                "--workdir",
                w / "roundtrip-build",
                "--set",
                "compile.formal.mode=none",
            ],
            w / "roundtrip-emit.log",
        )
        verilate(
            w, ["-I" + str(includes.resolve()), rtl], "roundtrip", args.j, args.cycles
        )
        compare(w / "reference.trace", w / "roundtrip.trace", fields, args.cycles)
