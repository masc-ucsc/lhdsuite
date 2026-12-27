"""Additional XiangShan datapath checks for lec_sweep --extensions."""

import mmu_lec


def fixed(name, rtl):
    """Compose the stock EX0 and EX1 cones for one valid VIAlu transaction."""
    size = int(name.split("_")[-1])
    _, inputs, _ = mmu_lec.interface((rtl / "Adder.sv").read_text(), "Adder")
    shared = {"in_data_vs2": "a", "in_data_vs1": "b", "in_ctrl_isSigned": "sign"}
    for bits in (8, 16, 32, 64):
        shared[f"in_ctrl_sel{bits}"] = f"1'b{int(bits == size)}"
    adder = {pin: "1'b0" for pin in inputs}
    adder.update(shared, in_ctrl_isSub="sub|~satOp", in_ctrl_vm="1'b1")
    fix = dict(
        shared,
        in_ctrl_isSat="satOp",
        in_ctrl_isMaxMin="~satOp",
        in_ctrl_isMax="maxOp",
        out_res_vd="result[63:0]",
        out_res_vxsat="result[71:64]",
    )
    nets = ["adder", "lt", "vxsatAdder", "upOverflowUnSign", "downOverflowSign"]
    for pin in nets:
        adder["out_mid_" + pin] = pin
        fix["in_adderData_" + pin] = pin

    def instance(cell, pins):
        return cell + " dut" + cell + "(" + ",".join(f".{k}({v})" for k, v in pins.items()) + ");\n"

    ref = (
        "wire [63:0] adder;\nwire [7:0] "
        + ",".join(nets[1:])
        + ";\n"
        + instance("Adder", adder)
        + instance("FixPoint", fix)
    )
    body = f"""  const lane = alu.fixed(a,b,size={size.bit_length() - 4},signedOp=sign,subtract=sub,limit=satOp,maximum=maxOp)
  result = (lane.clamped << 64) | lane.data"""
    return {"a": 64, "b": 64, "sign": 1, "sub": 1, "satOp": 1, "maxOp": 1}, 72, 0, ref, body


CASES = {f"FixPoint_{w}": fixed for w in (8, 16, 32, 64)}


def average(name, rtl):
    size = int(name.split("_")[-1])
    _, inputs, _ = mmu_lec.interface((rtl / "Adder.sv").read_text(), "Adder")
    pins = {key: "1'b0" for key in inputs}
    pins.update(
        in_data_vs2="a",
        in_data_vs1="b",
        in_ctrl_isSigned="sign",
        in_ctrl_isSub="sub",
        in_ctrl_vm="1'b1",
        in_vxrm_bits="mode",
        out_res_avg="result",
    )
    pins["in_ctrl_sel" + str(size)] = "1'b1"
    ref = "Adder dut(" + ",".join(f".{k}({v})" for k, v in pins.items()) + ");"
    body = f"  result=alu.average(a,b,size={size.bit_length() - 4},signedOp=sign,subtract=sub,vxrm=mode)"
    return {"a": 64, "b": 64, "sign": 1, "sub": 1, "mode": 2}, 64, 0, ref, body


CASES.update({f"Average_{w}": average for w in (8, 16, 32, 64)})


def reservation(name, rtl):
    """Cut MainPipe at the accepted S3 command and physical invalidate inputs."""
    import re

    stock = (rtl / "MainPipe.sv").read_text()

    def extract(pattern):
        return re.search(pattern, stock, re.DOTALL)[0]

    ref = (
        """
wire s3_lr=load, s3_sc=store & ~load, s3_valid=1'b1, s3_can_do_amo=1'b1;
wire [47:0] s3_req_addr={line,6'h0};
"""
        + extract(r"reg  \[5:0\]\s+lrsc_count;.*?reg  \[47:0\]\s+lrsc_addr;")
        + """
reg io_block_lr_last_REG;
"""
        + extract(r"wire\s+_GEN_5 = s3_valid.*?;")
        + extract(r"wire\s+_GEN_6 = s3_can_do_amo.*?;")
        + """
always @(posedge clock) begin
  if (reset) begin
    lrsc_count <= 6'h0;
    io_block_lr_last_REG <= 1'h0;
  end else begin
"""
        + extract(r"if \(_GEN_5\)\s+lrsc_count <=.*?lrsc_count - 6'h1\);")
        + extract(r"io_block_lr_last_REG <= \|lrsc_count;")
        + """
  end
"""
        + extract(r"if \(_GEN_5 & _GEN_6\)\s+lrsc_addr <= .*?;")
        + """
end
assign result={io_block_lr_last_REG,lrsc_valid,lrsc_valid & (lrsc_addr==s3_req_addr)};
"""
    )
    body = """  const lock=monitor.Reservation(clock,reset,block=line,lr=load,sc=store,invalidate=io_invalid_resv_set,victim=0,evict=0)
  result=(lock.blocked << 2) | (lock.active << 1) | lock.hit"""
    return (
        {"line": 42, "load": 1, "store": 1, "io_invalid_resv_set": 1},
        3,
        (68 if name == "Reservation" else 10),
        ref,
        body,
    )


