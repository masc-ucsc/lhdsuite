"""Run reduced XiangShan RTL against the handwritten modules, independently by interface."""

import argparse
import csv
import os
import re
import shutil
import signal
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import check_lec
import lec_blocks
from rob_pointers_pair import bindings

HERE = Path(__file__).resolve().parent
XS = HERE.parents[1]
CASES = {}


def case(area, detail, cycles=0):
    def register(build):
        CASES[build.__name__] = (area, detail, cycles, build)
        return build

    return register


def read(root, name):
    return (root / (name + ".sv")).read_text()


def attach(name, text, pins):
    """Bind every input, including unused debug ports of unspecialized Chisel bundles."""
    inputs = check_lec.inputs(text.split("module " + name + "(", 1)[1].split(");", 1)[0])
    for key in inputs:
        pins.setdefault(key, "'0")
    return check_lec.instantiate(name, pins)


@case(1, "8 ROB entries, 2 enqueue/commit lanes, redirect and exception pointers", 10)
def pointers(src, work):
    text = read(src, "RobEnqPtrWrapper") + read(src, "RobDeqPtrWrapper")
    _, enq, deq = bindings("target", lanes=2, bits=3)
    for pins, root in [(enq, "RobEnqPtrWrapper"), (deq, "RobDeqPtrWrapper")]:
        wired = {pin[1:].split("(")[0] for pin in pins}
        pins.extend(f".{key}('0)" for key in check_lec.inputs(read(src, root)) if key not in wired)
    text += (
        """module Ref(input clock, reset, allow, blocked, blockCommit, exception, idle, interrupt,
    input interruptSafe, noSpecExec, notCommit, onlyOne,
    input [1:0] committed, enqueue, ready, valid, input [2:0] exc, target,
    input excFlag, redirect, selfFlush, flag, former, output [2:0] cond, output [29:0] ptr);
    wire [29:0] refPtr;
    wire [2:0] refCond;
    assign ptr = refPtr;
    assign cond = refCond;
    RobEnqPtrWrapper enq("""
        + ",\n".join(enq)
        + ");\nRobDeqPtrWrapper deq("
        + ",\n".join(deq)
        + ");\nendmodule\n"
    )
    return (
        text,
        """const pointers=import("../../backend/pyrope2/RobPointers.RobPointers")
pub mod Check(allow:U1,blockCommit:U1,blocked:U1,clock:Clock,committed:U2,enqueue:U2,exc:U3,excFlag:U1,exception:U1,
flag:U1,former:U1,idle:U1,interrupt:U1,interruptSafe:U1,noSpecExec:U1,notCommit:U1,onlyOne:U1,ready:U2,redirect:U1,
reset:Reset,selfFlush:U1,target:U3,valid:U2) -> (cond:U3@[],ptr:U30@[]) {
  const C=(const robSize=8,const robBits=3,const commitWidth=2,const renameWidth=2)
  const unit=pointers<C>(clock,reset,allow,blocked,blockCommit,exception,idle,interrupt,interruptSafe,noSpecExec,
   notCommit,onlyOne,committed,enqueue,ready,valid,exceptionPtr=(flag=excFlag,former=1,value=exc),
   redirect=(valid=redirect,selfFlush=selfFlush,at=(flag=flag,former=former,value=target)))
  cond=unit.priority
  ptr=0
  for i in 0..<2 {
    const lanes=(unit.enq[i],unit.deq[i],unit.nextDeq[i])
    for j in 0..<3 {
      const q=lanes[j]
      ptr#[(j*10+i*5)..+5]=(q.former<<4)|(q.flag<<3)|q.value
    }
  }
}""",
    )


@case(2, "4 slots, 2 enqueue ports, 2 independent issue selections", 10)
def issue(src, work):
    impl, body = check_lec.age("AgeDetector", work, (4, 2, 2))
    return read(src, "AgeDetector") + body + "endmodule\n", impl


