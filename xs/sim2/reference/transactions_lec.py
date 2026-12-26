"""Check XiangShan rename snapshots, outstanding stores and load replay against reduced RTL."""

from connected_lec import unique, wires
from reduced_lec import attach, main, module, read


def slots(src, work):
    ref = module(read(src, "LoadQueueReplay"), "BitMapFreeList")
    return (
        ref
        + """module Ref(input clock,reset,input [5:0] free,input [1:0] count,output [8:0] chosen);
    BitMapFreeList dut(.clock(clock),.reset(reset),.io_freeBitmap(free),.io_allocateCount(count),
      .io_allocateSlot_0(chosen[2:0]),.io_allocateSlot_1(chosen[5:3]),.io_allocateSlot_2(chosen[8:6]));
    endmodule""",
        """const s=import("../../mem/pyrope2/ReplaySlots.ReplaySlots")
pub mod Check(clock:Clock,reset:Reset,free:U6,count:U2)->(chosen:U9@[]) {
  const q=s<N=6,W=3>(clock,reset,free,count)
  for i in 0..<3 { chosen#[3*i..+3]=q.slots[i] }
}""",
    )


def rab(src, work):
    rtl = read(src, "Rob")
    body = module(rtl, "RenameBuffer")
    # Export internal indices without changing pointer or snapshot logic.
    body = body.replace("module RenameBuffer(", "module RenameBuffer(output [2:0] head,tail,cursor,output drained,")
    body = body.replace(
        "endmodule",
        """assign drained=_valid_T_2 & specialWalkEndNext; assign head=deqPtrVec_0_value;
      assign tail=enqPtrVec_0_value;
      assign cursor=walkPtr_value;
      endmodule""",
    )
    pins = {
        "clock": "clock",
        "reset": "reset",
        "in_redirect": "redirect",
        "in_snpt_snptEnq": "push",
        "in_snpt_snptDeq": "pop",
        "in_snpt_useSnpt": "restore",
        "in_snpt_snptSelect": "sel",
        "in_fromRob_commitSize": "commit",
        "in_fromRob_walkSize": "walk",
        "in_fromRob_walkEnd": "last",
        "in_status_commitEnd": "commitDone",
        "in_status_walkEnd": "walkDone",
        "out_commits_isCommit": "committing",
        "out_commits_isWalk": "walking",
        "in_canEnq": "ready",
        "in_canEnqForDispatch": "dispatch",
        "drained": "drained",
        "head": "head",
        "tail": "tail",
        "cursor": "cursor",
    }
    for i in range(2):
        pins[f"in_snpt_flushVec_{i}"] = f"drop[{i}]"
        pins[f"in_req_{i}_valid"] = f"alloc[{i}]"
        pins[f"in_req_{i}_bits_rfWen"] = "1'b1"
        for key in ("walk", "commit"):
            pins[f"out_commits_{key}Valid_{i}"] = f"{key}s[{i}]"
    ref = (
        module(rtl, "SnapshotGenerator")
        + body
        + """module Ref(input clock,reset,redirect,push,pop,restore,sel,last,
       input [1:0] alloc,drop,input [2:0] commit,walk,
       output [2:0] head,tail,cursor,output drained,output committing,walking,walkDone,commitDone,ready,dispatch,
       output [1:0] commits,walks);
"""
    )
    return (
        ref + attach("RenameBuffer", body, pins) + "endmodule",
        """const rab=import("../../backend/pyrope2/RabControl.RabControl")
pub mod Check(clock:Clock,reset:Reset,redirect:U1,push:U1,pop:U1,restore:U1,sel:U1,last:U1,
  alloc:U2,drop:U2,commit:U3,walk:U3)->(head:U3@[],tail:U3@[],cursor:U3@[],drained:U1@[],committing:U1@[],walking:U1@[],
  walkDone:U1@[],commitDone:U1@[],ready:U1@[],dispatch:U1@[],commits:U2@[],walks:U2@[]) {
  const C=(const snapshots=2,const rabSize=8,const rabWidth=2,const renameWidth=2)
  const q=rab<C>(clock,reset,redirect,commit,walk,last,added=alloc#[0]+alloc#[1],
      control=(enq=push,deq=pop,useSaved=restore,select=sel,flush=drop))
  head=q.head
  tail=q.tail
  cursor=q.cursor
  drained=q.drained
  committing=q.committing
  walking=q.walking
  walkDone=q.walkDone
  commitDone=q.commitDone
  ready=q.ready
  dispatch=q.dispatch
  commits=q.commits
  walks=q.walks
}""",
    )


