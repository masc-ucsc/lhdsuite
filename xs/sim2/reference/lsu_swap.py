"""Replace the replay logic within the pinned S2 and S3 pipeline registers."""
import re
import subprocess
from pathlib import Path

STAGES = {"LoadUnitS2": "LoadReplay", "LoadUnitS3": "ReplaySelect"}
CAUSES = (*range(7), 8, 9, 10, 11)


def replace(text, pattern, expression):
    text, count = re.subn(pattern, expression, text, flags=re.M | re.S)
    if count != 1:
        raise ValueError(f"expected one match for {pattern}, got {count}")
    return text


def pull_wire(text, name):
    return replace(text, rf"^(  wire +(?:\[\d+:0\] +)?{name}) =[^;]*;", r"\1;")


def join(items):
    return "{" + ", ".join(items) + "}"


def slot(prefix):
    return join(prefix + part for part in ("first_flag", "second_flag", "value"))


def stage2(text):
    load = "io_pipeIn_bits_"
    pins = dict(addr=load+"paddr", mask=load+"mask", trouble="troubleMaker",
                predicted=load+"uop_storeSetHit", priorNuke=load+"cause_11",
                priorFirst=load+"fastReplayNukeFirst", priorFast=load+"shouldFastReplay",
                producer="_stdDataWritePreviousMatch_T_5", waitFor="_fastReplayNukeFirst_T_5",
                grant="io_tldForwardResp_valid", uncache="isUncache", nc="isNCReplay",
                uncachedRetry=load+"uncacheReplay", multiple="forwardInvalid",
                invalid="io_sqForwardResp_valid & io_sqForwardResp_bits_addrInvalid_valid",
                missing="sqDataInvalid", nack="io_dcacheMSHRNack", miss="io_dcacheResp_bits_miss",
                conflict="io_dcacheBankConflict", rar="rarNack", raw="rawNack",
                tlb=load+"tlbAccessResult[2]", head=load+"unalignHead", tail=load+"entrance[0]",
                retried=load+"entrance[2]", special=load+"specialModeReplay",
                causes="prpCauses", full="fullForward", need="needDCacheAccess",
                eligible="fastReplayEligible", bank="fastReplayBankConflict", fast="prpFast", any="causeOrR")
    for key, src in (("sq", "sq"), ("buffer", "sbuffer"), ("mshr", "mshr"), ("uncached", "uncache")):
        pins[key] = join(f"io_{src}ForwardResp_bits_forwardMask_{i}" for i in reversed(range(16)))

    def age(dst, src):
        for name, field in (("flag", "flag"), ("row", "value"), ("former", "isFormer")):
            pins[dst+"age."+name] = src+"robIdx_"+field
    age("", load+"uop_")
    for i in range(2):
        src = f"io_staNukeQueryReq_{i}_"
        dst = f"stores.{i}."
        age(dst, src+"bits_")
        pins[dst+"slot"] = slot(src+"bits_sqIdx_")
        pins[dst+"valid"] = src+"valid"
        pins[dst+"addr"] = src+"bits_paddr"
        pins[dst+"mask"] = src+"bits_mask"
        pins[dst+"line"] = src+"bits_matchType == 2"
        for k, cycle in enumerate(("current", "previous")):
            write = f"io_stdDataWrite_{cycle}_{i}_"
            pins[f"writes.{2*k+i}.slot"] = slot(write+"bits_")
            pins[f"writes.{2*k+i}.valid"] = write+"valid"

    for name in ("fullForward", "needDCacheAccess", "fastReplayEligible", "fastReplayBankConflict", "causeOrR"):
        text = pull_wire(text, name)
    for name in ("nuke", "_cause_6_T"):
        text = replace(text, rf"^  wire +{name} =[^;]*;", "")
    for i in CAUSES:
        text = replace(text, rf"^(  (?:wire|assign) +cause_{i} =)[^;]*;", rf"\1 prpCauses[{i}];")
    text = replace(text, r"^( +pipeOutBits_shouldFastReplay <=)[^;]*;", r"\1 prpFast;")
    return text, pins, "  wire prpFast;\n  wire [12:0] prpCauses;\n"


def stage3(text):
    def vector(prefix):
        return join(prefix+str(i) if i in CAUSES else "1'b0" for i in reversed(range(13)))
    pins = dict(valid="io_pipeIn_valid", killed="_kill_T_6", clean="_loadFromLrqAmbForwardSuccess_T_9",
                split="_cancel_T", fast="io_pipeIn_bits_shouldFastReplay", grant="io_pipeIn_bits_rrBankConflictFastReplayGrant",
                roundRobin="io_pipeIn_bits_rrBankConflictFastReplay", ready="io_fastReplay_ready",
                trouble="io_pipeIn_bits_troubleMaker", error="io_dcacheReplay", causes=vector("io_pipeIn_bits_cause_"),
                any="io_pipeIn_bits_causeOrR", head=vector("io_unalignConcat_bits_cause_"),
                joined="io_unalignConcat_valid", headRetry="io_unalignConcat_bits_causeOrR",
                direct="io_fastReplay_valid", enqueue="io_lqWrite_valid", retry="causeOrR", late="eccReplay",
                required="io_lqWrite_bits_rep_info_need_rep", fromHead="useS4HeadReplay", selected="lqWriteCauseOH_enc",
                rejected="cause_5")
    for name in ("cause_5", "causeOrR", "eccReplay", "useS4HeadReplay", "lqWriteCauseOH_enc"):
        text = pull_wire(text, name)
    text = replace(text, r"^  wire +allowRRBankConflictFastReplay =[^;]*;", "")
    # With performance counters enabled these decisions also feed internal consumers.
    if re.search(r"^  wire +exception =", text, re.M):
        pins["clean"] = "~exception"
    for name in ("direct", "enqueue", "required"):
        alias = re.search(rf"^  assign {pins[name]} = (\w+);", text, re.M)
        if alias:
            pins[name] = alias[1]
            text = pull_wire(text, alias[1])
        else:
            text = replace(text, rf"^  assign {pins[name]} =[^;]*;", "")
    return text, pins, ""


def emit(block, work, rtl, lhd, interface, write_swap, namespace, source=None):
    name = STAGES[block]
    source = source or Path(__file__).resolve().parents[2]/"mem"/"pyrope2"/f"{name}.prp"
    verilog = work/f"{name}.v"
    subprocess.run([lhd, "compile", source, "--workdir", work/f"compile_{name}", "--emit", verilog,
                    "--diag-fmt", "pretty"], check=True)
    body = verilog.read_text()
    _, inputs, outputs = interface(body, name)
    stock = (rtl/f"{block}.sv").read_text()
    text, pins, wires = (stage2 if block == "LoadUnitS2" else stage3)(stock)
    if pins.keys() != inputs.keys() | outputs.keys():
        raise ValueError(pins.keys() ^ (inputs.keys() | outputs.keys()))
    connections = ",\n".join(f"    .\\{k} ({v})" for k, v in pins.items())
    text = text.replace("endmodule", f"  XsPrp{block}_{name} replayDecision(\n{connections}\n  );\nendmodule", 1)
    text = text.replace("\n);", "\n);\n"+wires, 1)
    return write_swap(work/f"{block}.sv", rtl, namespace(body, block)+"\n"+text)
