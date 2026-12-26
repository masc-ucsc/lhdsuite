"""Check combinational cuts from the BTB, ROB and OpenLLC, plus the client LFSR.

Keep each comparison independent of the reset sweeps. At the tag equality
cut, each match is symbolic, including multi-hit and invalid-tag cases.
"""

import re
import shutil

import hierarchy_lec as hier
import lec_blocks

BLOCKS = (
    "LlcDispatch",
    "LlcLfsrStep",
    "LruStateGen",
    "RobWalkControl",
    "LlcLocal",
    "LlcClients",
    "LlcTransition",
    "MaxPeriodFibonacciLFSR_2",
)


def directory(rtl, local):
    suffix = "_1" if local else ""
    sv = (rtl / f"SubDirectory{suffix}.sv").read_text()
    n = 16 if local else 10
    start = sv.index("wire", sv.index(f"tagAll_s3_{n - 1};"))
    text = sv[start : sv.index("assign io_read_ready_0", start)]
    text, count = re.subn(r"tagAll_s3_(\d+) == req_s3_tag", r"equalTags[\1]", text)
    if count != n:
        raise ValueError("Expected one tag comparison per way")
    text = re.sub(r"metaAll_s3_(\d+)(?:_0)?_valid", r"live[\1]", text)
    text = "wire [3:0] replaceWay;\n" + text + "\nassign hit=hit_s3;\nassign way=way_s3;\n"
    inputs = {"live": n, "equalTags": n}
    outputs = {"hit": 1, "way": 4}
    if local:
        inputs.update(state=15, valid=1, opcode=7, refill=1)
        outputs.update(update=1, next=15)
        port = sv.split("replacer_sram_opt (", 1)[1].split(".io_w_req_bits_data_0", 1)[1]
        update = port.split("(resetFinish", 1)[1].split("?", 1)[1].split(": 15'h0)", 1)[0]
        if "way_s3" not in update or "15'h0)" not in port:
            raise ValueError("Review PLRU port")
        text = re.sub(r"reg\s+\[14:0\]\s+repl_state_s3;", "", text)
        text += "assign update=replacerWen;\nassign next=" + update + ";\n"
        text = (
            text.replace("repl_state_s3", "state")
            .replace("req_s3_replacerInfo_", "")
            .replace("reqValid_s3", "valid")
        )
    else:
        inputs.update(seed=16)
        text = re.sub(r"_lfsr_prng_io_out_(\d+)", r"seed[\1]", text)
    return inputs, outputs, text, "self<16>" if local else "client<10>"


def transition(rtl):
    sv = (rtl / "MainPipe_5.sv").read_text()
    # Only the boolean source ID reduction and passDirty bit feed this cone.
    names = {
        "valid": "task_s3_valid",
        "opcode": "task_s3_bits_chiOpcode",
        "refill": "task_s3_bits_refillTask",
        "passDirty": "task_s3_bits_resp[2]",
        "selfHit": "io_dirResp_s3_self_hit",
        "client": "io_dirResp_s3_clients_hit",
        "owned": "io_dirResp_s3_clients_meta_0_valid",
        "resident": "io_dirResp_s3_self_meta_valid",
        "dirty": "io_dirResp_s3_self_meta_dirty",
        "stash": "io_dirResp_s3_self_meta_stash",
    }
    pins = {
        "clientTag": "clientTagWReq_valid",
        "clientWrite": "clientMetaWReq_valid",
        "clientValid": "clientMetaWReq_bits_wmeta_0_valid",
        "selfTag": "selfTagWReq_valid",
        "selfWrite": "selfMetaWReq_valid",
        "selfValid": "selfMetaWReq_bits_wmeta_valid",
        "selfDirty": "selfMetaWReq_bits_wmeta_dirty",
        "selfStash": "selfMetaWReq_bits_wmeta_stash",
    }
    start = sv.index("wire", sv.index("originalRN_hit_s3") - 18)
    text = sv[start : sv.index("wire [15:0] _GEN =", start)]
    text = re.sub(r"\x60ifndef SYNTHESIS.*?\x60endif[^\n]*", "", text, flags=re.DOTALL)
    for name, pin in pins.items():
        rhs = sv.split("assign io_dirWReq_s3_" + pin + " =", 1)[1].split(";", 1)[0]
        text += f"assign {name}={rhs};\n"
    text = text.replace("(|task_s3_bits_srcID)", "peer").replace("task_s3_bits_srcID == 11'h0", "!peer")
    for name, wire in names.items():
        text = text.replace(wire, name)
    return {**dict.fromkeys(names, 1), "opcode": 7, "peer": 1}, dict.fromkeys(pins, 1), text, "transition"


def lfsr(rtl):
    sv = (rtl / "MaxPeriodFibonacciLFSR_2.sv").read_text()
    bits = []
    for i in range(16):
        initial, update = re.findall(rf"\bstate_{i} <= ([^;]+);", sv)
        if initial != f"1'h{int(i == 0)}":
            raise ValueError("Review LFSR reset value")
        bits.append(re.sub(r"state_(\d+)", r"state[\1]", update))
    return {"state": 16}, {"next": 16}, "assign next={" + ",".join(reversed(bits)) + "};", "advance"


