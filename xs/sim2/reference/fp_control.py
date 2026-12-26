"""Compare the FP scheduler and writeback logic against split DefaultConfig RTL."""

import argparse
import csv
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import check_lec
import fp_lec
import ifu_swap

XS = Path(__file__).resolve().parents[2]


def arbitration():
    return (
        "request:U2",
        "ready:U2@[],valid:U1@[]",
        """
  const q=f.Arbiter(clock,reset,request)
  ready=q.ready
  valid=q.valid
""",
        {
            "io_in_0_valid": "request[0]",
            "io_in_1_valid": "request[1]",
            "io_in_0_ready": "ready[0]",
            "io_in_1_ready": "ready[1]",
            "io_out_valid": "valid",
        },
        "",
    )


def busy_table():
    pins = {}
    for i in range(4):
        pins[f"in_fromIssueQueue_{i}_valid"] = f"issue[{i}]"
        pins[f"in_fromIssueQueue_{i}_bits"] = f"slots[{i * 4}+:4]"
        pins[f"out_fuBusyTable_{i}"] = f"busy[{12 * i}+:12]"
        if i in (1, 2):
            pins[f"in_fromIssueQueueNonFixedLatFu_{i}"] = f"start[{i - 1}]"
            pins[f"in_fromNonFixedLatFu_{i}_valid"] = f"resolved[{i - 1}]"
            pins[f"in_fromNonFixedLatFu_{i}_bits"] = f"delays[{(i - 1) * 5}+:5]"
            pins[f"out_ctrlBlock_{i}_normalFuBlock"] = f"block[{i - 1}]"
            pins[f"out_ctrlBlock_{i}_nonFixedLatFuBlock"] = f"blockDiv[{i - 1}]"
    return (
        "issue:U4,slots:U16,start:U2,resolved:U2,delays:U10",
        "busy:U48@[],block:U2@[],blockDiv:U2@[]",
        """
  for i in 0..<4 {
    comptime const div=i==1 or i==2
    comptime const j=(i+1)%2
    const q=f.Reservations<divider=div>(clock,reset,clear=0,advance=1,issue=issue#[i],slot=slots#[4*i..+4],
      start=start#[j],resolved=resolved#[j],delay=delays#[5*j..+5])
    busy#[12*i..+12]=q.busy
    if div {
      block#[j]=q.block
      blockDiv#[j]=q.blockDiv
    }
  }
""",
        pins,
        "",
    )


def bypass():
    pins = {}
    for i in range(3):
        pins[f"in_bypassCtrl_fpRen_{i}"] = f"read[{i}]"
        pins[f"in_bypassCtrl_bypassSource_{i}_idx"] = f"idx[{4 * i}+:4]"
        pins[f"in_bypassCtrl_bypassDelay_{i}"] = f"delay[{2 * i}+:2]"
        pins[f"in_fpRdData_{i}"] = f"words[{64 * i}+:64]"
        pins[f"out_src_{i}"] = f"result[{64 * i}+:64]"
    for i in range(7):
        pins[f"in_fpWb0Next_{i}"] = f"now[{64 * i}+:64]"
        pins[f"in_fpWb0_{i}"] = f"prior[{64 * i}+:64]"
    return (
        "read:U3,idx:U12,delay:U6,words:U192,now:U448,prior:U448",
        "result:U192@[0]",
        """
  for i in 0..<3 {
    result#[64*i..+64]=f.source<P=7>(read=read#[i],index=idx#[4*i..+4],delay=delay#[2*i..+2],
      value=words#[64*i..+64],now,prior)
  }
""",
        pins,
        "",
    )


def writeback():
    pins = {}
    logic = []
    sources = ["1_0", "1_1", "1_2", "1_3", "0_6", "0_7", "0_8", "0_2", "2_0"]
    for i, k in enumerate(sources):
        base = f"in_fromExus_{k}_0_"
        pins[base + "wen"] = f"enable[{i}]"
        pins[base + "pdest"] = f"tags[{8 * i}+:8]"
        pins[base + "data"] = f"data[{64 * i}+:64]"
    for i in range(7):
        pins[f"out_wb0Next_{i}_data"] = f"now[{64 * i}+:64]"
        pins[f"out_wb0_{i}_wen"] = f"wen[{i}]"
        pins[f"out_wb0_{i}_pdest"] = f"dst{i}"
        pins[f"out_wb0_{i}_data"] = f"value{i}"
        logic.append(f"""wire [7:0] dst{i}; wire [63:0] value{i};
assign prior[{64 * i}+:64]=wen[{i}] ? value{i} : 0;
assign address[{8 * i}+:8]=wen[{i}] ? dst{i} : 0;""")
    # Only sample the unreset payload flops while their write enable is high.
    return (
        "enable:U9,tags:U72,data:U576",
        "wen:U7@[],address:U56@[],now:U448@[],prior:U448@[]",
        """
  const q=f.Writeback<P=7,T=8>(clock,reset,enable,tags,data)
  now=q.now
  wen=q.wen
  for i in 0..<7 {
    prior#[64*i..+64]=if q.wen#[i]!=0 {q.prior#[64*i..+64]} else {0}
    address#[8*i..+8]=if q.wen#[i]!=0 {q.address#[8*i..+8]} else {0}
  }
""",
        pins,
        "\n".join(logic),
    )


