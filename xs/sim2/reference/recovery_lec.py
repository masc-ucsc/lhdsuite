"""DefaultConfig RTL cuts for retirement, predictor recovery and TLB lookups."""

import re

import mmu_lec
from copy_lec import assignment


def substitute(expr, names):
    return re.sub(r"\b\w+\b", lambda m: names.get(m[0], m[0]), expr)


def recovery(name, rtl):
    src = (rtl / "Ftq.sv").read_text()
    if name == "Release":
        expr = assignment(src, "commit")
        expr = substitute(
            expr,
            {
                "commitPtr_ptrs_0_flag": "head[6]",
                "commitPtr_ptrs_0_value": "head[5:0]",
                "io_fromBackend_commit_valid": "retired",
                "io_fromBackend_commit_bits_flag": "last[6]",
                "io_fromBackend_commit_bits_value": "last[5:0]",
                "robCommitPtr_r_flag": "prior[6]",
                "robCommitPtr_r_value": "prior[5:0]",
            },
        )
        return (
            {"head": 7, "retired": 1, "last": 7, "prior": 7},
            1,
            0,
            "assign result=" + expr + ";",
            "  result=ft.release(head,retired,last,prior).commit",
        )
    fields = {
        "resident": 1,
        "saved": 7,
        "incoming": 7,
        "offer": 1,
        "ready": 1,
        "redirect": 1,
        "cut": 7,
        "recent": 1,
        "previous": 7,
    }
    names = {
        "trainCache_valid": "resident",
        "io_toBpu_train_ready": "ready",
        "backendRedirect_valid": "redirect",
        "needFlush_REG": "recent",
        "_resolveQueue_io_bpuTrain_valid": "offer",
    }
    for tag, field in [
        ("trainIndexCache", "saved"),
        ("resolveQueue_io_backendRedirectPtr", "cut"),
        ("_resolveQueue_io_bpuTrain_bits_ftqIdx", "incoming"),
        ("needFlush_REG_1", "previous"),
    ]:
        names[tag + "_flag"] = field + "[6]"
        names[tag + "_value"] = field + "[5:0]"
    ref = ""
    for node in [
        "flushTrainCache",
        "io_toBpu_train_valid_0",
        "_resolveQueue_io_bpuTrain_ready_T_1",
        "resolveQueue_io_bpuTrain_ready",
        "_GEN_482",
    ]:
        ref += "wire " + node + "=" + substitute(assignment(src, node), names) + ";\n"
    expr = assignment(src, "trainCache_valid", r"<=\s*(?=~flushTrainCache)")
    ref += "wire following=" + substitute(expr, names) + ";\n"
    ref += "assign result={flushTrainCache,io_toBpu_train_valid_0,resolveQueue_io_bpuTrain_ready,following};"
    body = (
        "  const d=rt.gate("
        + ",".join(fields)
        + ")\n  result=(d.drop<<3)|(d.valid<<2)|(d.accept<<1)|d.capture|(d.valid & (ready ^ 1))"
    )
    return fields, 4, 0, ref, body


def lookup(name, rtl):
    src = (rtl / "TLBFA.sv").read_text()
    names = {
        "entries_0_level": "level",
        "entries_0_tag": "sectorTag",
        "entries_0_n": "napot",
        "io_r_req_0_bits_vpn": "vpn",
        "entries_0_ppn": "sectorPage",
        "reqVpn": "vpn",
    }
    ref = "wire [34:0] sectorTag=tag[37:3]; wire [32:0] sectorPage=page[35:3];\nwire [1:0] level=span>1 ? 2'(span-1):0;\nwire napot=span==1;\n"
    for i in (0, 2):
        node = f"_sfenceHit_noasid_level_matchs_{i}_T"
        ref += "wire " + node + "=" + substitute(assignment(src, node), names) + ";\n"
    # A scalar refill supplies one valid sector and one low PPN.
    # Superpages and NAPOT enable all eight sectors (isSuperPage).
    expr = assignment(src, "hitVec_0")
    expr = expr[expr.index("(&{entries_0_tag") : expr.index(" & _GEN_1[")]
    ref += "wire tagMatch=" + substitute(expr, names) + ";\n"
    ref += "wire sector=span!=0 || vpn[2:0]==tag[2:0];\n"
    expr = assignment(src, "_GEN_285")
    expr = expr[expr.index("{entries_0_ppn") : expr.index(": 36'h0)")].replace("_GEN_237[reqVpn[2:0]]", "page[2:0]")
    ref += "wire [35:0] mapped=" + substitute(expr, names) + ";\n"
    ref += "assign result={tagMatch & sector,mapped};"
    body = """  const d=tlb.leaf(span=if size<=4 {size} else {0}, vpn=vpn, tag=tag, page=page)
  result=(d.matched<<36)|d.ppn#[0..+36]"""
    ref = "wire [2:0] span=size<=4 ? size : 0;\n" + ref
    return {"size": 3, "tag": 38, "vpn": 38, "page": 36}, 37, 0, ref, body