def stores(src, work):
    sb = module(read(src, "Sbuffer"), "Sbuffer")
    ref = """module Ref(input clock,reset,send,done,replay,input [1:0] victim,completed,rejected,
     input [3:0] allocate,second,older,other,output [3:0] live,flight,blocked,waiting,retry);
    wire io_dcache_main_pipe_hit_resp_valid=done,io_dcache_replay_resp_valid=replay;
    wire [1:0] _layerCapture_7=completed,_layerCapture_8=rejected,sbuffer_out_s0_evictionIdx_layerCapture=victim;
    wire [3:0] sameBlockInflightMask=older,sameBlockInflightMask_1=other;
    wire sbuffer_out_s0_fire=send,accessValid_layerCapture=1,accessValid_1_layerCapture=1;
    wire canMerge_0_layerCapture=0,canMerge_1_layerCapture=0;
"""
    for i in range(4):
        suffix = f"_{i}" if i else ""
        layer = f"_{i - 1}" if i else ""
        entry = f"stateVec_{i}"
        older = f"_stateVec_{i}_w_sameblock_inflight_T"
        count = f"missqReplayCount_{i}"
        ack = "_GEN" if not i else f"_GEN_{i - 1}"
        ref += f"""
    reg {entry}_state_valid,{entry}_state_inflight,{entry}_w_timeout,{entry}_w_sameblock_inflight,last_REG{suffix};
    reg [1:0] r{suffix};
    reg [3:0] waitInflightMask_{i};
    reg [4:0] {count};
    wire _layerCapture{layer}=allocate[{i}], _layerCapture_{i + 3}=second[{i}];
"""
        ref += wires(sb, f"{ack} _GEN_{i + 3} _GEN_{7 + 2 * i} _GEN_{15 + i} _GEN_{23 + i} {older} {older}_1")
        if i < 3:
            ref += wires(sb, f"missqReplayTimeOutMask_{i}")
        else:
            last = unique(r"\| (missqReplayCount_3\[4\] & stateVec_3_w_timeout);", sb)[1]
            ref += f"wire missqReplayTimeOutMask_3={last};"
        update = unique(rf"^      {entry}_state_valid <=\n.*?{entry}_w_sameblock_inflight <=\n[^;]+;", sb)[0]
        reset = unique(rf"^      {entry}_state_valid <= 1'h0;.*?{entry}_w_sameblock_inflight <= 1'h0;", sb)[0]
        timer = unique(rf"^      if \({entry}_w_timeout & {entry}_state_inflight.*?{count} <= 5'h0;", sb)[0]
        mask = unique(
            rf"^    if \(~accessValid_1_layerCapture \| canMerge_1_layerCapture\n        \| ~\(_layerCapture_{i + 3} & {older}_1\)\) begin.*?waitInflightMask_{i} <= sameBlockInflightMask_1;",
            sb,
        )[0]
        ref += f"""
    always @(posedge clock) begin
      {mask}
      if(io_dcache_main_pipe_hit_resp_valid) {unique(rf"^      r{suffix} <= _layerCapture_7;", sb)[0]}
      if(reset) begin
        {reset}
        {unique(rf"^      last_REG{suffix} <= 1'h0;", sb)[0]}
        {unique(rf"^      {count} <= 5'h0;", sb)[0]}
      end else begin
        {unique(rf"^      last_REG{suffix} <= io_dcache_main_pipe_hit_resp_valid;", sb)[0]}
        {update}
        {timer}
      end
    end
    assign live[{i}]={entry}_state_valid;
    assign flight[{i}]={entry}_state_inflight;
    assign waiting[{i}]={entry}_w_timeout;
    assign blocked[{i}]={entry}_w_sameblock_inflight;
    assign retry[{i}]=missqReplayTimeOutMask_{i};
"""
    return (
        ref + "endmodule",
        """const s=import("../../mem/pyrope2/StoreFlight.StoreFlight")
pub mod Check(clock:Clock,reset:Reset,send:U1,done:U1,replay:U1,victim:U2,completed:U2,rejected:U2,
  allocate:U4,second:U4,older:U4,other:U4)->(live:U4@[],flight:U4@[],waiting:U4@[],blocked:U4@[],retry:U4@[]) {
  const q=s<N=4>(clock,reset,send,done,replay,victim,completed,rejected,allocate,second,older,other)
  live=q.live
  flight=q.flight
  waiting=q.waiting
  blocked=q.blocked
  retry=q.retry
}""",
    )