CASES["Reservation"] = reservation
CASES["Reservation10"] = reservation


def trigger(name, rtl):
    if name == "TselectModule":
        ref = "TselectModule dut(.clock(clock),.reset(reset),.w_wen(wr),.w_wdata(data),.rdata(result));"
        return {"wr": 1, "data": 64}, 2, 10, ref, "  result=dbg.Select(clock,reset,write=wr,data)"
    # mcontrol6 in M-mode. The other formats and debug-mode writes are
    # separate functions and outside this check.
    ref = """Trigger1_Tdata1Module dut(.clock(clock),.reset(reset),.w_wen(wr),
        .w_wdata({4'h6,data}),.canWriteDmode(1'b0),.chainable(chainable),
        .dmodeNextTrigger(1'b0),.rdata(result));"""
    body = """  reg control:U64:[reset_pin=reset]=0xf000000000000000
  result=control
  if wr != 0 {
    control=dbg.legalize(data=0x6000000000000000 | data,chainable)
  }"""
    return {"wr": 1, "data": 60, "chainable": 1}, 64, 10, ref, body


CASES.update({"TselectModule": trigger, "Trigger1_Tdata1Module": trigger})


def memory_trigger(name, rtl):
    store = name.endswith("_3")
    _, ins, _ = mmu_lec.interface((rtl / (name + ".sv")).read_text(), name)
    pins = {key: "1'b0" for key in ins}
    fields = {"addr": 50, "enabled": 4, "matchType": 8, "chain": 4, "access": 4, "stride": 1, "mask": 16}
    body = ["  mut entries:[4]dbg.Entry=nil"]
    csr = "tdataVec_io_fromCsrTrigger_"
    for i in range(4):
        prefix = csr + f"tdataVec_{i}_"
        fields[f"target{i}"] = 64
        pins[prefix + "matchType"] = f"matchType[{2 * i + 1}:{2 * i}]"
        pins[prefix + "chain"] = f"chain[{i}]"
        pins[prefix + ("store" if store else "load")] = f"access[{i}]"
        pins[prefix + "tdata2"] = f"target{i}"
        pins[csr + f"tEnableVec_{i}"] = f"enabled[{i}]"
        body.append(
            f"  entries[{i}]=(address=target{i},enabled=enabled#[{i}],control=(chain#[{i}] << 11) | (matchType#[{2 * i}..+2] << 7) | (access#[{i}] << {int(store)}))"
        )
    pins[csr + "triggerCanRaiseBpExp"] = "1'b1"
    pins["tdataVec_io_fromLoadStore_vaddr"] = "addr"
    pins["tdataVec_io_fromLoadStore_isVectorUnitStride"] = "stride"
    pins["tdataVec_io_fromLoadStore_mask"] = "mask"
    pins["tdataVec_io_toLoadStore_triggerAction"] = "action"
    ref = (
        "wire [3:0] action; "
        + name
        + " dut("
        + ",".join(f".{k}({v})" for k, v in pins.items())
        + "); assign result=action==4'ha;"
    )
    body.append(f"  result=dbg.matches<cfg.standard>(entries,address=addr,access={2 if store else 1},stride,mask)")
    return fields, 1, 0, ref, "\n".join(body)


CASES.update({"MemTrigger": memory_trigger, "MemTrigger_3": memory_trigger})


def scale(name, rtl):
    size = int(name.split("_")[-1])
    _, inputs, _ = mmu_lec.interface((rtl / "Misc.sv").read_text(), "Misc")
    pins = {key: "1'b0" for key in inputs}
    pins.update(
        in_data_vs2="a", in_data_vs1="b", in_ctrl_isSigned="sign", in_vxrm_bits="mode", out_res_scal="result"
    )
    pins["in_ctrl_sel" + str(size)] = "1'b1"
    ref = "Misc dut(" + ",".join(f".{k}({v})" for k, v in pins.items()) + ");"
    body = f"  result=alu.scale(a,b,size={size.bit_length() - 4},signedOp=sign,vxrm=mode)"
    return {"a": 64, "b": 64, "sign": 1, "mode": 2}, 64, 0, ref, body