def scheduler():
    # Two symbolic arrivals per cycle. With a bound of nine the 20-entry
    # queue cannot overflow. Two independent physical tags can wake on any cycle.
    pins = {
        "in_fromWbFuBusyTable_fpWbFuBusyTableRead_0": "reserved",
        "in_resps_ex0_0_success": "1'b1",
        "out_canAccept": "available",
        "out_validNum": "used",
        "out_toWbFuBusyTable_fpWbFuBusyTableIn_fromIssueQueue_0_valid": "book",
        "out_toWbFuBusyTable_fpWbFuBusyTableIn_fromIssueQueue_0_bits": "slot",
        "out_deq_0_valid": "valid",
        "out_deq_0_bits_pdest": "selected",
        "out_deq_0_bits_latency": "latency",
        "in_wakeup_fpWbM2Vec_0_wen": "wake[0]",
        "in_wakeup_fpWbM2Vec_1_wen": "wake[1]",
        "in_wakeup_fpWbM2Vec_1_pdest": "2",
        "in_wakeup_fpWbM2Vec_0_pdest": "1",
    }
    for i in range(2):
        prefix = f"in_enq_{i}_bits_"
        pins[f"in_enq_{i}_valid"] = f"enq[{i}]"
        for key, v in {
            "fuType": f"mul[{i}] ? 4096 : 2048",
            "opcode": f"mul[{i}] ? 262 : 6",
            "fpWen": "1",
            "latency": f"mul[{i}] ? 2 : 1",
            "psrc_0": f"dep[{i}]",
            "psrc_1": f"dep[{i + 2}] ? 2 : 0",
            "pdest": f"seq+{i}",
            "robIdx_value": f"seq+{i}",
            "srcState_0": f"~dep[{i}] | awake[0] | wake[0]",
            "srcState_1": f"~dep[{i + 2}] | awake[1] | wake[1]",
            "srcState_2": "1",
            "srcType_0": "2",
            "srcType_1": "2",
        }.items():
            pins[prefix + key] = v
    extra = """reg [7:0] seq; reg [1:0] awake;
wire [7:0] selected;
wire [2:0] latency;
always @(posedge clock) begin
  seq <= reset ? 8'd4 : seq+2;
  awake <= reset ? 0 : awake | wake;
end
assign dst=valid ? selected : 0;
assign delay=valid ? latency : 0;
"""
    return (
        "enq:U2,mul:U2,dep:U4,wake:U2,reserved:U12",
        "valid:U1@[],dst:U8@[],delay:U3@[],available:U1@[],used:U5@[],book:U1@[],slot:U4@[]",
        """
  const config=cfg.standard
  reg seq:U8:[reset_pin=reset]=4
  reg awake:U2:[reset_pin=reset]=0
  mut pair:[2]lane.Packet<config> = nil
  for i in 0..<2 {
    const id=(seq+i)#[0..+8]
    const x:U32=if mul#[i]!=0 {0x12208053} else {0x02208053}
    pair[i]=(valid=enq#[i],op=(inst=x,slot=id#[0..<config.opBits],d=id#[0..<config.fpBits],dst=0,a=dep#[i],b=dep#[i+2]<<1,c=0,ticket=0))
  }
  const q=lane.Queue<C=config>(clock,reset,accept=1,head=0,flush=0,enq=pair,retired=0,late=0,sampled=0,
    busy=((awake|wake)^3)<<1,reserved,block=0,blockDiv=0)
  const t=timing.decode(inst=q.pick.op.inst)
  valid=q.pick.valid
  used=q.used
  available=U1(q.room==2)
  book=valid
  slot=if valid!=0 {t.delay+3} else {0}
  dst=if valid!=0 {q.pick.op.d} else {0}
  delay=if valid!=0 {t.delay} else {0}
  seq=(seq+2)#[0..+8]
  awake|=wake
""",
        pins,
        extra,
    )