def wake(src, work):
    rtl = module(read(src, "LoadQueueReplay"), "LoadQueueReplay")
    history = ["loadWakeup" + s + "_delayed" for s in ("", "Prev", "PrevPrev")]
    ref = """module Ref(input clock,reset,fill,forwarded,split,active,last,hint,keyword,
      input [3:0] source,incoming,saved,hintId,output sleep,wake);
    wire [3:0] io_loadWakeup_0_bits_mshrId=source,io_enq_0_bits_rep_info_mshr_id=incoming,io_l2_hint_0_bits_sourceId=hintId;
    wire [4:0] missMSHRId_0={1'b0,saved};
    wire io_loadWakeup_0_valid=fill,io_enq_0_bits_rep_info_full_fwd=forwarded,io_enq_0_bits_rep_info_rep_from_unalign_head=split;
    wire allocated_0=active,io_l2_hint_0_valid=hint,io_l2_hint_0_bits_isKeyword=keyword,dataInLastBeatReg_0=last,blocking_0=1;
    wire [6:0] cause_0=7'h40;
    reg l2HintLastBeatUnblock;
"""
    for name in history:
        ref += f"reg {name}_valid_REG; reg [3:0] {name}_bits_r_mshrId;\n"
    ref += wires(rtl, "_GEN_38 _GEN_39 _l2HintUnblockCount_matchVec_T l2HintMatchThisCycle _blocking_T_15")
    # Project the D-cache miss arm of the resident blocking mux.
    unblock = unique(
        r": (~\(l2HintMatchThisCycle\s+& [^;]*?l2HintLastBeatUnblock\))\s+& \(cause_0\[6\]\s+\? ([^:]*?& blocking_0)\s+:",
        rtl,
    )
    ref += f"assign sleep=_blocking_T_15; assign wake=~({unblock[1]} & {unblock[2]});\n"
    ref += "always @(posedge clock) begin\n"
    ref += unique(
        r"^    if \(io_loadWakeup_0_valid\)\n      loadWakeup_delayed_bits_r_mshrId <= .*?loadWakeupPrevPrev_delayed_bits_r_mshrId <= [^;]+;",
        rtl,
    )[0]
    regs = [n + "_valid_REG" for n in history] + ["l2HintLastBeatUnblock"]
    ref += "\nif(reset) begin\n"
    for reg in regs:
        ref += unique(r"^      " + reg + r" <= 1'h0;", rtl)[0]
    ref += "\nend else begin\n"
    for reg in regs:
        ref += unique(r"^      " + reg + r" <=(?! 1'h0)[^;]+;", rtl)[0]
    return (
        ref + "\nend end endmodule",
        """const w=import("../../mem/pyrope2/ReplayWake.ReplayWake")
pub mod Check(clock:Clock,reset:Reset,fill:U1,forwarded:U1,split:U1,active:U1,last:U1,hint:U1,keyword:U1,
  source:U4,incoming:U4,saved:U4,hintId:U4)->(sleep:U1@[],wake:U1@[]) {
  const q=w<B=4>(clock,reset,fill,forwarded,split,active,last,hint=hint & U1(hintId==saved),keyword,source,incoming,saved)
  sleep=q.sleep
  wake=q.wake
}""",
    )


