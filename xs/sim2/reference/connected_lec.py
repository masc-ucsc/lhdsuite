"""Compare connected recovery and LSU control paths in the reduced Chisel profile."""

import re
from functools import partial

from reduced_lec import attach, defaults, main, module, read


def unique(pattern, text):
    matches = list(re.finditer(pattern, text, re.DOTALL | re.MULTILINE))
    if len(matches) != 1:
        raise ValueError(f"expected one match for {pattern}, got {len(matches)}")
    return matches[0]


def wires(text, names):
    return "\n".join(
        unique(r"^  wire +(?:\[\d+:0\] +)?" + name + r" *= *[^;]+;", text)[0] for name in names.split()
    )


def walk_logic(rob):
    # Keep firtool's pointer arithmetic and register enables intact. The
    # two cuts are the next dequeue pointer and the redirect destination.
    regs = unique(r"^  reg +walkPtrVec_0_flag;.*?reg +walkPtrLowBits;", rob)[0]
    capture = unique(
        r"^    if \(in_redirect_valid\) begin\n      walkPtrVec_0_flag <=.*?redirectValidReg <= in_redirect_valid;",
        rob,
    )[0]
    capture = unique(r"^(.*?)      redirectBegin <=.*?      redirectEnd <= [^;]+;(.*)$", capture)
    update = unique(r"^      donotNeedWalk_0 <= in_redirect_valid .*?state <=\s*in_redirect_valid[^;]+;", rob)[0]
    reset = unique(r"^      donotNeedWalk_0 <= 1'h0;.*?state <= 1'h0;", rob)[0]
    past = "\n".join(
        unique(r"^    " + name + r" <= in_redirect_valid;", rob)[0] for name in ("REG_3", "stateNext_REG")
    )
    signals = wires(
        rob,
        """_GEN_6 walkFinished rab_in_fromRob_walkEnd canWalk _sameEntry_T _sameEntry_T_1
       out_commits_walkValid_0_0 _sameEntry_T_2 _sameEntry_T_3 out_commits_walkValid_1_0
       _GEN_12 _GEN_13 _GEN_14 _raw_T_1 walkPtrVecNext_0_value _deqPtrVecForWalk_raw_T_3
       snapPtrReadBank_flag _snapPtrVecForWalk_raw_T_3 _lastWalkPtr_T_1 _lastWalkPtr_flippedPtr_raw_T_1
       _raw_T_3 _walkPtrTrueNext_T_2""",
    )
    return f"""
    wire in_redirect_valid=redirect & ~reset;
    wire _deqPtrGenModule_out_nextPtrVec_0_flag=0;
    wire [2:0] _deqPtrGenModule_out_nextPtrVec_0_value=first;
    wire [3:0] stop={{1'b0,first}}+distance;
    wire in_redirect_bits_robIdx_flag=stop[3];
    wire [2:0] in_redirect_bits_robIdx_value=stop[2:0];
    wire in_redirect_bits_robIdx_isFormer=1,in_redirect_bits_level=0;
    wire in_snpt_useSnpt=0,in_snpt_snptSelect=0;
    wire [2:0] _snapshots_snapshotGen_io_snapshots_0_0_value=0,_snapshots_snapshotGen_io_snapshots_1_0_value=0;
    wire _snapshots_snapshotGen_io_snapshots_0_0_flag=0,_snapshots_snapshotGen_io_snapshots_1_0_flag=0;
    wire _snapshots_snapshotGen_io_snapshots_0_0_isFormer=0,_snapshots_snapshotGen_io_snapshots_1_0_isFormer=0;
    reg state, donotNeedWalk_0,donotNeedWalk_1,redirectValidReg,REG_3,stateNext_REG;
    {regs}
    {signals}
    always @(posedge clock) begin
      if(reset) begin
        {reset}
      end else begin
        {update}
      end
      {capture[1] + capture[2]}
      {past}
    end
    wire [1:0] validLanes={{out_commits_walkValid_1_0,out_commits_walkValid_0_0}};
    assign busy=state | in_redirect_valid;
    assign valid=|validLanes;
    assign lanes=validLanes;
    assign row=valid?walkingPtrVec_0_value[2:1]:0;
"""


