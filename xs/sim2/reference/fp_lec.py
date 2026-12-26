"""Compare scalar FP arithmetic transactions against the split XiangShan RTL."""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import check_lec
import ifu_swap

XS = Path(__file__).resolve().parents[2]


# Each row selects a legal scalar instruction and the matching Yunsuan opcode.
# The register operands stay symbolic. Conversions include the register moves.
def cases(fmt):
    typ = {"h": 1, "s": 2, "d": 3}[fmt]
    suffix = {"h": 2, "s": 0, "d": 1}[fmt] << 25

    def row(unit, cycles, code, fn, mode=0, src=0):
        return unit, cycles, code, (fn << 27) | suffix | (src << 20) | (mode << 12) | 0x53

    table = {}
    for name, code, fn, mode in (
        ("add", 0, 0, 0),
        ("sub", 1, 1, 0),
        ("min", 2, 5, 0),
        ("max", 3, 5, 1),
        ("sgnj", 5, 4, 0),
        ("sgnjn", 6, 4, 1),
        ("sgnjx", 7, 4, 2),
        ("minm", 8, 5, 2),
        ("maxm", 9, 5, 3),
    ):
        table[name] = row("FAluFlt", 1, code << 6 | typ << 1, fn, mode)
    for name, code, mode in (("eq", 0, 2), ("le", 2, 0), ("lt", 6, 1), ("leq", 3, 4), ("ltq", 7, 5)):
        table[name] = row("FCMPFlt", 3, code << 4 | 8 | typ << 1, 20, mode)
    table["class"] = row("FCMPFlt", 3, 64 | typ << 1, 28, 1)
    table["mul"] = row("FMulFlt", 2, 256 | typ << 1, 2)
    for n, name in enumerate(("madd", "msub", "nmsub", "nmadd")):
        code = (0, 2, 3, 1)[n] << 6 | 32 | typ << 1
        table[name] = ("FMA", 3, code, suffix | 0x43 | (n << 2))
    for name, fn in (("div", 3), ("sqrt", 11)):
        table[name] = row("FDivSqrtFlt", 0, (8 if fn == 11 else 0) | typ << 1, fn)
    for rs, kind in enumerate(("w", "wu", "l", "lu")):
        width = 2 + (rs >> 1)
        table["to" + kind] = row("FCVTFlt", 3, width << 7 | typ << 5 | (rs & 1) << 3 | 2, 24, src=rs)
        table["from" + kind] = row("I2F", 3, typ << 7 | width << 5 | (rs & 1) << 3 | 4, 26, src=rs)
    table["fli"] = row("I2F", 3, typ << 7 | typ << 5 | 20, 30, src=1)
    table["mvx"] = row("FCVTFlt", 3, typ << 7 | 6, 28)
    table["mvf"] = row("I2F", 3, typ << 7 | 3 << 5 | 28, 30)
    for n, other in enumerate("sdh"):
        if other != fmt:
            table["cvt" + other] = row("FCVTFlt", 3, typ << 7 | (2, 3, 1)[n] << 5, 8, src=n)
    for n, name in enumerate(("round", "roundnx")):
        table[name] = row("FCVTFlt", 3, typ << 7 | typ << 5 | (2 + n) << 3, 8, src=4 + n)
    if fmt == "d":
        table["mod"] = row("FCVTFlt", 3, 2 << 7 | 3 << 5 | 18, 24, 1, 8)
    return table


def closure(rtl, roots):
    seen = set()

    def visit(name):
        if name in seen:
            return
        seen.add(name)
        body = (rtl / (name + ".sv")).read_text()
        for child in re.findall(r"^  (\w+) \w+ \(", body, re.MULTILINE):
            if (rtl / (child + ".sv")).exists():
                yield from visit(child)
        yield body

    return "\n".join(part for root in roots for part in visit(root))


