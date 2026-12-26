"""Check combinational cuts in the pinned frontend and complete stateful helper modules."""

import re

import mmu_lec


def binding(expr, signals):
    for name, value in signals.items():
        if name not in expr:
            raise ValueError(name)
        expr = expr.replace(name, value)
    return "assign result = " + expr + ";"


def pair(_name, rtl):
    source = (rtl / "ICacheMainPipe.sv").read_text()
    expr = re.search(r"wire\s+s0_realTwoFetchValid\s*=\s*([^;]+);", source)[1]
    signals = {"io_fromFtq_bits_req_1_valid": "valid", "io_fromWayLookup_bits_wayLookupInfo_1_valid": "found"}
    fields = {"valid": 1, "found": 1, "mmio": 2, "fault": 6}
    for i, letter in enumerate("AB"):
        base = f"io_fromWayLookup_bits_wayLookupInfo_{i}_bits_"
        signals[base + "entry_isMmio"] = f"mmio[{i}]"
        signals[base + "exceptionEntry_itlbException_value"] = f"fault[{i * 3}+:3]"
        for field, w, key in (
            ("banks", 8, f"io_fromFtq_bits_req_{i}_bankSel"),
            ("ways", 4, base + "entry_waymask"),
            ("sets", 8, base + "entry_vSetIdx"),
        ):
            fields[field + letter] = 2 * w
            for j in range(2):
                signals[f"{key}_{j}"] = f"{field}{letter}[{w * j}+:{w}]"
    return fields, 1, 0, binding(expr, signals), "  result=dual.permit(" + ",".join(fields) + ")"


def eligible(_name, rtl):
    source = (rtl / "Ftq.sv").read_text()
    expr = re.search(r"assign io_toICache_toMainPipe_bits_req_1_valid\s*=\s*([^;]+);", source)[1]
    # The two inputs are the results of the pointer comparison and backend exception tag match.
    guard = expr[: expr.index("& 7'")].strip()
    exception = expr[expr.index("~((") :].strip()
    signals = {guard: "safe", exception: "~blocked"}
    fields = {"safe": 1, "blocked": 1}
    for i, addr in enumerate("ab"):
        end = "end" + addr.upper()
        fields[addr] = 64
        fields[end] = 5
        base = f"io_toICache_toMainPipe_bits_req_{i}_"
        signals[base + "endPosition_0"] = end
        for hi, lo in ((3, 0), (49, 11)):
            signals[base + f"vAddr_0_addr_0[{hi}:{lo}]"] = f"{addr}[{hi + 1}:{lo + 1}]"
    # At the FTQ boundary the two virtual addresses have 51 bits including the implicit zero.
    return (
        fields,
        1,
        0,
        binding(expr, signals),
        "  result=dual.eligible(a=a#[0..+51],b=b#[0..+51],safe,blocked,endA,endB)",
    )


def fall(_name, rtl):
    src = (rtl / "FallThroughPredictor.sv").read_text()
    logic = src[src.index("  wire [50:0]") : src.index("  always @")]
    ref = (
        "wire [49:0] s1_startPc_addr=pc;\n"
        + logic
        + src[src.index("  assign io_prediction_cfiPosition") : src.index("endmodule")]
    )
    ref = ref.replace("io_prediction_cfiPosition", "result[54:50]").replace(
        "io_prediction_target_addr", "result[49:0]"
    )
    return {"pc": 50}, 55, 0, ref, "  const d=dual.fall(ip=pc<<1)\n  result=(d.position<<50)|d.limit#[1..+50]"


def regions(_name, _rtl):
    fields = {"req": 20, "train": 8, "region": 30, "write": 1}
    pins = {
        "clock": "clock",
        "reset": "reset",
        "io_writeRegion": "region",
        "io_writeValid": "write",
        "io_writePointer": "result[217+:4]",
        "io_updateRegion_0": "'0",
        "io_updateRegion_1": "'0",
    }
    for i in range(5):
        pins[f"io_reqPointer_{i}"] = f"req[{4 * i}+:4]"
        pins[f"io_respHit_{i}"] = f"result[{150 + i}]"
        pins[f"io_respRegion_{i}"] = f"result[{30 * i}+:30]"
    for i in range(2):
        pins[f"io_trainReqPointer_{i}"] = f"train[{4 * i}+:4]"
        pins[f"io_trainRespHit_{i}"] = f"result[{215 + i}]"
        pins[f"io_trainRespRegion_{i}"] = f"result[{155 + 30 * i}+:30]"
    return (
        fields,
        221,
        3,
        pins,
        """  const d=regions.RegionWays(clock,reset,req,train,region,write)
  result=d.data|(d.hit<<150)|(d.prior<<155)|(d.present<<215)|(d.pointer<<217)""",
    )