def walk(src, work):
    ref = """module Ref(input clock,reset,redirect,rabDone,vtypeDone,input [2:0] first,distance,
    output busy,valid,output [1:0] lanes,row);
    wire _rab_in_status_walkEnd=rabDone,_vtypeBuffer_in_status_walkEnd=vtypeDone;
"""
    return (
        ref + walk_logic(module(read(src, "Rob"), "Rob")) + "endmodule",
        """const w=import("../../backend/pyrope2/RobWalk.RobWalk")
pub mod Check(clock:Clock,reset:Reset,redirect:U1,rabDone:U1,vtypeDone:U1,first:U3,distance:U3)
 -> (busy:U1@[],valid:U1@[],lanes:U2@[],row:U2@[]) {
  const C=(const robBits=3,const robSize=8,const commitWidth=2)
  const q=w<C>(clock,reset,redirect,first,last=(first+distance)#[0..+3],rabDone,vtypeDone,clear=0)
  busy=q.busy
  valid=q.valid
  lanes=q.lanes
  row=if q.valid!=0 {q.row#[0..+2]} else {0}
}""",
    )


def stores(src, work, threshold=9):
    sq = read(src, "StoreQueue")
    sb = read(src, "Sbuffer")
    state = unique(r"casez \(sbuffer_state\).*?endcase", sb)[0]
    sqreg = "io_sbufferCtrl_req_forceWrite_REG"
    high = "do_eviction_last_REG"
    reset = "\n".join(
        unique(r"^ +" + reg + r" <= [12]'h0;", text)[0]
        for text, reg in ((sq, sqreg), (sb, high), (sb, "sbuffer_state"))
    )
    force = defaults(src, unique(sqreg + r" <=\s*io_validCnt[^;]+;", sq)[0])
    pressure = unique(high + r" <=\s*\{2'h0,\s*ActiveCount[^;]+;", sb)[0]
    if threshold != 9:
        pressure = pressure.replace("_threshold_recordModule_StoreBufferThreshold_0_value[4:0]", f"5'd{threshold}")
    select = unique(r"reg +casez_tmp_0;.*?casez_tmp_2 = stateVec_3_w_sameblock_inflight;.*?endcase\s*end", sb)[0]
    live = "\n".join(
        f"wire stateVec_{i}_state_valid=live[{i}], stateVec_{i}_state_inflight=flight[{i}],stateVec_{i}_w_sameblock_inflight=conflict[{i}];"
        for i in range(4)
    )
    logic = wires(
        sb,
        """activeMask_0 activeMask_1 activeMask_2 activeMask_3 ActiveCount _GEN_19 _GEN_20 _GEN_21 _GEN_22
               _io_sbFull_T sbuffer_empty cmo_empty perfEvents_8_2 need_replace sbuffer_out_s0_valid""",
    )
    ref = f"""module Ref(input clock,reset,flush,internal,cmo,emptySq,emptyMiss,timeout,retry,
        input [4:0] used,input [3:0] live,flight,conflict,input [1:0] victim,incoming,
        output forced,pressure,send,output [1:0] mode);
      wire [4:0] io_validCnt=used;
      wire io_flush_valid=flush,io_flush_isCmo=cmo,io_sqempty=emptySq,do_uarch_drain=internal;
      wire io_mshr_store_empty=emptyMiss,io_in_req_0_valid=incoming[0],io_in_req_1_valid=incoming[1];
      wire [1:0] sbuffer_out_s0_evictionIdx_layerCapture=victim;
      wire cohHasTimeOut=timeout,missqReplayHasTimeOut=retry;
      reg {sqreg}, {high};
      wire io_force_write={sqreg};
      reg [1:0] sbuffer_state,casez_tmp;
      {live}
      {select}
      {logic}
      always_comb begin
        {state}
      end
      always @(posedge clock) begin
        if(reset) begin
          {reset}
        end else begin
          {force}
          {defaults(src, pressure)}
          sbuffer_state <= casez_tmp;
        end
      end
      assign forced=io_force_write;
      assign pressure={high};
      assign mode=sbuffer_state;
      assign send=sbuffer_out_s0_valid;
    endmodule"""
    return (
        ref,
        """const d=import("../../mem/pyrope2/StoreDrain")
pub mod Check(clock:Clock,reset:Reset,flush:U1,internal:U1,cmo:U1,emptySq:U1,emptyMiss:U1,timeout:U1,retry:U1,
 used:U5,live:U4,flight:U4,conflict:U4,victim:U2,incoming:U2)->(forced:U1@[],pressure:U1@[],send:U1@[],mode:U2@[]) {
  reg force:U1:[reset_pin=reset]=0
  forced=force
  mut active:U3=0
  for i in 0..<4 {
    active+=live#[i] & (flight#[i]^1)
  }
  const q=d.Control<N=4,T=THRESHOLD>(clock,reset,active,full=U1(live==15),force,flush,internal,
       empty=U1(live==0),complete=U1(live==0 and incoming==0 and emptyMiss!=0),cmo,sqEmpty=emptySq)
  pressure=q.evict
  mode=q.mode
  send=d.issue(request=q.send,expired=timeout,live=live#[victim],flight=flight#[victim],conflict=conflict#[victim],retry).send
  force=d.forceWrite<N=8>(used,prior=force)
}""".replace("THRESHOLD", str(threshold)),
    )