@case(4, "4-entry micro BTB, 32-byte blocks, fast and resolved training", 10)
def micro(src, work):
    text = (
        read(src, "Micro")
        + """module Ref(input clock,reset,lookup,consume,fast,resolve,taken,input [50:0] start,trainPc,dest,
    input [3:0] pos,attr, output hit, output [63:0] target, output [3:0] position,predAttr);
    wire [63:0] t; wire [3:0] p,a;
    ReducedMicro dut(.start({13'b0,start}),.trainPc({13'b0,trainPc}),.dest({13'b0,dest}),.target(t),.position(p),.predAttr(a),.*);
    assign target=hit?t:0;
    assign position=hit?p:0;
    assign predAttr=hit?a:0;
    endmodule
"""
    )
    return (
        text,
        """const b=import("../../frontend/pyrope2/MicroBtb")
const cfg=import("../../common/pyrope2/XSConfig")
pub mod Check(clock:Clock,reset:Reset,lookup:U1,consume:U1,fast:U1,resolve:U1,taken:U1,start:U51,trainPc:U51,dest:U51,
 pos:U4,attr:U4) -> (hit:U1@[],target:U64@[],position:U4@[],predAttr:U4@[]) {
  const C=cfg.params(ubtbEntries=4,fetchBlockSize=32)
  const update:b.Update<C>=(valid=resolve,start=trainPc,position=pos,attr=attr,target=dest,taken=taken)
  mut early=update
  early.valid=fast
  const q=b.MicroBtb<C>(clock,reset,lookup,consume,start,fast=early,resolve=update)
  hit=q.hit
  target=if hit!=0 {q.target} else {0}
  position=if hit!=0 {q.position} else {0}
  predAttr=if hit!=0 {q.attr} else {0}
}""",
    )


@case(5, "4 x 64 registers, 2 banks, one write and one read per bank", 10)
def regfile(src, work):
    text = read(src, "IntRegFile")
    pins = {
        "clock": "clock",
        "reset": "reset",
        "io_writePorts_0_wen": "enable",
        "io_writePorts_0_addr": "address",
        "io_writePorts_0_data": "data",
    }
    for i in range(2):
        pins[f"io_readPorts_0_addr_{i}"] = f"addr[{i}]"
        pins[f"io_readPorts_0_data_{i}"] = f"raw[{i * 64}+:64]"
    # No reset on the physical registers. Compare each bank only on defined reads.
    body = """module Ref(input clock,reset,enable,input [1:0] address,addr,input [63:0] data,output [127:0] words);
    reg [3:0] live;
    reg [1:0] saved;
    always @(posedge clock) begin
      live<=reset?4'b0001:live | (enable?(4'b1<<address):4'b0);
      saved<=addr;
    end
    wire [127:0] raw;
    assign words={live[{saved[1],1'b1}]?raw[127:64]:64'd0,live[{saved[0],1'b0}]?raw[63:0]:64'd0};
"""
    return (
        text + body + attach("IntRegFile", text, pins) + "endmodule\n",
        """const rf=import("../../backend/pyrope2/IntRegFile.IntRegFile")
pub mod Check(clock:Clock,reset:Reset,enable:U1,address:U2,addr:U2,data:U64) -> (words:U128@[]) {
  const C=(const intPregs=4,const intBanks=2,const rowBits=1,const tagBits=2,const wbPorts=1,const rdPorts=1)
  const q=rf<C>(clock,enable,address,read=addr,data)
  reg live:U4:[reset_pin=reset]=1
  reg saved:U2=nil
  words=0
  for i in 0..<2 {
    if live#[2*saved#[i]+i]!=0 {words#[64*i..+64]=q.words#[64*i..+64]}
  }
  saved=addr
  if enable!=0 {live#[address]=1}
}""",
    )


@case(12, "32-bit SRT16, signed/unsigned quotient and remainder, kill", 16)
def divider(src, work):
    text = (
        read(src, "SRT32")
        + """module Ref(input clock,reset,active,kill,input [1:0] fn,input [31:0] a,b,
    output ready,done,ahead,output [31:0] result);
    wire [31:0] value;
    SRT16DividerDataModule dut(.clock,.reset,.io_src_0(a),.io_src_1(b),.io_valid(active),
      .io_kill_r(kill),.io_kill_w(kill),.io_isHi(fn[1]),.io_isW(1'b0),.io_sign(!fn[0]),
      .io_in_ready(ready),.io_out_valid(done),.io_out_ready(1'b1),.io_out_data(value),.io_outValidAhead3Cycle(ahead));
    assign result=done?value:0;
    endmodule
"""
    )
    return (
        text,
        """const s=import("../../backend/pyrope2/SRT16")
pub mod Check(clock:Clock,reset:Reset,active:U1,kill:U1,fn:U2,a:U32,b:U32) -> (ready:U1@[],done:U1@[],ahead:U1@[],result:U32@[]) {
  const d=s.lane<W=32,vector=false>(clock,reset,a,b,fn,kill,active,word=0)
  ready=d.ready
  done=d.done
  ahead=d.ahead
  result=if done!=0 {d.value#[0..+32]} else {0}
}""",
    )