def interrupt(name, rtl):
    src = (rtl / "InterruptFilter.sv").read_text()
    fields = {
        "mode": 2,
        "guest": 1,
        "mie": 1,
        "sie": 1,
        "vsie": 1,
        "machine": 12,
        "host": 12,
        "guestId": 12,
        "virtualValid": 1,
    }
    names = {
        "io_in_privState_PRVM": "mode",
        "io_in_privState_V": "guest",
        "io_in_mstatusMIE": "mie",
        "io_in_sstatusSIE": "sie",
        "io_in_vsstatusSIE": "vsie",
        "io_out_mtopi_IID_0": "machine",
        "io_out_stopi_IID_0": "host",
        "CandidateNoValidReg_last_REG": "~virtualValid",
        "vstopiNotZero": "virtualValid",
        "_GEN_27": "guestId",
    }
    ref = ""
    for node in (
        "PrvmIsS",
        "PrvmIsS_1",
        "PrvmIsS_2",
        "hsIRVecTmp_v_PrvmIsM",
        "vsIRModeCond_v_PrvmIsM",
        "vsIRModeCond_isModeHS",
        "mIRVecTmp_v_PrvmIsM_1",
        "mIRVecTmp_v_PrvmIsM",
        "mIRVecTmp_isModeM",
        "mIRVecTmp_isModeM_1",
        "mIRVecTmp_isModeHS",
        "hsIRVecTmp_isModeHS",
        "hsIRVecTmp_isModeM",
        "hsIRVecTmp_isModeHS_1",
        "vsIRModeCond_isModeVS",
        "vsIRModeCond_isModeM",
        "vsIRModeCond",
    ):
        ref += f"wire {node}=" + substitute(assignment(src, node), names) + ";\n"
    ref += "reg [11:0] mIRVecReg,hsIRVecReg,vsIRVecReg; reg vsIRValidReg;\nalways @(posedge clock) begin\n"
    for node in ("mIRVecReg", "hsIRVecReg", "vsIRVecReg", "vsIRValidReg"):
        initial, following = re.findall(rf"\b{node}\s*<=\s*([^;]+);", src)
        ref += f"{node} <= reset ? {initial} : (" + substitute(following, names) + ");\n"
    ref += "end\nassign result={mIRVecReg,hsIRVecReg,vsIRVecReg,vsIRValidReg};"
    body = (
        "  const d=irq.Filter(clock,reset,"
        + ",".join(fields)
        + ")\n  result=(d.m<<25)|(d.hs<<13)|(d.vs<<1)|d.valid"
    )
    return fields, 37, 10, ref, body


def squash(name, rtl):
    # Normalize the pointers to the head's epoch. A branch keeps its own
    # instruction. Compare distinct logical slots, with no second redirect.
    src = (rtl / "LoadUnitS1.sv").read_text()
    prefix = "io_pipeIn_bits_uop_robIdx_"
    names = {
        "io_pipeIn_valid": "1'b1",
        "io_redirect_valid": "enabled",
        "io_redirect_bits_level": "1'b0",
        "redirectNext_valid_last_REG": "1'b0",
        "redirectNextNext_valid_last_REG": "1'b0",
        "io_pipeIn_bits_entrance": "1'b0",
    }
    for pre, slot in ((prefix, "slot"), ("io_redirect_bits_robIdx_", "boundary")):
        names.update({pre + "flag": f"({slot}<head)", pre + "value": slot, pre + "isFormer": "1'b0"})
    # Tie off inactive delayed payloads before substituting identifiers.
    expr = assignment(src, "kill").replace("io_pipeIn_bits_entrance[0]", "1'b0")
    for node in re.findall(r"_kill_sameEntry_T(?:_\d+)?", expr):
        names[node] = "(" + substitute(assignment(src, node), names) + ")"
    expr = re.sub(r"redirectNext(?:Next)?_bits_r_\w+", "1'b0", substitute(expr, names))
    ref = "assign result=" + expr + ";"
    body = "  const c:u.Cut<cfg.standard>=(head=head,slot=boundary,valid=enabled)\n  result=u.squash<C=cfg.standard>(cut=c,slot).kill"
    return {"enabled": 1, "head": 8, "slot": 8, "boundary": 8}, 1, 0, ref, body