def tuned(src, work):
    return stores(src, work, 2)


def recovery(src, work):
    text = read(src, "Rob")
    rob = module(text, "Rob")
    roots = ("SnapshotGenerator", "SnapshotGenerator_1", "SnapshotGenerator_2", "RenameBuffer", "VTypeBuffer")
    ref = "".join(module(text, name) for name in roots)
    body = """module Ref(input clock,reset,redirect,input [2:0] first,distance,
      input [1:0] low,high,types,output busy,valid,output [1:0] lanes,row);
      wire _rab_in_status_walkEnd,_vtypeBuffer_in_status_walkEnd;
      wire [2:0] deqEntriesBankOrder_0_realDestSize=low>2?0:low;
      wire [2:0] deqEntriesBankOrder_1_realDestSize=high>2?0:high;
      wire deqEntriesBankOrder_0_needVTB=types[0],deqEntriesBankOrder_1_needVTB=types[1];
"""
    body += walk_logic(rob)
    for name, instance in (("RenameBuffer", "rab"), ("VTypeBuffer", "vtypeBuffer")):
        connections = unique(r"^  " + name + " " + instance + r" \((.*?)^  \);", rob)[1]
        size = unique(r"\.in_fromRob_walkSize\s*\((.*?)\),\s*\.in_fromRob_walkEnd", connections)[1]
        pins = {
            "clock": "clock",
            "reset": "reset",
            "in_redirect": "in_redirect_valid",
            "in_fromRob_walkSize": size,
            "in_fromRob_walkEnd": "rab_in_fromRob_walkEnd",
            "in_status_walkEnd": f"_{instance}_in_status_walkEnd",
        }
        body += attach(name, ref, pins).replace(" dut(", " " + instance + "(")
    return (
        ref + body + "endmodule",
        """const w=import("../../backend/pyrope2/RobWalk.Recovery")
pub mod Check(clock:Clock,reset:Reset,redirect:U1,first:U3,distance:U3,low:U2,high:U2,types:U2)
 -> (busy:U1@[],valid:U1@[],lanes:U2@[],row:U2@[]) {
  const C=(const robBits=3,const robSize=8,const commitWidth=2,const renameWidth=2,const rabWidth=2,const rabSize=8,const vtypeBufferSize=4)
  mut writes:[2]U2=nil
  writes[0]=if low>2 {0} else {low}
  writes[1]=if high>2 {0} else {high}
  const q=w<C>(clock,reset,redirect,first,last=(first+distance)#[0..+3],writes,types,clear=0)
  busy=q.busy
  valid=q.valid
  lanes=q.lanes
  row=if q.valid!=0 {q.row#[0..+2]} else {0}
}""",
    )