def dispatch(rtl):
    sv = (rtl / "MainPipe_5.sv").read_text()
    inputs = {
        "task_s4_valid": "valid",
        "readNotSharedDirty_s4": "sharedRead",
        "readUnique_s4": "uniqueRead",
        "makeUnique_s4": "makeUnique",
        "selfDirResp_s4_hit": "selfHit",
        "clientsDirResp_s4_hit": "clientHit",
        "clientsDirResp_s4_meta_0_valid": "owner",
        "selfDirResp_s4_meta_valid": "resident",
        "selfDirResp_s4_meta_dirty": "dirty",
        "task_s4_bits_refillTask": "refill",
        "cleanReq_s4": "clean",
        "peerRNs_hit_s4": "peer",
        "stashOnceShared_s4": "stash",
        "writeCleanFull_s4": "writeClean",
    }
    text = ""
    for name in (
        "stashMissRead_s4",
        "_dataUnready_s4_T",
        "snp_task_s4_replSnp",
        "_memWrite_s4_T",
        "_cleanSelfDirty_s4_T_4",
        "memWrite_s4",
        "dataUnready_s4",
        "cleanSelfDirty_s4",
    ):
        text += re.search(r"wire\s+" + name + r"\s*=[^;]+;", sv)[0] + "\n"
    for pin, wire in (
        ("localHit", "dataUnready_s4"),
        ("recall", "snp_task_s4_replSnp"),
        ("drain", "cleanSelfDirty_s4"),
    ):
        text += f"assign {pin}=task_s4_valid & {wire};\n"
    text += "assign memory=" + sv.split("assign io_toMemUnit_alloc_s4_valid =", 1)[1].split(";", 1)[0] + ";\n"
    for signal, port in inputs.items():
        text = re.sub(r"\b" + signal + r"\b", port, text)
    return (
        dict.fromkeys(inputs.values(), 1),
        dict.fromkeys(("localHit", "recall", "drain", "memory"), 1),
        text,
        "dispatch",
    )


def walk(rtl):
    sv = (rtl / "Rob.sv").read_text()
    # redirectValidReg and stateNext_REG both latch in_redirect_valid.
    signals = {
        "state": "active",
        "in_redirect_valid": "redirect",
        "stateNext_REG": "prior",
        "redirectValidReg": "prior",
        "walkFinished": "past",
        "_rab_in_status_walkEnd": "rabDone",
        "_vtypeBuffer_in_status_walkEnd": "vtypeDone",
    }
    text = ""
    for output, pin in (("next", "stateNext"), ("canWalk", "canWalk")):
        expr = re.search(r"wire\s+" + pin + r"\s*=([^;]+);", sv)[1]
        text += f"assign {output}={expr};\n"
    end = re.search(r"wire\s+rab_in_fromRob_walkEnd\s*=([^;]+);", sv)[1]
    text = text.replace("rab_in_fromRob_walkEnd", f"({end})")
    for old, new in signals.items():
        text = re.sub(r"\b" + old + r"\b", new, text)
    return dict.fromkeys(signals.values(), 1), {"next": 1, "canWalk": 1}, text, "control"


def emit(args, work, name):
    source = work / "PolicyCheck.prp"
    source_file = (
        lec_blocks.BACK / "RobWalk.prp" if name == "RobWalkControl" else lec_blocks.CACHE / "LlcPolicy.prp"
    )
    if name == "LruStateGen":
        shutil.copyfile(lec_blocks.XS / "frontend/pyrope2/MainBtbLru.prp", work / "Control.prp")
    elif name == "RobWalkControl":
        code = source_file.read_text().split("pub comb control", 1)[1].split("// Rob.scala s_walk.", 1)[0]
        (work / "Control.prp").write_text("pub comb control" + code)
    else:
        shutil.copyfile(source_file, work / "Control.prp")
    if name == "LruStateGen":
        stock = (args.rtl / f"{name}.sv").read_text()
        pins = {
            "state": "io_state",
            "valid": "io_touches_0_valid",
            "touch": "io_touches_0_bits",
            "next": "io_nextState",
            "victim": "io_victim",
        }
        code = "pub comb PolicyCheck(state:U6,valid:U1,touch:U2) -> (next:U6,victim:U2) {const q=p.choose<4>(state,valid,touch)\n next=q.next\n victim=q.victim}"
    elif name == "MaxPeriodFibonacciLFSR_2":
        stock = (args.rtl / f"{name}.sv").read_text()
        pins = {"clock": "clock", "reset": "reset", "value": [f"io_out_{i}" for i in range(16)]}
        code = "pub mod PolicyCheck(clock:Clock,reset:Reset) -> (value:U16@[]) {value=p.random(clock,reset).value}"
    else:
        if name in ("LlcLocal", "LlcClients"):
            inputs, outputs, text, func = directory(args.rtl, name == "LlcLocal")
        else:
            cut = {
                "LlcLfsrStep": lfsr,
                "LlcDispatch": dispatch,
                "RobWalkControl": walk,
                "LlcTransition": transition,
            }[name]
            inputs, outputs, text, func = cut(args.rtl)
        pins = {key: key for key in inputs | outputs}
        ports = [
            f"  {mode} " + (f"[{w - 1}:0] " if w > 1 else "") + k
            for mode, fields in (("input", inputs), ("output", outputs))
            for k, w in fields.items()
        ]
        stock = f"module {name}(\n" + ",\n".join(ports) + "\n);\n" + text + "\nendmodule\n"

        def argspec(fields):
            return ",".join(f"{k}:U{v}" for k, v in fields.items())

        code = (
            f"pub comb PolicyCheck({argspec(inputs)}) -> ({argspec(outputs)}) {{\n  const q=p.{func}("
            + ",".join(inputs)
            + ")\n"
        )
        code += "".join(f"  {k}=q.{k}\n" for k in outputs) + "}"
    source.write_text('const p=import("Control")\n' + code + "\n")
    (work / "ref.sv").write_text(stock)
    (work / "impl.sv").write_text(hier.compiled_adapter(work, name, args.lhd, stock, source, pins))