CASES.update({f"Scaling_{w}": scale for w in (8, 16, 32, 64)})


def store_merge(name, rtl):
    """Cut the stock MissEntry at the byte muxes for valid merge and grant transactions."""
    import re

    source = (rtl / "MissEntry.sv").read_text()
    ref = []
    for lane in range(32):
        lo = lane * 16
        if name == "MergeStore":
            expr = re.search(
                rf"refill_and_store_data_{lane}\s*<=\s*(\{{io_miss_req_pipe_reg_req_store_mask\[.*?\}});",
                source, re.DOTALL,
            )[1]
            ref.append(f"wire [15:0] refill_and_store_data_update_{lane}=prior[{lo+15}:{lo}];")
        else:
            # Compose both accepted 256-bit beats in line order.
            row = f"refill_and_store_data_update_{lane}"
            expr = re.search(rf"wire \[15:0\]\s+{row}_full_wmask\s*=.*?;\s*wire \[15:0\]\s+(_{row}_T_\d+)\s*=.*?;", source, re.DOTALL)
            ref.append(f"wire [15:0] refill_and_store_data_{lane}=value[{lo+15}:{lo}];")
            ref.append(expr[0].replace("io_mem_grant_bits_data", f"beat{lane//16}"))
            expr = expr[1]
        ref.append(f"assign result[{lo+15}:{lo}]={expr};")
    header = """wire [63:0] req_store_mask=mask, io_miss_req_pipe_reg_req_store_mask=mask;
wire [511:0] io_miss_req_pipe_reg_req_store_data=value;
wire [255:0] beat0=prior[255:0], beat1=prior[511:256];
"""
    body = "  result=line.overlay<64>(prior,value,lanes=mask)"
    return {"mask": 64, "prior": 512, "value": 512}, 512, 0, header + "\n".join(ref), body


CASES.update(MergeStore=store_merge, MergeGrant=store_merge)



def load_cancel(name, rtl):
    """Check scalar S3, integer mask and FP bypass cancellation at their RTL boundaries."""
    import re

    if name == "LoadUnitS3Cancel":
        src = (rtl / "LoadUnitS3.sv").read_text()
        ref = re.search(r"wire\s+_cancel_T\s*=[^;]+;", src)[0]
        ref += "\n" + re.search(r"assign io_cancel\s*=[^;]+;", src)[0].replace("io_cancel", "result")
        fields = {"io_pipeIn_valid": 1, "io_pipeIn_bits_unalignHead": 1, "io_unalignTailValid": 1,
                      "io_pipeIn_bits_accessType_instrType": 2, "shouldWakeup": 1}
        body = """  result=wake.reject(valid=io_pipeIn_valid,head=io_pipeIn_bits_unalignHead,
    tail=io_unalignTailValid,scalar=io_pipeIn_bits_accessType_instrType#[0],wake=shouldWakeup)"""
    elif name == "BusyTableCancel":
        src = (rtl / "BusyTable.sv").read_text()
        ref = re.search(r"wire\s+ldCancelMask_ld2Cancel_1\s*=[^;]+;", src)[0]
        ref += "\nassign result=ldCancelMask_ld2Cancel_1;"
        fields = {f"io_ldCancel_{i}_ld2Cancel": 1 for i in range(3)}
        fields.update({f"loadDependency_1_{i}": 2 for i in range(3)})
        body = """  result=wake.cancel<3>(first=0,ld1=0,
    second=loadDependency_1_0#[1] | (loadDependency_1_1#[1] << 1) | (loadDependency_1_2#[1] << 2),
    ld2=io_ldCancel_0_ld2Cancel | (io_ldCancel_1_ld2Cancel << 1) | (io_ldCancel_2_ld2Cancel << 2))"""
    else:
        src = (rtl / "IssuePipeFaluFmul.sv").read_text()
        stage = "ex0" if name.endswith("0") else "ex1"
        prefix = stage + "Deq_bits_"
        idx = prefix + "bypassSource_2_idx"
        fields = {f"in_ldCancel_{i}_ld2Cancel": 1 for i in range(3)}
        fields.update({stage + "Deq_valid": 1, prefix + "fmaSrc3LoadM4": 1, prefix + "fmaSrc3Wait": 2, idx: 4})
        ref = re.search(r"assign " + stage + r"LoadM4Cancel\s*=[^;]+;", src)[0].replace(stage + "LoadM4Cancel", "result")
        if stage == "ex1":
            ref = re.search(r"wire\s+_ex1LoadM4_T\s*=[^;]+;", src)[0] + "\n" + ref
        body = f"""  mut deps:U3=0
  for i in 0..<3 {{
    deps#[i]=U1({idx} == 4+i)
  }}
  const use={stage}Deq_valid & {prefix}fmaSrc3LoadM4 & U1({prefix}fmaSrc3Wait == {1 if stage == 'ex0' else 2})
  result=use & wake.cancel<3>(first=0,ld1=0,second=deps,
    ld2=in_ldCancel_0_ld2Cancel | (in_ldCancel_1_ld2Cancel << 1) | (in_ldCancel_2_ld2Cancel << 2))"""
    return fields, 1, 0, ref, body