def replay(src, work, index=None):
    text = read(src, "LoadQueueReplay")
    rtl = module(text, "LoadQueueReplay")
    ref = (
        module(text, "AgeDetector")
        + """module Ref(input clock,reset,input [2:0] first,ready,kill,
       input [17:0] arrivals,slots,input [5:0] deq,eligible,urgent,live,
       output [5:0] chosen,offer,output [2:0] advance,valid,output [11:0] cold);
    wire io_ldWbPtr_flag=0;
    wire [2:0] io_ldWbPtr_value=first;
    wire [5:0] s0_loadFreeSelMask_next_r=deq;
"""
    )
    # Slots denote resident loads in the circular interval [first, first+8).
    for i in range(6):
        ref += f"""
    wire [2:0] uop_{i}_lqIdx_value=slots[{3 * i}+:3];
    wire uop_{i}_lqIdx_flag=uop_{i}_lqIdx_value < first;
    wire allocated_{i}=live[{i}],replayEligible_{i}=eligible[{i}] & ~reset,blocking_{i}=0;
    wire [6:0] cause_{i}={{urgent[{i}],6'h0}};
    wire _s0_tlbHintWakeMask_WIRE_{i}=0;
"""
    for j in range(3):
        ref += f"wire [5:0] s0_loadEnqFireMask_{j}=arrivals[{6 * j}+:6];\n"
    names = """_GEN_101 _oldestPtrExt_new_ptr_T_7 _oldestPtrExt_new_ptr_T_13 _oldestPtrExt_new_ptr_T_19
      _s0_oldestMatchMaskVec_T_82 s0_loadLowerPriorityReplaySelMask s0_loadNormalReplaySelMask"""
    ref += wires(
        rtl, " ".join("_s0_remPriorityReplaySelVec_T" + suffix for suffix in ("", "_1", "_5", "_6", "_10", "_11"))
    )
    ref += wires(rtl, names)
    for i in range(6):
        ref += wires(rtl, f"_s0_oldestMatchMaskVec_T_{13 + 16 * i} s0_oldestMatchMaskVec_{i}_0")
    # A bank has its own detector, counters and S1 register. Project
    # each bank separately without constraining any of the shared inputs.
    impl = REPLAY_IMPL
    if index is not None:
        for j in range(3):
            if j != index:
                ref += f"""
    assign chosen[{2 * j}+:2]=0;
    assign offer[{2 * j}+:2]=0;
    assign valid[{j}]=0;
    assign advance[{j}]=0;
    assign cold[{4 * j}+:4]=0;
"""
        impl = impl.replace(
            "for j in 0..<3",
            f"""chosen=0
  offer=0
  valid=0
  advance=0
  cold=0
  for j in {index}..<{index + 1}""",
        )
    for j in range(3) if index is None else (index,):
        suffix = f"_{j}" if j else ""
        out = f"ageOldest_age{suffix}_io_out_layerCapture"
        held = f"s1_oldestSel_{j}_bits_r"
        pending = f"s1_oldestSel_{j}_valid_r"
        grant = f"s1_can_go_{j}"
        age = unique(r"^  AgeDetector ageOldest_age" + suffix + r" \(.*?^  \);", rtl)[0]
        ref += f"""
    wire [1:0] {out};
    wire io_replay_{j}_ready=ready[{j}],s1_needFlush{suffix}=kill[{j}];
    wire io_replay_{j}_valid_0;
    reg [5:0] {held};
    reg {pending},lastReplay_{j};
    reg [3:0] coldCounter_{j};
"""
        ref += wires(
            rtl,
            f"""ageOldest{suffix}_valid_layerCapture s0_remOldestSelVec_{j} issOldestValid{suffix}
              oldestSel{suffix} oldest{suffix}_valid s1_flushed{suffix} _lastReplay_WIRE_{j} {grant}""",
        )
        ref += unique(f"assign io_replay_{j}_valid_0 = [^;]+;", rtl)[0]
        ref += age
        count = unique(rf"coldCounter_{j} <=\s*lastReplay_{j}[^;]+;", rtl)[0]
        update = unique(rf"if \({grant} \| _lastReplay_WIRE_{j}\)\s*{pending} <= [^;]+;", rtl)[0]
        ref += f"""
    always @(posedge clock) begin
      {unique(f"lastReplay_{j} <= [^;]+;", rtl)[0]}
      if(reset) begin
        {unique(f"coldCounter_{j} <= 4'h0;", rtl)[0]}
        {unique(f"{pending} <= 1'h0;", rtl)[0]}
      end else begin
        {count}
        {update}
      end
      if ({grant}) {unique(held + " <= [^;]+;", rtl)[0]}
    end
    assign cold[{4 * j}+:4]=coldCounter_{j};
    assign valid[{j}]=io_replay_{j}_valid_0;
    assign advance[{j}]={grant};
    assign chosen[{2 * j}+:2]={grant}?oldestSel{suffix}:0;
    assign offer[{2 * j}+:2]=valid[{j}]?{{{held}[{j + 3}],{held}[{j}]}}:0;
"""
    return defaults(src, ref) + "endmodule", impl