@case(13, "L1 stream region hash, all 54 input bits")
def region(src, work):
    return (
        read(src, "RegionHash")
        + """module Ref(input [53:0] tag,output [14:0] value);
    RegionHash dut(.clock(1'b0),.reset(1'b0),.tag,.value);
    endmodule
""",
        """const stream=import("../../cache/pyrope2/Stream")
pub comb Check(tag:U54) -> (value:U15) {value=stream.hash(tag).value}""",
    )


@case(14, "4 sets, 2-way I-cache replacement", 10)
def icache(src, work):
    impl = lec_blocks.specialize(work, XS / "cache/pyrope2/ICacheReplacer.prp", iSets=4, iWays=2)
    text = read(src, "ICacheReplacer")
    pins = {
        "clock": "clock",
        "reset": "reset",
        "allocate": "io_victim_req_valid",
        "row": "io_victim_req_bits_vSetIdx",
        "victim": "io_victim_resp_way",
    }
    for port, suffix in [("sets", "bits_vSetIdx"), ("valid", "valid"), ("ways", "bits_way")]:
        pins[port] = [f"io_touch_req_{i // 2}_{i % 2}_{suffix}" for i in range(4)]
    header, ports = lec_blocks.adapt(text, "ICacheReplacer", pins)
    return text + header + check_lec.instantiate("ICacheReplacer", ports) + "endmodule\n", impl


@case(3, "8-entry RAR, 3 concurrent load queries, release, ordered loads without redirects", 10)
def rar(src, work):
    text = read(src, "LoadQueueRAR")
    pins = {
        "clock": "clock",
        "reset": "reset",
        "full": "full",
        "ldWbPtr_value": "oldest",
        "release_valid": "drop",
        "release_bits_paddr": "dropped",
    }
    body = """module Ref(input clock,reset,drop,input [2:0] query,oldest, input [8:0] age,
     input [143:0] addr,input [47:0] dropped, output [2:0] space,nuke,output full);
    wire [2:0] r,v;
    assign nuke=v&r;
"""
    for i in range(3):
        q = f"query_{i}_"
        a = f"age[{3 * i}+:3]"
        pins[q + "req_valid"] = f"query[{i}]"
        pins[q + "req_ready"] = f"space[{i}]"
        pins[q + "resp_valid"] = f"v[{i}]"
        pins[q + "resp_bits_nuke"] = f"r[{i}]"
        for suffix, wire in {
            "robIdx_value": a,
            "robIdx_isFormer": "1'b1",
            "lqIdx_value": a,
            "paddr": f"addr[{48 * i}+:48]",
            "dataValid": "1'b1",
        }.items():
            pins[q + "req_bits_" + suffix] = wire
    return (
        text + body + attach("ReducedRAR", text, pins) + "endmodule\n",
        """const rar=import("../../mem/pyrope2/LoadQueueRAR.LoadQueueRAR")
const line=import("../../cache/pyrope2/Line")
const order=import("../../mem/pyrope2/Order")
pub mod Check(clock:Clock,reset:Reset,drop:U1,query:U3,oldest:U3,age:U9,addr:U144,dropped:U48)
 -> (space:U3@[],nuke:U3@[],full:U1@[]) {
 const C=(const loads=3,const rarEntries=8,const opSlots=8,const opBits=3,const paBits=48)
 mut loads:[3]order.Match<C>=nil
 for i in 0..<3 {
   loads[i]=(slot=age#[3*i..+3],word=addr#[(48*i+3)..+45],mask=1)
 }
 mut release:[2]line.Query=nil
 release[0]=(key=dropped#[6..+42],valid=drop)
 release[1]=line.idle
 const q=rar<C>(clock,reset,query,oldest,release,head=0,flush=0,loads)
 full=q.full
 space=q.space
 nuke=q.nuke
}""",
    )