def redirect_path(src, work, restore):
    # Clock a pair of checkpoints, then return to one of them with an
    # arbitrary pending commit count. Observe all pointers through drain.
    ref, prp = rab(src, work)
    ref = ref.replace("module Ref(", "module DUT(")
    ref += """
module Ref(input clock,reset,sel,input [1:0] alloc,input [2:0] pending,amount,
  output [2:0] head,tail,cursor,output drained,output committing,walking,walkDone,commitDone,ready,dispatch,
  output [1:0] commits,walks);
  reg [3:0] cycle;
  always @(posedge clock) cycle<=reset?0:cycle+1'b1;
  DUT dut(.push(cycle==1 || cycle==2),.pop(1'b0),.redirect(cycle==3),
    .commit(cycle==3?pending:3'b0),.walk(cycle==5?amount:3'b0),.last(cycle==6),
    .alloc(cycle<3?alloc:2'b0),.drop(cycle==3?2'b11:2'b0),.restore(1'bRESTORE),.*);
endmodule""".replace("RESTORE", str(restore))
    prp = prp.replace(
        "reset:Reset,redirect:U1,push:U1,pop:U1,restore:U1,sel:U1,last:U1,\n  alloc:U2,drop:U2,commit:U3,walk:U3",
        "reset:Reset,sel:U1,alloc:U2,pending:U3,amount:U3",
    )
    prp = prp.replace(
        "  const C=",
        """  reg cycle:U4:[reset_pin=reset]=0
  const push=U1(cycle==1 or cycle==2)
  const pop:U1=0
  const redirect=U1(cycle==3)
  const restore:U1=RESTORE
  const drop:U2=if cycle==3 {3} else {0}
  const commit:U3=if cycle==3 {pending} else {0}
  const walk:U3=if cycle==5 {amount} else {0}
  const last=U1(cycle==6)
  const C=""".replace("RESTORE", str(restore)),
    )
    prp = prp.replace("added=alloc#[0]+alloc#[1]", "added=if cycle<3 {alloc#[0]+alloc#[1]} else {0}").replace(
        "  head=q.head", "  wrap cycle+=1\n  head=q.head"
    )
    return ref, prp


def advance(src, work):
    # Cut the ten state registers on both sides. Pointer and slot
    # encodings are bounded to 0..5, as in the six-entry circular queue.
    rtl = module(read(src, "LoadQueueReplay"), "BitMapFreeList")
    text = unique(r"^  wire \[3:0\] _GEN =.*?(?=^  always @\(posedge clock\))", rtl)[0]
    body = unique(r"^    else begin\n(      if \(refillReq_2 .*?)^    end\n  end // always @", rtl)[1]
    regs = [f"allocateWindow_{i}" for i in range(6)] + [
        "headPtr_value",
        "tailPtr_value",
        "windowCount",
        "reservedMask",
    ]
    ref = """module Ref(input [17:0] window,input [2:0] head,tail,used,input [5:0] reserved,free,input [1:0] count,
      output [8:0] chosen,output reg [17:0] updates,output reg [2:0] nextHead,nextTail,nextCount,output reg [5:0] nextMask);
    wire [5:0] io_freeBitmap=free;
    wire [1:0] io_allocateCount=count;
"""
    out = [f"updates[{3 * i}+:3]" for i in range(6)] + ["nextHead", "nextTail", "nextCount", "nextMask"]
    inputs = [f"window[{3 * i}+:3]" for i in range(6)] + ["head", "tail", "used", "reserved"]
    default = ""
    for i, (name, pin, result) in enumerate(zip(regs, inputs, out, strict=True)):
        width = 6 if name == "reservedMask" else 3
        ref += f"wire [{width - 1}:0] {name}={pin}" + ("%6" if i < 8 else "") + ";\n"
        default += f"{result}={name};\n"
        assert name + " <=" in body
        body = body.replace(name + " <=", result + " =")
    ref += text + "always_comb begin\n" + default + body + "end\n"
    for i in range(3):
        pick = unique(f"assign io_allocateSlot_{i} = ([^;]+);", rtl)[1]
        ref += f"assign chosen[{3 * i}+:3]={pick};\n"
    return (
        ref + "endmodule",
        """const pool=import("../../mem/pyrope2/ReplaySlots")
pub comb Check(window:U18,head:U3,tail:U3,used:U3,reserved:U6,free:U6,count:U2)
 ->(chosen:U9,updates:U18,nextHead:U3,nextTail:U3,nextCount:U3,nextMask:U6) {
  mut ids:[6]U3=nil
  for i in 0..<6 {ids[i]=window#[i*3..+3]%6}
  const q=pool.advance<N=6,W=3>(window=ids,head=head%6,tail=tail%6,used,reserved,free,count)
  for i in 0..<6 {updates#[3*i..+3]=q.nextWindow[i]}
  for i in 0..<3 {chosen#[3*i..+3]=q.slots[i]}
  nextHead=q.nextHead
  nextTail=q.nextTail
  nextMask=q.nextMask
  nextCount=q.nextCount
}""",
    )