REPLAY_IMPL = """const bank=import("../../mem/pyrope2/ReplayBank.ReplayBank")
pub mod Check(clock:Clock,reset:Reset,first:U3,ready:U3,kill:U3,arrivals:U18,slots:U18,deq:U6,eligible:U6,urgent:U6,live:U6)
 -> (chosen:U6@[],offer:U6@[],advance:U3@[],valid:U3@[],cold:U12@[]) {
  for j in 0..<3 {
    mut enq:[3]U2=nil
    mut where:[2]U3=nil
    for k in 0..<3 {
      enq[k]=(arrivals#[6*k+j+3]<<1)|arrivals#[6*k+j]
    }
    for k in 0..<2 {
      where[k]=slots#[3*(j+k*3)..+3]
    }
    const b=bank<N=2,E=3,L=8>(clock,reset,enq,slots=where,first,kill=kill#[j],ready=ready#[j],
        allocated=(live#[j+3]<<1)|live#[j],deq=(deq#[j+3]<<1)|deq#[j],
        eligible=if reset {0} else {(eligible#[j+3]<<1)|eligible#[j]},urgent=(urgent#[j+3]<<1)|urgent#[j])
    chosen#[2*j..+2]=b.chosen
    offer#[2*j..+2]=b.offer
    advance#[j]=b.advance
    valid#[j]=b.valid
    cold#[4*j..+4]=b.cold
  }
}"""


def drive(pair, pins, fixed):
    # Specialize only shared external inputs. Preserve every observed output.
    sv, prp = pair
    ports = []
    for name, width in pins.items():
        if name not in fixed:
            ports.append(f"input [{width - 1}:0] {name}")
    body = unique(r"module Ref\(.*?(output .*?)\);", sv)[1]
    sv = sv.replace("module Ref(", "module DUT(")
    ties = "".join(f".{key}({pins[key]}'d{val})," for key, val in fixed.items())
    sv += (
        "\nmodule Ref(input clock,reset,"
        + ",".join(ports)
        + ","
        + body
        + ");\nDUT dut("
        + ties
        + ".*);\nendmodule\n"
    )
    constants = ""
    for key, val in fixed.items():
        field = f",{key}:U{pins[key]}"
        if prp.count(field) != 1:
            raise ValueError(f"changed driver port {key}")
        prp = prp.replace(field, "")
        constants += f"  const {key}:U{pins[key]}={val}\n"
    return sv, prp.replace(") {\n", ") {\n" + constants, 1)


def burst(src, work):
    # All banks populated. Interleave independent one-hot candidates
    # with bubbles and allow a sustained run past the limiter threshold.
    return drive(
        replay(src, work),
        {
            "first": 3,
            "ready": 3,
            "kill": 3,
            "arrivals": 18,
            "slots": 18,
            "deq": 6,
            "eligible": 6,
            "urgent": 6,
            "live": 6,
        },
        {"first": 0, "ready": 7, "kill": 0, "arrivals": 0, "slots": 0, "deq": 0, "urgent": 0, "live": 63},
    )