@case(9, "4-entry store buffer eviction, threshold 9 and base 1")
def pressure(src, work):
    sv = read(src, "Sbuffer")
    expr = re.search(r"do_eviction_last_REG <=\s*(\{2'h0,\s*ActiveCount[^;]+);", sv)[1]
    expr = defaults(src, expr)
    return (
        f"""module Ref(input [2:0] active, input direct,full,output evict);
    wire [2:0] ActiveCount=active;
    wire io_force_write=direct;
    wire _io_sbFull_T=full;
    assign evict={expr};
    endmodule""",
        """const d=import("../../mem/pyrope2/StoreDrain")
pub comb Check(active:U3,direct:U1,full:U1) -> (evict:U1) { evict=d.pressure<N=4,T=9>(active,full,force=direct) }""",
    )


@case(6, "VSET instruction decode, all 32-bit encodings, vector state off exception")
def vdecode(src, work):
    return (
        read(src, "VsetDecoder")
        + """module Ref(input [31:0] inst,input off,output yes,illegal);
    VsetDecoder d(.clock(1'b0),.reset(1'b0),.in_rawInst(inst),.in_vsIsOff(off),.out_valid(yes),.out_bits_illegal(illegal));
    endmodule""",
        """const d=import("../../backend/pyrope2/VTypeGen")
pub comb Check(inst:U32,off:U1) -> (yes:U1,illegal:U1) {
 yes=d.isVSet(inst)
 illegal=yes & off
}""",
    )


@case(7, "G-stage PTE address, Sv39x4 and Sv48x4, aligned HGATP root, selected lower page")
def hptw(src, work):
    # At address formation, level and af_level denote the same lookup depth.
    sv = read(src, "HPTW")
    start = sv.index("reg  [8:0]  casez_tmp_0;")
    end = sv.index("  assign _GEN =", start)
    part = sv[sv.index("wire [47:0] mem_addr =", end) :].split(";", 1)[0]
    text = (
        """module Ref(input [49:0] gpaddr,input [33:0] root,input [35:0] ppn,input [1:0] level,input sv48,output [47:0] addr);
    wire [1:0] af_level=level;
    wire [35:0] _GEN=ppn;
    wire [3:0] io_csr_hgatp_mode=sv48?9:8;
    wire [35:0] io_csr_hgatp_ppn={root,2'b0};
    """
        + sv[start:end]
        + part
        + ";\nassign addr=mem_addr;\nendmodule"
    )
    return (
        text,
        """const walk=import("../../cache/pyrope2/PageWalk")
pub comb Check(gpaddr:U50,root:U34,ppn:U36,level:U2,sv48:U1) -> (addr:U48) {
 const wide=U1(level==2+sv48)
 const base:U64=if wide!=0 {root<<14} else {ppn<<12}
 addr=walk.pteAddress(base,level,target=gpaddr,wide).address#[0..+48]
}""",
    )


@case(10, "VectorIdiv 128-bit group, all four SEWs, flush and latency", 16)
def vdiv(src, work):
    text = read(src, "VectorIdiv")
    pair = (HERE / "VectorDividePair.sv").read_text()
    instance = pair.split("  VectorIdiv upstream(", 1)[1].split(");", 1)[0]
    return (
        text
        + """module Ref(input clock,reset,flush,active,sign,input [1:0] sew,input [127:0] a,b,
    output ready,done,report,output [4:0] latency,output [127:0] quotient,remainder);
    wire upstreamReady,upstreamDone,upstreamReport;
    wire [4:0] upstreamLatency;
    wire [127:0] q,r;
    VectorIdiv upstream(.out_ex0_ready(1'b1),"""
        + instance
        + """);
    assign ready=upstreamReady;
    assign done=upstreamDone;
    assign report=upstreamReport;
    assign latency=report?upstreamLatency:0;
    assign quotient=done?q:0;
    assign remainder=done?r:0;
    endmodule""",
        """const div=import("../../backend/pyrope2/VectorDivide.VectorDivide")
pub mod Check(clock:Clock,reset:Reset,flush:U1,active:U1,sign:U1,sew:U2,a:U128,b:U128)
 -> (ready:U1@[],done:U1@[],report:U1@[],latency:U5@[],quotient:U128@[],remainder:U128@[]) {
  const q=div(clock,reset,flush,active,sign,sew,a,b)
  ready=q.ready
  done=q.done
  report=q.report
  latency=if report!=0 {q.latency} else {0}
  quotient=if done!=0 {q.quotient} else {0}
  remainder=if done!=0 {q.remainder} else {0}
}""",
    )