def reference(rtl, unit, delay, opcode, inst):
    roots = ["FMulFlt", "FAluFlt"] if unit == "FMA" else [unit]
    code = []
    for root in roots:
        _, ins, outs = ifu_swap.interface((rtl / (root + ".sv")).read_text(), root)
        pins = {name: "'0" for name in ins}
        pins.update(clock="clock", reset="reset")
        if root == "I2F":
            pins.update(
                io_in_valid="start",
                io_in_bits_data_imm="a",
                io_out_ready="1'b1",
                io_out_valid="done",
                io_in_bits_data_src_0="a",
                io_in_bits_ctrl_fuOpType=str(opcode),
                io_in_bits_validPipe_2="1'b1",
                io_out_bits_res_data="data",
                io_out_bits_res_fflags="flags",
            )
        else:
            pins.update(in_ex_0_valid="start", in_ex_0_bits_ctrl_opcode=str(opcode), in_ex_0_bits_data_src_0="a")
            if "in_ex_0_bits_ctrl_frm" in ins:
                pins["in_ex_0_bits_ctrl_frm"] = str((inst >> 12) & 7) if root == "FCVTFlt" else "0"
            if "in_ex_0_bits_data_src_1" in ins:
                pins["in_ex_0_bits_data_src_1"] = "b"
            if root == "FDivSqrtFlt":
                pins.update(in_busyTableEmpty="1'b1", out_ex_0_valid="done")
            else:
                latency = 1 if unit == "FMA" and root == "FAluFlt" else delay
                pins["in_ex_0_bits_ctrl_latency"] = str(latency)
                # FltExu carries valid and latency along the fixed stages.
                for i in range(1, latency + 1):
                    if f"in_ex_{i}_valid" in ins:
                        pins[f"in_ex_{i}_valid"] = f"age == {i}"
                        pins[f"in_ex_{i}_bits_ctrl_latency"] = str(latency)
            if root == "FMulFlt":
                pins.update(in_ex_0_bits_data_src_2="c", in_ex_1_bits_ctrl_opcode=str(opcode))
            if unit == "FMA" and root == "FMulFlt":
                pins["out_FmulToFadd_valid"] = "partial"
                code.append("wire partial; reg q_partial; always @(posedge clock) q_partial <= partial;")
                for key, pin in outs.items():
                    if key.startswith("out_FmulToFadd_bits_"):
                        signal = key[4:]
                        code.append(f"wire [{pin.width - 1}:0] {signal}; reg [{pin.width - 1}:0] q_{signal};")
                        code.append(f"always @(posedge clock) q_{signal} <= {signal};")
                        pins[key] = signal
            else:
                stage = delay
                if unit == "FMA":
                    stage = 1
                    pins.update(
                        in_ex_0_valid="q_partial",
                        in_ex_1_valid="age == 3",
                        in_ex_0_bits_data_src_0="q_FmulToFadd_bits_fpA",
                        in_ex_0_bits_data_src_1="q_FmulToFadd_bits_src2",
                        in_ex_0_bits_ctrl_latency="1",
                    )
                    for key in ins:
                        if key.startswith("in_FmulToFadd_bits_"):
                            pins[key] = "q_" + key[3:]
                if stage:
                    pins[f"out_ex_{stage}_valid"] = "done"
                prefix = f"out_ex_{stage}_bits_data_"
                pins[prefix + "fflags"] = "flags"
                pins[
                    prefix + ("int" if root == "FCMPFlt" or inst >> 27 in (24, 28) and root == "FCVTFlt" else "fp")
                ] = "data"
        if pins.keys() - ins.keys() - outs.keys():
            raise ValueError(pins.keys() - ins.keys() - outs.keys())
        code.append(f"{root} dut_{root}(" + ",\n".join(f".{k}({v})" for k, v in pins.items()) + ");")
    return closure(rtl, roots), "\n".join(code)


# One transaction after reset. Sample valid every cycle and both result fields
# only on completion. A divider must also match the visible completion cycle.
HEADER = """module Check(input clock, input reset, input [63:0] a,b,c, output [69:0] observed);
reg [4:0] age;
always @(posedge clock) if (reset) age <= 0; else if (age != 31) age <= age + 1;
wire start = !reset && age == 0;
wire [63:0] data;
wire [4:0] flags;
wire done;
assign observed = !reset && done ? {1'b1,flags,data} : 70'b0;
"""