CASES.update({k: load_cancel for k in ("LoadUnitS3Cancel", "BusyTableCancel", "FmaCancel0", "FmaCancel1")})


def store_forward(name, rtl):
    """ForwardModule byte-range comparison with independent S2 inputs."""
    import re

    src = (rtl / "ForwardModule.sv").read_text()
    ref = re.search(r"wire\s+s2SafeForward\s*=[^;]+;", src)[0]
    fields = {"s2MultiMatch": 1, "s2SelectDataEntry_vaddr": 4, "s2SelectDataEntry_size": 3, "s2LoadStart": 4, "s2LoadEnd": 5}
    body = """  result=order.safe(first=s2LoadStart,last=s2LoadEnd,multiple=s2MultiMatch,
    pos=s2SelectDataEntry_vaddr,size=s2SelectDataEntry_size)"""
    return fields, 1, 0, ref + "\nassign result=s2SafeForward;", body


CASES["StoreForwardSafe"] = store_forward


def store_sector(name, rtl):
    """S1 lane 0, scalar sizes in the same sector or the following one."""
    import re

    src = (rtl / "ForwardModule.sv").read_text()
    wires = [re.search(rf"wire\s+\[\d+:0\]\s+_GEN_{i}\s*=[^;]+;", src)[0] for i in range(63, 67)]
    overlap = re.search(r"(_GEN_65 <= \(s1Next16BMatchVec_0 [^;]+)\};", src)[1]
    fields = {"s1LoadStart": 4, "ldSize": 2, "pos": 4, "stSize": 2, "s1Next16BMatchVec_0": 1}
    # A crossing load presents its head up to byte 15. A crossing
    # store keeps both fragments and can match the next sector.
    ref = """
wire [4:0] last = {1'b0,s1LoadStart} + ((5'd1 << ldSize) - 5'd1);
wire [4:0] s1LoadEnd = last[4] ? 5'd15 : last;
wire [3:0] io_dataEntriesIn_0_vaddr = pos;
wire [2:0] io_dataEntriesIn_0_size = {1'b0,stSize};
""" + "\n".join(wires) + "\nassign result = " + overlap + ";"
    body = """  const va = (s1Next16BMatchVec_0 << 4) | s1LoadStart
  const request = order.bytes(address=va,size=ldSize).mask
  const ld:order.Match<cfg.small> = (slot=1,word=va >> 3,mask=if s1LoadStart#[3]!=0 {request#[0..+8]} else {request})
  const st:order.Match<cfg.small> = (slot=0,word=pos >> 3,mask=order.bytes(address=pos,size=stSize).mask)
  result=U1(order.intersects<C=cfg.small>(ld,st).hit)"""
    return fields, 1, 0, ref, body


CASES["StoreSectorOverlap"] = store_sector