@case(11, "VSTD aligned unmasked full register store, valid and 128-bit payload")
def vstore(src, work):
    sv = read(src, "VStdWrapper")
    ports = {
        "in_ex_0_valid": "enable",
        "in_ex_0_bits_data_src_0": "data",
        "in_ex_0_bits_ctrl_opcode": "{9'h41,size,1'b0}",
        "out_ex_0_valid": "valid",
        "out_ex_0_bits_data_vstd_data": "raw",
    }
    return (
        sv
        + """module Ref(input [127:0] data,input enable,input [1:0] size,output valid,output [127:0] bits);
    wire [127:0] raw;
    assign bits=valid?raw:0;
    """
        + attach("VStdWrapper", sv, ports)
        + "endmodule",
        """const mem=import("../../mem/pyrope2/VectorAccess")
pub comb Check(data:U128,enable:U1,size:U2) -> (valid:U1,bits:U128) {
  const v=mem.pack(data,size,valid=enable,addr=0,index=0,limit=16>>size,mask=0,vm=1)
  valid=v.fragment.valid
  bits=if valid!=0 {v.fragment.bits} else {0}
}""",
    )


def module(text, name):
    return re.search(r"^module " + name + r"\(.*?^endmodule", text, re.MULTILINE | re.DOTALL)[0] + "\n"


@case(8, "NewCSR interrupt vector, M/HS/VS delegation, direct and vectored modes, IDs 0..63")
def trap(src, work):
    sv = module(read(src, "NewCSR"), "TrapHandleModule")
    body = """module Ref(input [5:0] id,input machine,guest,mdeleg,hdeleg,
      input [63:0] mt,st,vt,output [63:0] target);
    wire toS=mdeleg | id==2 | id==6 | id==10 | id==12;
    wire toV=toS & hdeleg & guest & ~machine;
"""
    pins = {
        "io_in_trapInfo_valid": "1'b1",
        "io_in_trapInfo_bits_intrVec": "{6'b0,id}",
        "io_in_trapInfo_bits_isInterrupt": "1'b1",
        "io_in_trapInfo_bits_irToHS": "toS & ~toV",
        "io_in_trapInfo_bits_irToVS": "toV",
        "io_in_privState_PRVM": "{machine,1'b1}",
        "io_in_privState_V": "guest & ~machine",
        "io_out_pcFromXtvec": "target",
    }
    for prefix, vec in (("m", "mt"), ("s", "st"), ("vs", "vt")):
        pins[f"io_in_{prefix}tvec_mode"] = "{1'b0," + vec + "[0]}"
        pins[f"io_in_{prefix}tvec_addr"] = vec + "[63:2]"
    return (
        sv + body + attach("TrapHandleModule", sv, pins) + "endmodule",
        """const m=import("../../backend/pyrope2/Machine")
pub comb Check(id:U6,machine:U1,guest:U1,mdeleg:U1,hdeleg:U1,mt:U64,st:U64,vt:U64) -> (target:U64) {
 mut prior=m.initial
 prior.mode=if machine!=0 {3} else {1}
 prior.guest=guest & (machine^1)
 prior.mideleg=mdeleg<<id
 prior.hideleg=hdeleg<<id
 prior.vec=mt
 prior.svec=st
 prior.vsvec=vt
 target=m.handler(cause=(1<<63)|id,prior)
}""",
    )


@case(4, "micro-BTB through the first resolved prediction", 4)
def micro_prefix(src, work):
    return micro(src, work)


@case(3, "RAR allocation, load queries and release, initial window", 3)
def rar_prefix(src, work):
    return rar(src, work)