def implementation(work, inst, unit, lhd):
    features = {
        "divider": unit == "FDivSqrtFlt",
        "convert": unit in ("FCVTFlt", "FCMPFlt"),
        "arithmetic": unit != "I2F",
        "fromInt": unit == "I2F",
    }
    params = ",".join(f"{k}={str(v).lower()}" for k, v in features.items())
    src = work / "Op.prp"
    literal = " | (a#[0..+5] << 15)" if inst >> 27 == 30 and (inst >> 20) & 31 else ""
    src.write_text(f"""const fp = import("../xs/backend/pyrope2/Floating")
const timing = import("../xs/backend/pyrope2/FpTiming")
const cfg = import("../xs/common/pyrope2/XSConfig")
pub mod Op(a:U64,b:U64,c:U64) -> (data:U64@[0],flags:U5@[0],cycles:U5@[0]) {{
  const inst:U32 = {inst:#x}{literal}
  const r = fp.execute<C=cfg.standard,{params}>(inst,a,b,c,x=a,frm=0)
  const t = timing.decode(inst)
  data = r.data
  flags = r.flags
  cycles = if t.slow {{ timing.divide(a,b,inst) }} else {{ t.delay }}
}}
""")
    out = work / "Op.v"
    subprocess.run(
        [
            lhd,
            "compile",
            src,
            "--top",
            "Op.Op",
            "--emit",
            out,
            "--workdir",
            work / "compile",
            "--diag-fmt",
            "pretty",
        ],
        check=True,
    )
    return (
        out.read_text(),
        """wire [4:0] cycles,nflags;
wire [63:0] ndata;
Op op(.a(a),.b(b),.c(c),.data(ndata),.flags(nflags),.cycles(cycles));
reg [68:0] result;
reg [4:0] target;
always @(posedge clock) if (start) begin
  result <= {nflags,ndata};
  target <= cycles;
end
assign {flags,data} = result;
assign done = age != 0 && age == target;
""",
    )


def simulate(work, unit, fmt, family, trials):
    width = {"h": 16, "s": 32, "d": 64}[family[-1] if family.startswith("cvt") else fmt]
    mask = 0 if unit == "I2F" else (1 << 64) - (1 << width)
    one = {16: 0x3C00, 32: 0x3F800000, 64: 0x3FF0000000000000}[width]
    body = "".join(
        (work / (side + ".sv")).read_text().replace("module Check(", "module " + side.title() + "(")
        for side in ("ref", "impl")
    )
    body += f"""
module Bench;
bit clock,reset;
bit [63:0] a,b,c;
wire [69:0] r,p;
Ref gold(clock,reset,a,b,c,r);
Impl gate(clock,reset,a,b,c,p);
task tick;
  #1; clock=1; #1; clock=0; #1;
endtask
function [63:0] sample(input int n);
  case (n)
    0: sample=0;
    1: sample=1;
    2: sample=64'h{one:x};
    3: sample=64'h{one + 1:x};
    4: sample=64'h{(one * 2 + (1 << ({16: 10, 32: 23, 64: 52}[width]))):x};
    5: sample=64'h{1 << (width - 1):x};
    6: sample=-1;
    default: sample={{$urandom,$urandom}};
  endcase
  if (n < 7 || n%13 != 0) sample |= 64'h{mask:x};
endfunction
initial begin
  for(int i=0;i<{trials};i++) begin
    int seen;
    seen=0;
    a=sample(i<49 ? i%7 : i);
    b=sample(i<49 ? i/7 : i+1);
    c=sample(i+2);
    reset=1; repeat(3) tick(); reset=0;
    repeat(17) begin
      tick();
      if (r!==p) begin
        $display("Mismatch %d %h %h %h got %h expected %h",gold.age,a,b,c,p,r);
        $finish;
      end
      seen+=r[69];
    end
    if(seen!=1) $fatal;
  end
  $display("PASS");
  $finish;
end
endmodule
"""
    (work / "bench.sv").write_text(body)
    with (work / "build.log").open("w") as out:
        subprocess.run(
            ["verilator", "--binary", "--timing", "-Wno-fatal", "--top-module", "Bench", "bench.sv"],
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=work,
            check=True,
        )
    out = subprocess.check_output([work / "obj_dir/VBench"], cwd=work, text=True)
    (work / "simulation.log").write_text(out)
    return "PASS" in out and "Mismatch" not in out