CASES = {
    **{
        name: (scheduler, 5)
        for name in (
            "IssueQueueFaluFmul",
            "IssueQueueFaluFmulFcvtFcmp",
            "IssueQueueFaluFmulFdiv",
            "IssueQueueFaluFmulFdiv_1",
        )
    },
    "WBArbiter_3": (arbitration, 16),
    "FltBypassNetwork": (bypass, 0),
    "FltWbDataPath": (writeback, 6),
    "WbFuBusyTable_6": (busy_table, 16),
}


def declarations(fields, direction):
    for field in fields.split(","):
        name, size = field.split(":U")
        yield f"{direction} [{int(size.split('@')[0]) - 1}:0] {name}"


def simulate(args, work, name, ref, impl):
    """Exercise the same symbolic boundary with concrete independent bursts."""
    output = work / "Check.v"
    subprocess.run(
        [
            args.lhd,
            "compile",
            impl,
            "--top",
            "Check.Check",
            "--emit",
            output,
            "--workdir",
            work / "compile",
            "--diag-fmt",
            "pretty",
        ],
        check=True,
    )
    text = ref.read_text().replace("module Check(", "module Gold(") + "\n" + output.read_text()
    text += """
module Bench;
bit clock,reset;
bit [1:0] enq,mul,wake;
bit [3:0] dep;
bit [11:0] reserved;
wire [7:0] dst,expected;
wire [2:0] delay,lat;
wire valid,fire,available,ready,book,wb;
wire [4:0] used,count;
wire [3:0] slot,timeSlot;
Gold refq(.*,.available(ready),.used(count),.book(wb),.slot(timeSlot),.dst(expected),.valid(fire),.delay(lat));
Check dut(.*);
task tick;
  #1; clock=1; #1; clock=0; #1;
endtask
int checks=0,offered=0;
always @(posedge clock) if (!reset) begin
  checks<=checks+valid;
  offered<=offered+$countones(enq);
end
initial begin
  for(int n=0;n<=TRIALS;n++) begin
    reset=1; enq=0; wake=0; tick(); tick(); reset=0;
    for (int cycle=0;cycle<(n==TRIALS ? 64 : 32);cycle++) begin
      enq=cycle<8 ? $urandom : 0;
      mul=$urandom;
      dep=$urandom;
      wake[0]=cycle==(n%13);
      wake[1]=cycle==((n/13)%13);
      reserved=cycle<14 ? $urandom : 0;
      if (n==TRIALS) begin
        // Fill all 20 slots, then keep offering pairs as EX0 releases them.
        enq=(cycle<32 && ready) ? 3 : 0;
        reserved=cycle<12 ? '1 : 0;
        dep=0;
        if (cycle==10 && (used!=20 || available)) $fatal(1,"queue did not fill");
      end
      #1;

      if ({available,used,book,slot}!=={ready,count,wb,timeSlot}) begin
        $display("MISMATCH n=%d cycle=%d got=%d %d %d %d expected=%d %d %d %d",
                 n,cycle,available,used,book,slot,ready,count,wb,timeSlot);
        $finish;
      end
      if ({valid,dst,delay}!=={fire,expected,lat}) begin
        $display("MISMATCH n=%d cycle=%d enq=%h mul=%h dep=%h wake=%d reserved=%h got=%d %d %d expected=%d %d %d",
                 n,cycle,enq,mul,dep,wake,reserved,valid,dst,delay,fire,expected,lat);
        $finish;
      end

      tick();
    end
  end
  if (!checks || checks!=offered) $fatal(1,"accepted %d but issued %d",offered,checks);
  $display("PASS %d issued",checks);
  $finish;
end
endmodule
""".replace("TRIALS", str(args.sim))
    (work / "sim.sv").write_text(text)
    with (work / "build.log").open("w") as out:
        subprocess.run(
            [
                "verilator",
                "--binary",
                "-I" + str(Path(os.environ.get("LIVEHD", XS.parent.parent / "livehd")) / "tech/rtl"),
                "-j",
                "4",
                "--timing",
                "-Wno-fatal",
                "--top-module",
                "Bench",
                "sim.sv",
            ],
            stdout=out,
            stderr=subprocess.STDOUT,
            cwd=work,
            check=True,
        )
    with (work / "sim.log").open("w") as log:
        proc = subprocess.run(
            [work / "obj_dir/VBench"], cwd=work, stdout=log, stderr=subprocess.STDOUT, check=False
        )
    output = (work / "sim.log").read_text()
    ok = proc.returncode == 0 and "PASS" in output and "MISMATCH" not in output
    print(name, output.partition("\n")[0], flush=True)
    return ok, (name, "matched" if ok else "mismatch", args.sim * 32 + 64 if ok else "")


