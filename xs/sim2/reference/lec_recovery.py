"""Check the cache probe, load and recovery datapaths against XiangShan."""
import shutil

import forward_pair

from lec_blocks import BACK, CACHE, HERE, XS, adapt, specialize

STOCK = ["AgeDetector_36", "SourceB", "SourceB2", "ProbeBurst", "LoadUnitDataPath"]
REDUCED = ["SnapshotPair", "RatRecovery", "ReplayAge3x1", "ReplayAge4x2", "ProbeArb",
           "RenameTable1", "RenameTable2", "StdFreeList1", "StdFreeList2"]


def prepare(case, rtl, work, instantiate):
    def read(name):
        return (rtl / (name + ".sv")).read_text() + "\n"

    burst = case == "ProbeBurst"
    if burst:
        case = "SourceB2"
    recovery = case == "RatRecovery"
    if recovery:
        case = "RenameTable1"
    text = read({"SourceB2": "SourceB", "SnapshotPair": "StdFreeList1"}.get(case, case))
    pins = dict(clock="clock", reset="reset")
    module = case
    bound = 10
    if case == "LoadUnitDataPath":
        # The shift output has no valid pin. Compare the response only on
        # cycles selected by the two registered metadata-valid stages.
        impl = HERE / "ForwardCheck.prp"
        ref = work / "ref.sv"
        ref.write_text("`define SYNTHESIS\n" + text + """module Ref(input clock, reset, meta, input [3:0] offset,
  input [127:0] cache, sq, buffered, input [15:0] newest, effective, output [127:0] data);
  wire [127:0] expected;
  reg s2, s3;
  always @(posedge clock) begin
    s2 <= !reset && meta;
    s3 <= !reset && s2;
  end
  assign data = s3 ? expected : 128'b0;
""" + forward_pair.instance() + "\nendmodule\n")
        return ref, impl, "ForwardCheck.ForwardCheck", 6
    if case == "AgeDetector_36" or case.startswith("ReplayAge"):
        module = "AgeDetector_36" if case == "AgeDetector_36" else "AgeDetector"
        n, e = (12, 3) if case == "AgeDetector_36" else map(int, case.removeprefix("ReplayAge").split("x"))
        src = (XS / "mem/pyrope2/ReplayAge.prp").read_text()
        impl = work / "ReplayAge.prp"
        if src.count("<N=12, E=3>") != 1:
            raise ValueError("Review ReplayAge parameters")
        impl.write_text(src.replace("<N=12, E=3>", f"<N={n}, E={e}>"))
        top = "ReplayAge.ReplayAge"
        pins.update(deq="io_deq", ready="io_ready", oldest="io_out", enq=[f"io_enq_{i}" for i in range(e)])
        ports, pins = adapt(text, module, pins)
        bound = 6 if n == 12 else 10
    elif case == "SnapshotPair":
        impl = specialize(work, HERE / "SnapshotCheck.prp", BACK / "Snapshot.prp", snapshots=2)
        top = "SnapshotCheck.SnapshotCheck"
        module = "SnapshotGenerator"
        ports = """module Ref(input clock, reset, redirect, enq, deq, sel,
  input [1:0] flush, input [3:0] data, output [3:0] saved);
  wire [3:0] a, b;
  assign saved = sel ? b : a;
"""
        pins.update(io_redirect="redirect", io_enq="enq", io_deq="deq",
                    io_enqData_flag="data[3]", io_enqData_value="data[2:0]")
        for i, slot in enumerate(("a", "b")):
            pins[f"io_flushVec_{i}"] = f"flush[{i}]"
            pins[f"io_snapshots_{i}_flag"] = slot + "[3]"
            pins[f"io_snapshots_{i}_value"] = slot + "[2:0]"
    elif case == "ProbeArb":
        impl = CACHE / "SourceB.prp"
        top = "SourceB.ProbeArb"
        module = "TwoLevelRRArbiter"
        ports = "module Ref(input clock, reset, ready, input [3:0] pending, output [3:0] win);\n"
        pins.update(io_out_ready="ready", io_chosenOH="win")
        for i in range(4):
            pins[f"io_in_{i}_valid"] = f"pending[{i}]"
            pins[f"io_in_{i}_bits"] = f"2'd{i}"
    elif case == "SourceB2":
        # Two active GrantAck slots, two sets and two tags. Other grant
        # ports are tied idle on the reference. Check the entire response.
        module = "SourceB"
        text += read("TwoLevelRRArbiter_21") + read("FastArbiter_45")
        deps = [CACHE / (unit + ".prp") for unit in ("SourceB", "L2DirectoryPipe", "DataECC", "RRIP")]
        impl = specialize(work, HERE / "ProbeCheck.prp", *deps, l2Misses=2)
        top = "ProbeCheck.ProbeCheck"
        ports = """module Ref(input clock, reset, ready, valid, addr, tag,
  input [1:0] busy, sets, tags, color, paramIn, input [2:0] op, output accept, issue,
  output [47:0] address, output [255:0] data, output [2:0] opcode, output [1:0] param);
"""
        pins.update(io_sourceB_ready="ready", io_task_valid="valid", io_task_ready="accept",
                    io_sourceB_valid="issue", io_task_bits_set="{9'b0,addr}", io_task_bits_tag="{29'b0,tag}",
                    io_task_bits_opcode="op", io_task_bits_param="paramIn", io_task_bits_alias="color")
        for key in ("address", "opcode", "param", "data"):
            pins["io_sourceB_bits_" + key] = key
        for i in range(16):
            for field, bus, bits in (("valid", "busy", 1), ("set", "sets", 10), ("tag", "tags", 30)):
                signal = f"{bus}[{i}]" if i < 2 else "1'b0"
                if bits > 1:
                    signal = "{" + f"{bits-1}'b0," + signal + "}"
                pins[f"io_grantStatus_{i}_{field}"] = signal
        if burst:
            impl = impl.with_name("ProbeBurst.prp")
            shutil.copyfile(HERE / impl.name, impl)
            top = "ProbeBurst.ProbeBurst"
            text += ports.replace("module Ref(", "module Probe(") + instantiate(module, pins) + "endmodule\n"
            ports = """module Ref(input clock, reset, ready, input [1:0] color, output accept, issue,
  output [47:0] address, output [255:0] data, output [2:0] opcode, output [1:0] param);
  reg [3:0] phase;
  always @(posedge clock) phase <= reset ? 0 : phase + 1;
"""
            module = "Probe"
            pins = {k: k for k in ("clock", "reset", "ready", "color", "accept", "issue", "address", "data", "opcode", "param")}
            pins.update(valid="!reset && phase<4", addr="phase[0]", tag="1'b0", op="phase[2:0]",
                        paramIn="phase[1:0]", busy="phase<4 ? 2'd3 : phase<6 ? 2'd2 : 2'd0", sets="2'd2", tags="2'd0")
    elif case == "SourceB":
        impl = HERE / "ProbeCheck.prp"
        top = "ProbeCheck.ProbeCheck"
        text += read("TwoLevelRRArbiter_21") + read("FastArbiter_45")
        pins.update(ready="io_sourceB_ready", valid="io_task_valid", accept="io_task_ready", issue="io_sourceB_valid")
        for key, field in [("tag", "tag"), ("addr", "set"), ("op", "opcode"), ("paramIn", "param"), ("color", "alias")]:
            pins[key] = "io_task_bits_" + field
        for key in ("address", "opcode", "param", "data"):
            pins[key] = "io_sourceB_bits_" + key
        for key, field in [("busy", "valid"), ("tags", "tag"), ("sets", "set")]:
            pins[key] = [f"io_grantStatus_{i}_{field}" for i in range(16)]
        ports, pins = adapt(text, module, pins)
    elif case.startswith(("RenameTable", "StdFreeList")):
        width = int(case[-1])
        module = case[:-1]
        rat = module == "RenameTable"
        wrapper = "RatCheck" if rat else "FreeCheck"
        top = wrapper + "." + wrapper
        impl = specialize(work, HERE / (wrapper + ".prp"), BACK / (module + ".prp"), BACK / "Snapshot.prp",
                          renameWidth=width, rabWidth=width, snapshots=2)
        pins.update(redirect="io_redirect", enq="io_snpt_snptEnq", deq="io_snpt_snptDeq",
                    useSaved="io_snpt_useSnpt", sel="io_snpt_snptSelect",
                    flush=[f"io_snpt_flushVec_{i}" for i in range(2)])
        if rat:
            for key, field in [("hold", "hold"), ("addr", "addr"), ("result", "data")]:
                pins[key] = [f"io_readPorts_{i}_{field}" for i in range(2*width)]
            for bank in ("arch", "spec"):
                for key, field in [("Enable", "wen"), ("Data", "data"), ("Addr", "addr")]:
                    pins[bank + key] = [f"io_{bank}WritePorts_{i}_{field}" for i in range(width)]
            pins["old"] = [f"io_old_pdest_{i}" for i in range(width)]
            pins["free"] = [f"io_need_free_{i}" for i in range(width)]
            debug = [f"io_diffRatBase_{i}" for i in range(32)]
        else:
            pins.update(allocate="io_doAllocate", commit="io_commit_doCommit", walk="io_walk",
                        canAllocate="io_canAllocate")
            for key, field in [("request", "allocateReq"), ("walkReq", "walkReq"), ("returned", "freeReq"),
                               ("tags", "freePhyReg"), ("candidate", "allocatePhyReg"), ("archAlloc", "commit_archAlloc")]:
                pins[key] = [f"io_{field}_{i}" for i in range(width)]
            debug = [f"io_perf_{i}_value" for i in range(4)]
        ports, pins = adapt(text, module, pins, debug)
        bound = 4 if rat else 6
        if recovery:
            impl = impl.with_name("RatRecovery.prp")
            shutil.copyfile(HERE / impl.name, impl)
            top = "RatRecovery.RatRecovery"
            bound = 10
            text += ports.replace("module Ref(", "module Rat(") + instantiate(module, pins) + "endmodule\n"
            ports = """module Ref(input clock, reset, useSaved, input [7:0] tag, committed,
  output [15:0] result, output [7:0] old, output free);
  reg [3:0] phase;
  always @(posedge clock) phase <= reset ? 0 : phase + 1;
"""
            module = "Rat"
            pins = dict(clock="clock", reset="reset", useSaved="useSaved", redirect="phase==4", enq="phase==2",
                        deq="phase==8", sel="'0", flush="'0", hold="'0", addr="{5'd2,5'd1}", archEnable="phase==1",
                        archAddr="5'd1", archData="committed", specEnable="!reset && (phase==0 || phase==3)",
                        specAddr="5'd1", specData="tag", result="result", old="old", free="free")
    else:
        raise ValueError(case)
    ref = work / "ref.sv"
    ref.write_text("`define SYNTHESIS\n" + text + ports + instantiate(module, pins) + "endmodule\n")
    return ref, impl, top, bound