def allocate(src, work):
    rtl = read(src, "LoadQueueReplay")
    pool = module(rtl, "BitMapFreeList").replace(
        "module BitMapFreeList(", "module BitMapFreeList(output [2:0] available,"
    )
    pool = pool.replace("endmodule", "assign available=windowCount; endmodule")
    replay = module(rtl, "LoadQueueReplay")
    rank = unique(
        r"^  reg  \[2:0\]  casez_tmp_2;\n  always_comb begin\n    casez \(_GEN_0 \+ _GEN\).*?^  end // always_comb",
        replay,
    )[0]
    masks = unique(r"^  wire \[7:0\]  _s0_loadEnqFireMask_T = .*?s0_loadEnqFireMask_2 =[^;]+;", replay)[0]
    inst = unique(r"^  BitMapFreeList LoadQueueReplayFreelist \(.*?^  \);", replay)[0]
    # Chisel requires each valid allocation to have a cached candidate.
    # Present arbitrary requests and qualify them by rank at the boundary.
    ref = (
        pool
        + """module Ref(input clock,reset,input [2:0] requests,input [5:0] free,output [17:0] arrivals);
      wire [2:0] available;
      wire [5:0] _io_replayAllocate_T=~free;
      wire [2:0] _LoadQueueReplayFreelist_io_allocateSlot_0,_LoadQueueReplayFreelist_io_allocateSlot_1,_LoadQueueReplayFreelist_io_allocateSlot_2;
      wire io_alloc_0_valid=requests[0] && available!=0;
      wire io_alloc_1_valid=requests[1] && available>{2'b0,requests[0]};
      wire io_alloc_2_valid=requests[2] && available>({2'b0,requests[0]}+{2'b0,requests[1]});
"""
    )
    ref += wires(replay, "_GEN _GEN_0 io_allocIndex_1_0") + "\n" + rank + "\n" + masks + "\n"
    ref += inst.replace("Freelist (", "Freelist (.available(available),")
    ref += "assign arrivals={s0_loadEnqFireMask_2,s0_loadEnqFireMask_1,s0_loadEnqFireMask_0}; endmodule"
    return (
        ref,
        """const a=import("../../mem/pyrope2/ReplaySlots.Allocate")
pub mod Check(clock:Clock,reset:Reset,requests:U3,free:U6)->(arrivals:U18@[]) {
  const q=a<N=6,W=3>(clock,reset,requests,free)
  for i in 0..<3 {arrivals#[6*i..+6]=q.inserted[i]}
}""",
    )


CASES = {
    "allocate": (3, "Replay slot window, allocation rank and S0 arrival masks for all three ports", 5, allocate),
    "advance": (3, "Replay allocator next state and all three candidates at arbitrary valid indices", 0, advance),
    "saved": (
        1,
        "Restore either saved allocation pointer and walk entries while commits wait",
        14,
        lambda s, w: redirect_path(s, w, 1),
    ),
    "drain": (
        1,
        "Special walk from commit pointer without snapshot then drain ROB destinations",
        14,
        lambda s, w: redirect_path(s, w, 0),
    ),
    "launch": (3, "Replay allocator initial candidates and first refill", 4, slots),
    "flight": (9, "Four store slots with outstanding completions and conflicts", 8, stores),
    "wake": (3, "Miss wakeup history, delayed split head, forwarded data and both keyword orders", 10, wake),
    "stores": (
        9,
        "Four store slots, two allocations, outstanding conflicts, tagged completion and miss replay timer",
        21,
        stores,
    ),
    "pool": (3, "Replay slot candidates through first refill", 6, slots),
    "prefix": (1, "RenameBuffer with snapshots and pending commits through early redirects", 6, rab),
    "rab": (
        1,
        "RenameBuffer with two pointer snapshots, pending commits, special walks and nested redirects",
        9,
        rab,
    ),
    "slots": (3, "All three candidate indices from the six-entry replay allocation window", 10, slots),
}

if __name__ == "__main__":
    main(CASES, __doc__)