@case(14, "CoupledL2 two-way DRRIP, both insertion policies and victim")
def l2(src, work):
    # Rows zero and one are dedicated SRRIP/BRRIP sets when S=4.
    return (
        read(src, "L2Policy")
        + """module Ref(input [3:0] state,kind,input [1:0] mask,
    input hit,invalid,bimodal,output [3:0] next,output pick);
    L2Policy dut(.clock(1'b0),.reset(1'b0),.*);
endmodule
""",
        """const r=import("../../cache/pyrope2/RRIP")
pub comb Check(state:U4,kind:U4,mask:U2,hit:U1,invalid:U1,bimodal:U1)->(next:U4,pick:U1) {
  pick=r.victim<2>(state)
  next=r.updateMask<W=2,S=4>(state,mask,row=bimodal,hit,invalid,kind,selector=0).next
}""",
    )


@case(14, "OpenLLC self directory four-way tree victim and update")
def llc(src, work):
    return (
        read(src, "LlcPolicy")
        + """module Ref(input [2:0] state,input [1:0] way,
     output [2:0] next,output [1:0] pick);
    LlcPolicy dut(.clock(1'b0),.reset(1'b0),.*);
endmodule
""",
        """const p=import("../../cache/pyrope2/LlcPolicy")
pub comb Check(state:U3,way:U2)->(next:U3,pick:U2) {
  pick=p.self<4>(equalTags=0,live=15,opcode=7,refill=1,state,valid=1).way
  next=p.self<4>(equalTags=1<<way,live=15,opcode=7,refill=0,state,valid=1).next
}""",
    )


@case(1, "8-entry ROB walk enable and recovery transition including RAB and VType acknowledgements")
def walk(src, work):
    sv = module(read(src, "Rob"), "Rob")
    # In this profile firtool inlines the next state into the register assignment.
    if not all(
        re.search(rf"\b{reg}\s*<=\s*in_redirect_valid;", sv) for reg in ("stateNext_REG", "redirectValidReg")
    ):
        raise ValueError("redirect registers changed")
    expr = re.search(r"\bstate\s*<=\s*(in_redirect_valid[^;]+);", sv)[1]
    wires = "".join(
        re.search(r"\bwire\s+" + pin + r"\s*=[^;]+;", sv)[0] for pin in ("rab_in_fromRob_walkEnd", "canWalk")
    )
    return (
        """module Ref(input state,walkFinished,prior,in_redirect_valid,_rab_in_status_walkEnd,_vtypeBuffer_in_status_walkEnd,
     output next,enable);
     wire stateNext_REG=prior,redirectValidReg=prior;
"""
        + wires
        + "assign enable=canWalk; assign next="
        + expr
        + ";\nendmodule\n",
        """const w=import("../../backend/pyrope2/RobWalk")
pub comb Check(state:U1,walkFinished:U1,prior:U1,in_redirect_valid:U1,_rab_in_status_walkEnd:U1,_vtypeBuffer_in_status_walkEnd:U1)->(next:U1,enable:U1) {
  const q=w.control(active=state,past=walkFinished,prior,rabDone=_rab_in_status_walkEnd,redirect=in_redirect_valid,vtypeDone=_vtypeBuffer_in_status_walkEnd)
  enable=q.canWalk
  next=q.next
}""",
    )


@case(3, "8-entry store queue force-write hysteresis, including truncated lower threshold")
def force(src, work):
    sv = read(src, "StoreQueue")
    expr = re.search(r"io_sbufferCtrl_req_forceWrite_REG <=\s*(io_validCnt[^;]+);", sv)[1]
    expr = defaults(src, expr)
    return (
        """module Ref(input [4:0] used,input prior,output result);
    wire [4:0] io_validCnt=used;
    wire io_sbufferCtrl_req_forceWrite_REG=prior;
    assign result="""
        + expr
        + ";\nendmodule",
        """const d=import("../../mem/pyrope2/StoreDrain")
pub comb Check(used:U5,prior:U1)->(result:U1) {
  result=d.forceWrite<N=8>(used,prior)
}""",
    )