def run(args, name):
    work = args.work / name
    work.mkdir()
    family, fmt = name.split(".")
    unit, delay, code, inst = cases(fmt)[family]
    ref, stock = reference(args.rtl, unit, delay, code, inst)
    impl, port = implementation(work, inst, unit, args.lhd)
    if args.mutate:
        port = port.replace("nflags,ndata", "nflags,ndata ^ 64'd1")
    for side, body, logic in (("ref", ref, stock), ("impl", impl, port)):
        (work / (side + ".sv")).write_text(
            chr(96) + "define SYNTHESIS\n" + body + "\n" + HEADER + logic + "\nendmodule\n"
        )
    if getattr(args, "prepare_only", False):
        return work / "ref.sv", "Check", work / "impl.sv", "Check"
    if args.sim:
        passed = simulate(work, unit, fmt, family, args.sim)
        print(name, passed, flush=True)
        return passed, (name, "sim-pass" if passed else "sim-fail", "", unit)
    bound = delay + 3 if delay else 18
    result = work / "result.json"
    cmd = [
        args.lhd,
        "lec",
        "--ref",
        work / "ref.sv",
        "--impl",
        work / "impl.sv",
        "--ref-top",
        "Check",
        "--impl-top",
        "Check",
        "--workdir",
        work / "lec",
        "--result-json",
        result,
        "--set",
        "formal.effort=proof",
        "--set",
        "formal.engine=bmc",
        "--set",
        f"formal.bound={bound}",
        "--set",
        "formal.solver=cvc5",
        "--set",
        f"formal.work_budget={args.budget}",
    ]
    with (work / "log").open("w") as out:
        proc = subprocess.run(cmd, check=False, stdout=out, stderr=subprocess.STDOUT)
    ok, row = check_lec.assess(name, result, bound, proc.returncode)
    return ok, (*row, unit)


def check_regfile(args):
    """Compare the inferred array against the generated FpRegFile interface."""
    text = (args.rtl / "FpRegFile.sv").read_text()
    ports = re.findall(r"(input|output)\s+\[(\d+):0\]\s+io_(read|write)Ports_(\d+)_(addr|data)", text)
    rows = re.findall(r"output\s+\[(\d+):0\]\s+io_debug_all_rdata_(\d+)", text)
    depth = len(rows)
    if not depth or {int(i) for _, i in rows} != set(range(depth)):
        raise ValueError("Cannot identify all physical rows in FpRegFile")
    width = int(rows[0][0]) + 1
    expected = {"depth": depth, "width": width, "banks": 1}
    for side in ("read", "write"):
        addresses = {
            int(i)
            for direction, hi, kind, i, field in ports
            if kind == side and field == "addr" and direction == "input" and int(hi) + 1 == (depth - 1).bit_length()
        }
        data = {
            int(i)
            for direction, hi, kind, i, field in ports
            if kind == side
            and field == "data"
            and (direction == "input") == (side == "write")
            and int(hi) + 1 == width
        }
        if not addresses or addresses != data:
            raise ValueError(f"Unexpected {side} pins")
        expected[side + "s"] = len(addresses)
    result = subprocess.check_output(
        [
            args.lhd,
            "tool",
            "memory",
            XS / "backend/pyrope2/FpBackend.prp",
            "--top",
            "FpBackend.FpBackend",
            "--workdir",
            args.work / "memory",
            "--diag-fmt",
            "json",
            "--max",
            "0",
        ],
        text=True,
    )
    records = (json.loads(line) for line in result.splitlines())
    (regfile,) = (
        record
        for record in records
        if record.get("name") == "file" and record.get("module") == "FpBackend.FpBackend"
    )
    if any(regfile[key] != n for key, n in expected.items()):
        raise ValueError(f"Expected {expected}, got {[(k, regfile[k]) for k in expected]}")
    if not all(p["address"]["registered"] for p in regfile["ports"] if p["kind"] == "r"):
        raise ValueError("Expected registered FP read addresses")
    print("FpRegFile", expected, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--rtl", type=Path, required=True)
    p.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check-rf", action="store_true", help="Also compare the default physical FP register file")
    p.add_argument("--mutate", action="store_true", help="Invert a result bit as a negative control")
    p.add_argument("--sim", type=int, default=0, help="Run N differential transactions per case instead of LEC")
    p.add_argument("--budget", type=int, default=25)
    p.add_argument("cases", nargs="*")
    args = p.parse_intermixed_args()
    tests = args.cases or [f"{op}.{fmt}" for fmt in "hsd" for op in cases(fmt)]
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    if args.check_rf:
        check_regfile(args)
    for directory in ("xs/backend/pyrope2", "xs/common/pyrope2", "chipyard/pyrope2"):
        shutil.copytree(XS.parent / directory, args.work / directory, dirs_exist_ok=True)
    with (args.work / "summary.csv").open("w") as out, ThreadPoolExecutor(args.jobs) as pool:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["op", "verdict", "cycles", "unit"])
        valid = True
        for ok, row in pool.map(lambda name: run(args, name), tests):
            writer.writerow(row)
            valid &= ok
            out.flush()
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