def run(args, name):
    work = args.work / name
    work.mkdir()
    generate, depth = CASES[name]
    inputs, outputs, body, pins, extra = generate()
    if args.small:
        body = body.replace("cfg.standard", "cfg.small")
    if args.mutate:
        body = body.replace("ready=q.ready", "ready=if request==3 {1} else {q.ready}")
    ports = [*declarations(inputs, "input"), *declarations(outputs, "output")]
    clock = ""
    if depth:
        ports += ["input clock", "input reset"]
        clock = "clock:Clock,reset:Reset,"
        pins.update(clock="clock", reset="reset")
    sv = fp_lec.closure(args.rtl, [name])
    _, ins, outs = ifu_swap.interface((args.rtl / (name + ".sv")).read_text(), name)
    unknown = pins.keys() - ins.keys() - outs.keys()
    if unknown:
        raise ValueError(unknown)
    for key in ins:
        pins.setdefault(key, "'0")
    bindings = ",\n".join(f".{k}({v})" for k, v in pins.items())
    sv += "\nmodule Check(" + ",".join(ports) + ");\n" + extra + f"\n{name} dut({bindings});\nendmodule\n"
    ref = work / "reference.sv"
    ref.write_text(chr(96) + "define SYNTHESIS\n" + sv)
    impl = work / "Check.prp"
    impl.write_text(
        'const f=import("../xs/backend/pyrope2/FpPorts")\nconst lane=import("../xs/backend/pyrope2/FpLane")\nconst timing=import("../xs/backend/pyrope2/FpTiming")\nconst cfg=import("../xs/common/pyrope2/XSConfig")\n'
        + f"pub mod Check({clock}{inputs})->({outputs}) {{\n{body}\n}}\n"
    )
    if getattr(args, "prepare_only", False):
        return ref, "Check", impl, "Check.Check"
    if args.sim:
        return simulate(args, work, name, ref, impl)
    if args.depth and generate is scheduler:
        depth = args.depth
    result = work / "result.json"
    cmd = [
        args.lhd,
        "lec",
        "--ref",
        ref,
        "--ref-top",
        "Check",
        "--impl",
        impl,
        "--impl-top",
        "Check.Check",
        "--workdir",
        work / "build",
        "--result-json",
        result,
        "--set",
        "formal.effort=proof",
        "--set",
        "formal.solver=cvc5",
        "--set",
        f"formal.work_budget={args.budget}",
    ]
    if depth:
        cmd += ["--set", "formal.engine=bmc", "--set", f"formal.bound={depth}"]
    with (work / "log").open("w") as log:
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=False)
    return check_lec.assess(name, result, depth or None, proc.returncode)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("names", nargs="*")
    p.add_argument("--rtl", type=Path, required=True)
    p.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    p.add_argument("--sim", type=int, default=0, help="Verilator bursts per issue queue instead of LEC")
    p.add_argument("--depth", type=int, choices=range(3, 10), help="Override scheduler BMC depth")
    p.add_argument("--budget", type=int, default=45)
    p.add_argument("--small", action="store_true", help="Use six Pyrope entries against stock RTL for three cycles")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--mutate", action="store_true", help="Negative control with fixed FEX0 priority")
    args = p.parse_intermixed_args()
    if args.small:
        args.names = args.names or [k for k, v in CASES.items() if v[0] is scheduler]
        if args.sim or args.depth not in (None, 3) or any(CASES[k][0] is not scheduler for k in args.names):
            p.error("--small is a three-cycle issue queue LEC only")
        args.depth = 3
    if args.mutate:
        args.names = args.names or ["WBArbiter_3"]
        if args.names != ["WBArbiter_3"]:
            p.error("--mutate only supports WBArbiter_3")
    if args.sim:
        args.names = args.names or [k for k, v in CASES.items() if v[0] is scheduler]
        if any(CASES[k][0] is not scheduler for k in args.names):
            p.error("--sim supports the issue queues")
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    for path in ("xs/backend/pyrope2", "xs/common/pyrope2", "chipyard/pyrope2"):
        shutil.copytree(XS.parent / path, args.work / path, dirs_exist_ok=True)
    with (args.work / "summary.csv").open("w") as out, ThreadPoolExecutor(args.jobs) as pool:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["module", "verdict", "cycles"])
        valid = True
        for ok, row in pool.map(lambda name: run(args, name), args.names or CASES):
            writer.writerow(row)
            out.flush()
            valid &= ok
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