@case(9, "4-entry store buffer drain FSM including CMOs, internal drain and ordered flush")
def drain(src, work):
    sv = read(src, "Sbuffer")
    fsm = re.search(r"casez \(sbuffer_state\).*?endcase", sv, re.DOTALL)[0]
    return (
        """module Ref(input [1:0] state,input cmo,complete,empty,flush,internal,pressureHigh,sqEmpty,output [1:0] next);
    wire [1:0] sbuffer_state=state;
    wire io_flush_isCmo=cmo,io_flush_valid=flush,cmo_empty=complete,io_sqempty=sqEmpty;
    wire sbuffer_empty=empty,do_uarch_drain=internal,do_eviction_last_REG=pressureHigh;
    reg [1:0] casez_tmp;
    always_comb begin
    """
        + fsm
        + "\nend\nassign next=casez_tmp;\nendmodule",
        """const d=import("../../mem/pyrope2/StoreDrain")
pub comb Check(state:U2,cmo:U1,complete:U1,empty:U1,flush:U1,internal:U1,pressureHigh:U1,sqEmpty:U1)->(next:U2) {
  next=d.transition(cmo,complete,empty,flush,internal,pressureHigh,sqEmpty,state)
}""",
    )


def defaults(src, expr):
    """Bind the Constantin readers to the emitted Chisel initialization values."""
    values = dict(re.findall(r'constantinMap\["(\w+)"\] = (-?\d+);', (src / "Constantin.cpp").read_text()))

    def replace(m):
        width = int(m["msb"]) + 1
        return f"{width}'d{int(values[m['key']]) % (1 << width)}"

    return re.sub(r"_\w+?_recordModule_(?P<key>\w+_0)_value\[(?P<msb>\d+):0\]", replace, expr)


@case(13, "Stream region allocation, duplicate detection, activation and direction", 16)
def training(src, work):
    return (
        read(src, "StreamTraining")
        + """module Ref(input clock,reset,valid,alloc,inherit,down,input [3:0] lane,
      output [15:0] seen,output [4:0] count,output active,reverse);
    StreamTraining dut(.*);
endmodule""",
        """const s=import("../../cache/pyrope2/Stream")
pub mod Check(clock:Clock,reset:Reset,valid:U1,alloc:U1,inherit:U1,down:U1,lane:U4)
 -> (seen:U16@[],count:U5@[],active:U1@[],reverse:U1@[]) {
  reg bits:U16:[reset_pin=reset]=0
  reg n:U5:[reset_pin=reset]=0
  reg a:U1:[reset_pin=reset]=0
  reg r:U1:[reset_pin=reset]=0
  seen=bits
  count=n
  active=a
  reverse=r
  if valid!=0 {
    const t=s.trainRegion(hit=alloc^1,lane,seen=bits,count=n,active=a,reverse=r,inherit,down)
    bits=t.history
    n=t.total
    a=t.enable
    r=t.backwards
  }
}""",
    )


@case(3, "6-entry load replay queue, two-slot bank, three enqueue ports and dequeue", 10)
def replay(src, work):
    text = module(read(src, "LoadQueueReplay"), "AgeDetector")
    return (
        text
        + """module Ref(input clock,reset,input [1:0] deq,ready,input [5:0] incoming,output [1:0] oldest);
    AgeDetector dut(.clock,.reset,.io_deq(deq),.io_ready(ready),.io_enq_0(incoming[1:0]),
      .io_enq_1(incoming[3:2]),.io_enq_2(incoming[5:4]),.io_out(oldest));
endmodule""",
        """const age=import("../../mem/pyrope2/ReplayAge.ReplayAge")
pub mod Check(clock:Clock,reset:Reset,deq:U2,ready:U2,incoming:U6)->(oldest:U2@[]) {
  mut enq:[3]U2=nil
  for i in 0..<3 {
    enq[i]=incoming#[i*2..+2]
  }
  oldest=age<N=2,E=3>(clock,reset,deq,ready,enq).oldest
}""",
    )


@case(10, "VectorIdiv byte broadcast, signed and unsigned, quotient, remainder, latency and flush", 12)
def byte_divide(src, work):
    # Leave control and timing unrestricted. Broadcast the same byte to all
    # lanes on both sides so the solver can share their arithmetic.
    sv, prp = vdiv(src, work)
    sv = sv.replace("input [1:0] sew,input [127:0] a,b", "input [7:0] x,y").replace(
        "wire upstreamReady", "wire [1:0] sew=0; wire [127:0] a={16{x}}, b={16{y}}; wire upstreamReady"
    )
    prp = prp.replace("sew:U2,a:U128,b:U128", "x:U8,y:U8").replace(
        "  const q=div",
        """  const sew:U2=0
  mut a:U128=0
  mut b:U128=0
  for i in 0..<16 {
    a#[8*i..+8]=x
    b#[8*i..+8]=y
  }
  const q=div""",
    )
    return sv, prp