def keys(name, rtl):
    micro = name.startswith("Micro")
    i = int(name[-1])
    cell = "MicroTage" if micro else "IttageTable" + ("_" + str(i) if i else "")
    src = (rtl / (cell + ".sv")).read_text()
    if micro:
        n = (5, 9)[i]
        size = 512
        idx = re.search(rf"a0_readIndex_{i}\s*=\s*([^;]+);", src)[1]
        tag = re.search(rf"a1_predRead_{i}_tagHit\s*=\s*[^;]+?==\s*([^;]+);", src)[1]
        result = "{" + tag + "," + idx + "}"
        expr = f"ut.hash<C=cfg.standard,I={i}>"
        width = 17
    else:
        n = (4, 8, 13, 16, 32)[i]
        size = (256, 256, 512, 512, 512)[i]
        idx = re.search(r"s0_setIdx\s*=\s*([^;]+);", src)[1]
        tag = re.search(r"s1_tag\s*<=\s*([^;]+);", src)[1]
        result = "{" + tag + "," + idx + ",io_req_bits_startPc_addr[0]}"
        expr = f"it.key<C=cfg.standard,N={size},L={n}>"
        width = 9 + size.bit_length() - 1
    # Independently fold a raw history into each of the pin widths.
    result = re.sub(r"io_(?:req_bits_)?(?:newStartPc|startPc)_addr", "pc", result)
    for pin in set(re.findall(r"io_\w+_hist_\d+_foldedHist", result)):
        w = int(re.search(rf"input\s+\[(\d+):0\]\s+{pin}\b", src)[1]) + 1
        bits = ["^".join(f"path[{j}]" for j in range(k, n, w)) for k in reversed(range(w))]
        result = result.replace(pin, "{" + ",".join(bits) + "}")
    body = f"""  const k={expr}(pc=pc<<1,history=path)
  result=k.index|(k.tag<<{size.bit_length() - 1})"""
    return {"pc": 50, "path": n}, width, 0, "assign result=" + result + ";", body


def corrector(_name, rtl):
    src = (rtl / "Sc.sv").read_text()
    # Cut at a single signed sum and threshold, before confidence gating.
    ref = "wire [10:0] s2_totalPercsum_0 = {1'b0,score}-11'd512;\n"
    ref += "wire [10:0] s2_totalPercsumAll_0_0 = s2_totalPercsum_0;\n"
    ref += re.search(r"wire\s+s2_scPred_0\s*=[^;]+;", src)[0] + "\n"
    for i, base in enumerate((17, 41, 65)):
        for j in range(3):
            ref += re.search(rf"wire\s+\[\d+:0\]\s+_GEN_{base + j}\s*=[^;]+;", src)[0] + "\n"
        value = re.search(rf"\{{(\$signed\(s2_totalPercsumAll_0_0\) > \$signed\(_GEN_{base}\)[^}}]+)\}}", src)[1]
        ref += f"wire vote_{i} = {value};\n"
    logic = re.search(r"wire\s+predValid\s*=.*?wire\s+conf\s*=[^;]+;", src, re.DOTALL)[0]
    votes = re.findall(r"_GEN_\d+\[s2_biasIdxLowBits_0\]", logic)
    assert len(votes) == 3
    for i, p in enumerate(votes):
        logic = logic.replace(p, f"vote_{i}")
    ref += logic + "\nassign result={conf,s2_scPred_0};"
    ref = (
        ref.replace("io_providerTakenCtrs_0_valid", "provider")
        .replace("io_providerTakenCtrs_0_bits_value", "counter")
        .replace("scThreshold_0_value", "threshold")
        .replace("s2_hitMask_0", "1'b1")
    )
    return (
        {"score": 10, "counter": 3, "provider": 1, "threshold": 13},
        2,
        0,
        ref,
        "  const d=sc.decide(sum=score,threshold,provider,counter)\n  result=(d.used<<1)|d.taken",
    )