def eliminate(name, rtl):
    # The ADDI path in SimpleDecodeChannel, with MOP and the other
    # exception bits tied off. Any asserted exception prevents aliasing.
    src = (rtl / "SimpleDecodeChannel.sv").read_text()
    decode = assignment(src, "out_uop_0_bits_isMove")
    decode = substitute(decode, {"result_isMop": "1'b0", "_GEN_3": "(" + assignment(src, "_GEN_3") + ")"})
    guard = assignment((rtl / "Rename.sv").read_text(), "isMove_0")
    guard = re.sub(r"io_in_0_bits_exceptionVec_\d+", "fault", guard)
    ref = "assign result=" + guard.replace("io_in_0_bits_isMove", "(" + decode + ")") + ";"
    body = """  const inst:u.Inst=(pc=0,x=in_rawInst,rvc=0,fault=fault,ftq=0,offset=0,predicted=0,predTaken=0)
  result=U1(u.move(inst))"""
    return {"in_rawInst": 32, "fault": 1}, 1, 0, ref, body


def replacement(name, rtl):
    # TlbStorageWrapper uses postorder for the same 48 leaves. Connect
    # every state bit by its split point, keeping all 47 bits symbolic.
    def order(n, start=0):
        if n == 1:
            return []
        low = 1 << ((n - 1).bit_length() - 1)
        return order(low, start) + order(n - low, start + low) + [start + low - 1]

    nodes = order(48)
    bits = ",".join(f"tree[{i}]" for i in reversed(nodes))
    restored = ",".join(f"updated[{nodes.index(i)}]" for i in reversed(range(47)))
    src = (rtl / "TlbStorageWrapper.sv").read_text()
    victim = re.search(r"\.io_w_bits_wayIdx\s*\((\{refill_idx_state_reg\[46\].*?\})\s*\),", src, re.DOTALL)[1]
    update = (
        src.split("refill_idx_state_reg <=\n")[1]
        .split(";")[0]
        .replace("_page_itlb_storage_fa_io_access_0_touch_ways_bits", "way")
    )
    ref = f"""wire [5:0] way=raw<48?raw:0;
wire [46:0] refill_idx_state_reg={{{bits}}};
wire [46:0] updated={update};
assign result={{{restored},{victim}}};"""
    body = """  const m=tlb.replace<N=48>(tree,way=if raw<48 {raw} else {0})
  result=(m.updated<<6)|m.victim"""
    return {"tree": 47, "raw": 6}, 53, 0, ref, body


def writeback(name, rtl):
    # Keep the real queue, compare valid and ROB ID. Drive a same-row
    # flush through level=1 for a symbolic cancellation on any cycle.
    text = (rtl / (name + ".sv")).read_text()
    _, ins, outs = mmu_lec.interface(text, name)
    pins = {key: "'0" for key in ins}
    pins.update({key: "" for key in outs})
    pins.update(
        clock="clock",
        reset="reset",
        io_in_valid="request",
        io_in_bits_redirect_valid="redirect",
        io_in_bits_robIdx_value="slot",
        io_redirects_0_valid="killed",
        io_redirects_0_bits_level="1'b1",
        io_redirects_0_bits_robIdx_value="slot",
        io_out_valid="sent",
        io_out_bits_robIdx_value="id",
    )
    bindings = ", ".join(f".{k}({v})" for k, v in pins.items())
    ref = (
        "wire sent; wire [7:0] id;\n"
        + name
        + " dut("
        + bindings
        + ");\nassign result={sent,sent?id:8'b0};"
    )
    body = """  const q=wb<T=U8,delay=1>(clock,reset,valid=request,redirect,value=slot,killed,flush=0)
  result=(q.active<<8) | (if q.active!=0 {q.out} else {0})"""
    return {"request": 1, "redirect": 1, "slot": 8, "killed": 1}, 9, 10, ref, body


CASES = {
    "EliminateMove": eliminate,
    "TlbPLRU": replacement,
    "WritebackWithRedirectDelayQueue": writeback,
    "InterruptGate": interrupt,
    "Cancel": squash,
    "TrainGate": recovery,
    "Release": recovery,
    "Leaf": lookup,
}


def run(args, name):
    imports = {
        "wb": "backend/pyrope2/RedirectWriteback.RedirectWriteback",
        "u": "backend/pyrope2/IntUop",
        "cfg": "common/pyrope2/XSConfig",
        "irq": "backend/pyrope2/Interrupts",
        "rt": "frontend/pyrope2/ResolveTrain",
        "ft": "frontend/pyrope2/FtqControl",
        "tlb": "cache/pyrope2/Translation",
    }
    return mmu_lec.run(args, name, CASES, imports, cut=name != "WritebackWithRedirectDelayQueue")


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