@case(8, "VS trap-entry cause encoding, interrupts and exceptions without injection")
def cause(src, work):
    sv = module(read(src, "NewCSR"), "TrapEntryVSEventModule")
    body = """module Ref(input [63:0] raw,output [63:0] code);
"""
    pins = {
        "valid": "1'b1",
        "in_causeNO_Interrupt": "raw[63]",
        "in_causeNO_ExceptionCode": "raw[62:0]",
        "out_vscause_bits_Interrupt": "code[63]",
        "out_vscause_bits_ExceptionCode": "code[62:0]",
    }
    return (
        sv + body + attach("TrapEntryVSEventModule", sv, pins) + "endmodule",
        """const m=import("../../backend/pyrope2/Machine")
pub comb Check(raw:U64)->(code:U64) {
  code=m.virtualCode(cause=raw,dest=2)
}""",
    )


def run(args, name, cases=CASES):
    area, scope, bound, build = cases[name]
    work = args.work / name
    work.mkdir()
    verdict = "error"
    actual = ""
    try:
        text, impl = build(args.small, work)
        ref = work / "ref.sv"
        ref.write_text(chr(96) + "define SYNTHESIS\n" + text)
        if isinstance(impl, str):
            for d in ("common", "backend", "frontend", "cache", "mem"):
                if not (work / d).exists():
                    shutil.copytree(XS / d / "pyrope2", work / d / "pyrope2")
            source = work / "sim2/reference/Check.prp"
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text(impl + "\n")
            impl = source
        top = impl.stem + "." + impl.stem
        if getattr(args, "prepare_only", False):
            return ref, "Ref", impl, top
        result = work / "result.json"
        cmd = [
            args.lhd,
            "lec",
            "--ref",
            ref,
            "--ref-top",
            "Ref",
            "--impl",
            impl,
            "--impl-top",
            top,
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
        if bound:
            cmd.extend(["--set", "formal.engine=bmc", "--set", f"formal.bound={bound}"])
        with (work / "log").open("w") as log:  # noqa: SIM117
            with subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True) as proc:
                try:
                    proc.wait(timeout=args.timeout)
                except subprocess.TimeoutExpired:
                    # A solver may have its own worker processes.
                    os.killpg(proc.pid, signal.SIGKILL)
                    raise
        ok, (_, verdict, actual) = check_lec.assess(name, result, bound, proc.returncode)
        if not ok and verdict.startswith(("proven", "timeout")):
            verdict = "unverified"
    except subprocess.TimeoutExpired:
        verdict = "wall-timeout"
    except Exception:  # noqa: BLE001 - preserve the remaining independent checks
        if getattr(args, "prepare_only", False):
            raise
        (work / "error").write_text(traceback.format_exc())
        print(name, traceback.format_exc().splitlines()[-1], flush=True)
    return area, name, scope, verdict, actual, bound or ""


def main(cases=CASES, description=__doc__):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("work", type=Path)
    p.add_argument("cases", nargs="*")
    p.add_argument("--small", type=Path, required=True)
    p.add_argument("--lhd", default=os.environ.get("LHD", "lhd"))
    p.add_argument("--budget", type=int, default=45)
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--jobs", type=int, default=4)
    args = p.parse_intermixed_args()
    if min(args.jobs, args.budget, args.timeout) < 1:
        p.error("jobs, budget and timeout must be positive")
    names = args.cases or list(cases)
    if len(set(names)) != len(names) or set(names) - cases.keys():
        p.error(f"choose distinct names from {list(cases)}")
    args.work = args.work.resolve()
    args.work.mkdir(parents=True)
    shutil.copytree(XS.parent / "chipyard/pyrope2", args.work / "chipyard/pyrope2")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = sorted(pool.map(lambda name: run(args, name, cases), names))
    with (args.work / "summary.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("area", "case", "scope", "verdict", "cycles", "requested"))
        writer.writerows(rows)
    if any(row[3] not in ("proven-full", "proven-bounded", "timeout-budget", "timeout-memory") for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