def arbitration(name, rtl):
    src = (rtl / "Ittage.sv").read_text()
    if name == "IndirectVote":
        logic = src[
            src.index("  wire             selectedInfo_res_hasOne") : src.index("  wire [49:0]      _GEN_34")
        ]
        for i in range(5):
            logic = logic.replace(f"_tables_{i}_io_resp_valid", f"hits[{i}]")
            logic = logic.replace(f"_tables_{i}_io_resp_bits_cnt_value", f"counts[{2 * i}+:2]")
        return (
            {"hits": 5, "counts": 10},
            2,
            0,
            logic + "assign result={s2_provided,s2_useAltPred};",
            "  const d=it.choose(hits,counts)\n  result=(d.found<<1)|d.useAlt",
        )
    if name == "IndirectTarget":
        expr = re.search(r"wire\s+\[49:0\]\s+_GEN_34\s*=\s*([^;]+);", src)[1]
        pins = {
            "_rTable_io_respHit_0": "valid",
            "_tables_0_io_resp_bits_targetOffset_usePcRegion": "localPc",
            "_rTable_io_respRegion_0": "region",
            "s2_startPc_addr": "pc",
            "_tables_0_io_resp_bits_targetOffset_offset_addr": "offset",
        }
        return (
            {"pc": 50, "valid": 1, "localPc": 1, "region": 30, "offset": 19},
            50,
            0,
            binding(expr, pins),
            "  result=it.expand(pc=pc<<1,valid,region,local=localPc,offset)#[1..+50]",
        )
    logic = "\n".join(
        re.search(rf"wire\s+{wire}\s*=[^;]+;", src)[0]
        for wire in ("_providerUnconf_T", "t2_useAltPred", "providerCorrect", "needAllocate")
    )
    for i in range(2):
        logic = logic.replace(f"t2_targets_{i}_addr == _GEN_2[t2_trainBranchIdx]", f"correct[{i}]")
    for signal, replacement in {
        "t2_fire": "fire",
        "_GEN_3[t2_trainBranchIdx]": "miss",
        "t2_hasAltProvider": "alt",
        "t2_hasProvider": "found",
        "t2_providerInfo_cnt_value": "counter",
    }.items():
        logic = logic.replace(signal, replacement)
    return (
        {"fire": 1, "miss": 1, "found": 1, "alt": 1, "counter": 2, "correct": 2},
        1,
        0,
        logic + "\nassign result=needAllocate;",
        "  result=it.needRow(fire,miss,found,alt,counter,correct)",
    )


def history(name, rtl):
    if name == "Backward":
        src = (rtl / "CommonHR.sv").read_text()
        expr = re.search(r"wire\s+s3_bwTaken\s*=\s*([^;]+);", src)[1]
        pins = {
            "io_s3Update_startPc_addr": "pc",
            "io_s3Update_prediction_cfiPosition": "position",
            "io_s3Update_prediction_target_addr": "dest",
        }
        return (
            {"pc": 50, "position": 5, "dest": 50},
            1,
            0,
            binding(expr, pins),
            "  result=bpu.backward<C=cfg.standard>(start=pc<<1,target=dest<<1,position)",
        )
    src = (rtl / "Sc.sv").read_text()
    if name == "ScSlot":
        logic = re.search(r"wire\s+\[1:0\]\s+_GEN\s*=[^;]+;\s*wire\s+\[2:0\]\s+s2_wayIdx_0\s*=[^;]+;", src)[0]
        return (
            {"position": 5},
            3,
            0,
            logic.replace("io_mbtbResult_0_bits_cfiPosition", "position") + "assign result=s2_wayIdx_0;",
            "  result=sc.way<C=cfg.standard>(position)",
        )
    idx = int(name.split("_")[1])
    signal = ("pathIdx_0", "pathIdx_1", "globalIdx_0", "globalIdx_1", "bwIdx_0", "bwIdx_1", "imliIdx", "biasIdx")[
        idx
    ]
    expr = re.search(rf"s0_{signal}\s*=\s*([^;]+);" if idx != 7 else rf"s1_{signal}\s*<=\s*([^;]+);", src)[1]
    if idx < 2:
        n = (8, 16)[idx]
        bits = ["^".join(f"path[{i}]" for i in range(j, n, 7)) for j in reversed(range(7))]
        expr = re.sub(r"io_foldedPathHist_hist_\d+_foldedHist", "{" + ",".join(bits) + "}", expr)
    expr = (
        expr.replace("io_startPc_addr", "pc")
        .replace("io_commonHR_ghr", "ghr")
        .replace("io_commonHR_bw", "bw")
        .replace("io_imli", "imli")
    )
    return (
        {"pc": 50, "ghr": 16, "path": 16, "bw": 8, "imli": 8},
        7,
        0,
        "assign result=" + expr + ";",
        f"  result=sc.index<C=cfg.standard,I={idx}>(pc=pc<<1,path,state=(globalBits=ghr,backward=bw,iteration=imli))",
    )


CASES = {
    "ScSlot": history,
    "Backward": history,
    **{f"ScIndex_{i}": history for i in range(8)},
    "IndirectVote": arbitration,
    "IndirectTarget": arbitration,
    "IndirectAllocate": arbitration,
    "ScConfidence": corrector,
    **{f"MicroKey_{i}": keys for i in range(2)},
    **{f"IndirectKey_{i}": keys for i in range(5)},
    "RegionWays": regions,
    "FetchPair": eligible,
    "CachePair": pair,
    "FallThrough": fall,
}


def run(args, name):
    return mmu_lec.run(
        args,
        name,
        CASES,
        {
            "ut": "frontend/pyrope2/MicroTage",
            "it": "frontend/pyrope2/Ittage",
            "sc": "frontend/pyrope2/Corrector",
            "cfg": "common/pyrope2/XSConfig",
            "bpu": "frontend/pyrope2/Bpu",
            "dual": "frontend/pyrope2/TwoFetch",
            "regions": "frontend/pyrope2/RegionWays",
        },
        cut=name != "RegionWays",
    )


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