def raw_overlap(name, rtl):
    """One scalar RAW CAM entry. Compare both halves of a split store."""
    import re

    def cell(module, query, stored):
        src = (rtl / (module + ".sv")).read_text()
        expr = re.search(r"assign io_violationMmask_0_0\s*=\s*([^;]+);", src)[1]
        return (expr.replace("io_violationCheckLine_0", "1'b0")
                .replace("io_violationMdata_0", query).replace("data_0", stored))

    fields = {"ldWord": 45, "stWord": 45, "ldMask": 8, "stMask": 16}
    ref = """wire [44:0] nextWord = stWord + 45'd1;
wire [23:0] ld = ldWord[24:1], lo = stWord[24:1], hi = nextWord[24:1];
wire [15:0] bytesLd = {8'd0,ldMask} << (ldWord[0]*8);
wire [15:0] bytesLo = {8'd0,stMask[7:0]} << (stWord[0]*8);
wire [15:0] bytesHi = {8'd0,stMask[15:8]} << (nextWord[0]*8);
"""
    terms = []
    for word, mask in (("lo", "bytesLo"), ("hi", "bytesHi")):
        address = cell("LqPAddrModule_1", word, "ld")
        overlap = cell("LqMaskModule", mask, "bytesLd")
        terms.append(f"(({address}) & ({overlap}))")
    ref += "assign result = " + " | ".join(terms) + ";"
    body = """  const ld:order.Match<cfg.small> = (slot=1,word=ldWord,mask=ldMask)
  const st:order.Match<cfg.small> = (slot=0,word=stWord,mask=stMask)
  result=U1(order.violation<C=cfg.small>(ld,st).hit)"""
    return fields, 1, 0, ref, body


CASES["RawStoreOverlap"] = raw_overlap


def fence(name, rtl):
    """Unconstrained operation, request and drain stalls, always-ready writeback."""
    ref = """Fence dut(.clock(clock),.reset(reset),.io_in_valid(request),
.io_in_bits_ctrl_fuOpType(kind),.io_fenceio_sbuffer_sbIsEmpty(empty),
.io_out_ready(1'b1),.io_in_ready(result[0]),.io_out_valid(result[1]),
.io_fenceio_sbuffer_flushSb(result[2]),.io_fenceio_fencei(result[3]),
.io_fenceio_sfence_valid(result[4]));"""
    body = """  const f=barrier.Fence(clock,reset,request,kind,empty)
  result=(f.sfence << 4) | (f.fenceI << 3) | (f.flushSb << 2) | (f.done << 1) | f.ready"""
    return {"kind": 12, "request": 1, "empty": 1}, 5, 12, ref, body


CASES["Fence"] = fence


def miss_demands(name, rtl):
    """Compare four demand lanes with two entries and four possible line keys.

    Extract the generated leader, allocation rank and ready equations.
    Replace only the owner CAM and free count with a two-entry set model.
    One alias, no cancellation, PF, AMO or speculative reservations. Every
    existing owner permits load merging. Grants release on the next edge.
    """
    from connected_lec import wires

    src = (rtl / "MissQueue.sv").read_text()
    ref = """reg [3:0] live;
    wire [4:0] _ps_stage_4_15_T = 5'd2 - live[0] - live[1] - live[2] - live[3];
    wire _io_queryMQ_0_ready_T_1 = |_ps_stage_4_15_T;
    wire mainpipeIsPrefetch = 0;
    wire [3:0] _GEN_68 = 15;
    """
    for i in range(4):
        ref += f"""
    wire [1:0] key{i} = keys[{2*i+1}:{2*i}];
    wire [47:0] io_queryMQ_{i}_req_bits_addr = {{40'b0,key{i},6'b0}};
    wire io_queryMQ_{i}_req_valid = send[{i}];
    wire notCancel_{i} = 1;
    wire targetAcceptsLoad_{i} = 1;
    wire can_merge_vec_{i} = live[key{i}];
    wire can_allocate_vec_{i} = ~can_merge_vec_{i};
    wire reserved_for_req_{i} = 0;
"""
        for j in range(i):
            ref += wires(src, f"blockMatch_{i}_{j}") + "\n"
            ref += f"wire sameCycleMerge_{i}_{j} = blockMatch_{i}_{j};\n"
    ref += """wire _can_allocate_vec_0_T_50 = can_merge_vec_0;
    wire demand_valid_0 = send[0];
"""
    ref += wires(src, """_leaderIdx_T_10 _leaderIdx_T_13 leader_1 _leaderIdx_T_18 _leaderIdx_T_19
        leader_2 isLeader_2 isLeader_3 demandAllocCandidates_0 _GEN_61 _GEN_62 _GEN_63
        alloc_order_2 _alloc_order_rank_T_9 _allocValid_1_T mergeValid_1 allocValid_1
        _allocValid_2_T mergeValid_2 allocValid_2 _allocValid_3_T mergeValid_3 allocValid_3
        leaderAccepted_0 leaderAccepted_1 leaderAccepted_2 io_queryMQ_0_ready_0
        io_queryMQ_1_ready_0 _GEN_65 _GEN_66 io_queryMQ_2_ready_0 _GEN_67 io_queryMQ_3_ready_0""")
    ref += """
    assign result = {io_queryMQ_3_ready_0,io_queryMQ_2_ready_0,io_queryMQ_1_ready_0,io_queryMQ_0_ready_0};
    always @(posedge clock) begin
      if (reset) live <= 0;
      else begin
        if (result[0]) live[key0] <= 1;
        if (result[1]) live[key1] <= 1;
        if (result[2]) live[key2] <= 1;
        if (result[3]) live[key3] <= 1;
        if (fill && live[lineId]) live[lineId] <= 0;
      end
    end"""
    body = """  mut miss:[4]line.Query = nil
  for i in 0..<4 {
    miss[i] = (key=keys#[2*i..+2], valid=send#[i])
  }
  const q = file<N=2,P=4,delay=2,ports=2>(clock,reset,miss,hint=line.idle,grant=(key=lineId,valid=fill))
  result = q.handled"""
    return {"keys": 8, "send": 4, "lineId": 2, "fill": 1}, 4, 4, ref, body