def wrapped(src, work):
    return drive(
        recovery(src, work),
        {"redirect": 1, "first": 3, "distance": 3, "low": 2, "high": 2, "types": 2},
        {"first": 1, "distance": 7},
    )


def sustained(src, work):
    # One request per bank each cycle, with arbitrary high/low row.
    # Check the first pause, wrap to zero and restart, on all banks.
    sv, prp = burst(src, work)
    sv = sv.replace("input [5:0] eligible,output", "input [2:0] upper,output").replace(
        "DUT dut(", "wire [5:0] eligible={upper,~upper};\nDUT dut("
    )
    prp = prp.replace("eligible:U6", "upper:U3").replace(
        "  const first:", "  const eligible:U6=(upper<<3)|(upper^7)\n  const first:"
    )
    return sv, prp


def trim(src, work):
    rob = module(read(src, "Rob"), "Rob")
    update = unique(
        r"if \(downgradeToFormer_layerCapture\) begin\s*robEntries_0_entryPairType <= 2'h0;\s*(if [^;]+;\s*else if [^;]+;)",
        rob,
    )[1]
    update = update.replace("robEntries_0_realDestSize <=", "writes =")
    signals = wires(rob, "_GEN_15 redirectFlushesLatterOnly downgradeToFormer_layerCapture _GEN_96")
    return (
        f"""module Ref(input redirect,former,selfFlush,complexWrite,input [2:0] id,input [1:0] kind,
    input [3:0] count,output reg [3:0] writes);
    wire in_redirect_valid=redirect,in_redirect_bits_robIdx_isFormer=former,in_redirect_bits_level=selfFlush;
    wire [2:0] in_redirect_bits_robIdx_value=id;
    wire robEntries_0_complexSlotHasDest=complexWrite;
    wire [1:0] robEntries_0_entryPairType=kind;
    wire [3:0] robEntries_0_realDestSize=count;
    {signals}
    always_comb begin
      writes=count;
      if(downgradeToFormer_layerCapture) begin
        {update}
      end
    end
    endmodule""",
        """const b=import("../../backend/pyrope2/RobEntries")
pub comb Check(redirect:U1,former:U1,selfFlush:U1,complexWrite:U1,id:U3,kind:U2,count:U4)->(writes:U4) {
  writes=b.surviving<W=4>(count,kind,complexWrite,drop=U1(redirect!=0 and former!=selfFlush and id==0)).writes
}
""",
    )


CASES = {
    **{
        f"{prefix}{i}": (
            3,
            f"Replay bank {i} with arbitrary age, priority, ready, kill and deallocation inputs",
            depth,
            partial(replay, index=i),
        )
        for prefix, depth in (("bank", 10), ("deep", 18))
        for i in range(3)
    },
    "trim": (1, "Compressed ROB surviving destinations after redirect", 0, trim),
    "sustained": (3, "Continuous three-bank replay with variable rows through cooldown and restart", 21, sustained),
    "burst": (3, "Three ready replay banks, arbitrary eligible masks, all slots at frontier", 21, burst),
    "wrapped": (1, "Full wrapped ROB walk with both consumers, arbitrary redirect and row metadata", 12, wrapped),
    "replay": (
        3,
        "Six replay entries, all three S0 age/priority banks through S1 handshake and cooldown",
        18,
        replay,
    ),
    "prefix": (3, "Three replay banks through S1, initial window", 6, replay),
    "initial": (1, "Connected ROB walk and both consumers through the first drain window", 6, recovery),
    "recovery": (1, "ROB, RenameBuffer and VTypeBuffer walk, without snapshots or pending commits", 12, recovery),
    "stores": (9, "SQ force to Sbuffer pressure, flush FSM and selected victim eligibility", 12, stores),
    "tuned": (9, "SQ to Sbuffer control with runtime threshold two", 12, tuned),
    "walk": (1, "8-entry ROB walk address, valid and busy, independent RAB and VType completion", 12, walk),
}


if __name__ == "__main__":
    main(CASES, __doc__)