CASES["MissDemand4x2"] = miss_demands



def lui_pair(name, rtl):
    """Opcode.scala lui32add[w] with an arbitrary IMM_LUI32 payload."""
    pins = {"io_src_0": "64'd0", "io_src_1": "{{32{imm[31]}},imm}",
            "io_func": "word ? 12'h013 : 12'h023", "io_result": "result"}
    body = """  const inst:u.Inst = (pc=0,rvc=0,x=imm,fault=0,offset=0,ftq=0,predTaken=0,predicted=4)
  const op:u.Op<cfg.small> = (inst=inst,unit=if word!=0 {u.luiWord} else {u.luiAdd},rd=1,dst=1,slot=0,a=0,b=0,compare=0)
  const alu=ex.IntExecute<C=cfg.small,withMul=false,withDiv=false>(clock,reset,op,valid=1,a=0,b=0,flush=0)
  result=alu.wb.value"""
    return {"imm": 32, "word": 1}, 64, 3, pins, body


CASES["LuiPair"] = lui_pair


def run(args, name):
    if CASES[name] is lui_pair:
        import re

        modules = re.findall(r"^  ([A-Z]\w+) \w+ \(", (args.rtl / "AluDataModule.sv").read_text(), re.M)
        return mmu_lec.run(args, name, CASES, {"ex": "backend/pyrope2/IntExecute", "u": "backend/pyrope2/IntUop",
                                                "cfg": "common/pyrope2/XSConfig"}, "AluDataModule",
                           dependencies=sorted(set(modules)))
    if CASES[name] is miss_demands:
        return mmu_lec.run(args, name, CASES, {"file": "cache/pyrope2/MissFile.MissFile", "line": "cache/pyrope2/Line"}, cut=True)
    if CASES[name] is fence:
        return mmu_lec.run(args, name, CASES, {"barrier": "backend/pyrope2/Fence"})
    if CASES[name] in (store_sector, raw_overlap):
        return mmu_lec.run(args, name, CASES, {"order": "mem/pyrope2/Order", "cfg": "common/pyrope2/XSConfig"}, cut=True)
    if CASES[name] is store_forward:
        return mmu_lec.run(args, name, CASES, {"order": "mem/pyrope2/Order"}, cut=True)
    if CASES[name] is load_cancel:
        return mmu_lec.run(args, name, CASES, {"wake": "backend/pyrope2/LoadWake"}, cut=True)
    if CASES[name] is store_merge:
        return mmu_lec.run(args, name, CASES, {"line": "cache/pyrope2/Line"}, cut=True)
    if CASES[name] is scale:
        return mmu_lec.run(args, name, CASES, {"alu": "backend/pyrope2/VectorALU"}, "Misc", dependencies=("Lzc",))
    if CASES[name] is memory_trigger:
        return mmu_lec.run(args, name, CASES, {"dbg": "backend/pyrope2/Triggers", "cfg": "common/pyrope2/XSConfig"})
    if CASES[name] is trigger:
        return mmu_lec.run(args, name, CASES, {"dbg": "backend/pyrope2/Triggers"})
    if CASES[name] is reservation:
        return mmu_lec.run(args, name, CASES, {"monitor": "cache/pyrope2/Reservation"}, cut=True)
    return mmu_lec.run(args, name, CASES, {"alu": "backend/pyrope2/VectorALU"}, "FixPoint", dependencies=("Adder",))
