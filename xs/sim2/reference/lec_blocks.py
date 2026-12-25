"""Pin adapters for block LEC. Use the stock module body verbatim."""
from pathlib import Path
import shutil

import ifu_swap
import serial_swap

HERE = Path(__file__).resolve().parent
XS = HERE.parents[1]
CACHE = XS / "cache/pyrope2"
BACK = XS / "backend/pyrope2"

SMALL_ICACHE = {f"ICacheReplacer{n}": n for n in (4, 16)}
SMALL_TYPES = {f"VTypeGen{n}": n for n in (2, 4)}
SMALL_AGES = {"Age3x2": (3, 1, 2), "Age4x1": (4, 1, 1), "Age4x2": (4, 1, 2)}
CASES = ["RvcExpander", "InstrBoundary", "IfuUncacheUnit", "VectorMove", "VTypeGen",
         "DCacheEccDetect", "DCacheEccDetect_160", "DCacheEccCorrect",
         "MSHRSelector", "VSetFuncUnit", "CMOUnit", "ICacheReplacer"]


def adapt(text, name, mapping, debug=()):
    """Translate flat pins and check complete coverage in both directions."""
    _, inputs, outputs = ifu_swap.interface(text, name)
    pins = {}
    ports = []
    for key, net in mapping.items():
        lanes = [net] if isinstance(net, str) else net
        table = inputs if lanes[0] in inputs else outputs
        width = sum(table[k].width for k in lanes)
        direction = "input" if table is inputs else "output"
        size = f"[{width - 1}:0] " if width > 1 else ""
        ports.append(f"{direction} {size}{key}")
        offset = 0
        for lane in lanes:
            if lane in pins:
                raise ValueError(f"{name}: duplicate {lane}")
            n = table[lane].width
            pins[lane] = key if n == width else f"{key}[{offset}+:{n}]"
            offset += n
    for key in debug:
        if key not in outputs or key in pins:
            raise ValueError(f"{name}: unexpected debug output {key}")
        pins[key] = ""
    missing = (inputs.keys() | outputs.keys()) - pins.keys()
    if missing:
        raise ValueError(f"{name}: unmapped ports {missing}")
    return "module Ref(\n  " + ",\n  ".join(ports) + "\n);\n", pins


def check_cache_ports(small, rtl):
    stock = (rtl / "ICacheReplacer.sv").read_text()
    standalone = (small / "ICacheReplacer256.sv").read_text()
    if ifu_swap.interface(stock, "ICacheReplacer")[1:] != ifu_swap.interface(standalone, "ICacheReplacer")[1:]:
        raise ValueError("Standalone ICacheReplacer ports disagree with DefaultConfig")


def specialize(work, source, *dependencies, **params):
    """Preserve relative imports and change only the standard configuration."""
    for path in (source, *dependencies, XS / "common/pyrope2/XSConfig.prp"):
        dest = work / path.relative_to(XS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    cfg = work / "common/pyrope2/XSConfig.prp"
    text = cfg.read_text()
    sig = "pub const standard = params()"
    if text.count(sig) != 1:
        raise ValueError("Review XSConfig parameters")
    overrides = ",".join(f"{key}={value}" for key, value in params.items())
    cfg.write_text(text.replace(sig, f"pub const standard = params({overrides})"))
    return work / source.relative_to(XS)


def vtype_pins(width):
    pins = dict(clock="clock", reset="reset")
    pins.update(update="in_canUpdateVType", commit="in_commitVType_vtype_valid",
                setVl="in_commitVType_hasVsetvl", walk="in_walkVType_valid", toArch="in_walkToArchVType")
    for key, suffix in (("inst", "bits"), ("valid", "valid")):
        pins[key] = [f"in_insts_{i}_{suffix}" for i in range(width)]
    fields = ("vlmul", "vsew", "vta", "vma", "illegal")
    for key, prefix in (("walked", "in_walkVType_bits"), ("fromVl", "in_vsetvlVType"),
                        ("committed", "in_commitVType_vtype_bits")):
        pins[key] = [f"{prefix}_{field}" for field in fields]
    for key, prefix in (("current", "out_vtype"), ("prior", "out_specvtype")):
        pins[key] = [f"{prefix}_{i}_{field}" for i in range(width) for field in fields]
    return pins


def uncache_pins():
    pins = dict(clock="clock", reset="reset")
    pins.update(accept="io_toUncache_req_ready", empty="io_pipelineEmpty", first="io_isFirstInstr",
                flush="io_flush", stall="io_ifuStall", valid="io_req_valid", addr="io_req_bits_paddr_addr",
                mmio="io_req_bits_isMmio", pbmt="io_req_bits_pbmt", beat="io_fromUncache_resp_valid",
                data="io_fromUncache_resp_bits_data", corrupt="io_fromUncache_resp_bits_corrupt",
                denied="io_fromUncache_resp_bits_denied", retry="io_fromUncache_resp_bits_needResend",
                address="io_toUncache_req_bits_addr_addr", memory="io_toUncache_req_bits_memBackTypeMM",
                nc="io_toUncache_req_bits_memPageTypeNC", ready="io_req_ready", send="io_toUncache_req_valid",
                response="io_resp_valid", bits="io_resp_bits_uncacheData",
                exception="io_resp_bits_exception_value", resend="io_resp_bits_needResend")
    return pins


def prepare(name, rtl, work, instantiate):
    text = (rtl / f"{name}.sv").read_text() + "\n"
    impl = CACHE / (name + ".prp")
    bound = None
    sets = SMALL_ICACHE.get(name, 256)
    width = SMALL_TYPES.get(name, 8)
    if name in SMALL_ICACHE:
        impl = specialize(work, CACHE / "ICacheReplacer.prp", XS / "common/pyrope2/TreePLRU.prp", iSets=sets)
        name = "ICacheReplacer"
    elif name in SMALL_TYPES:
        name = "VTypeGen"
    pins = dict(clock="clock", reset="reset")
    if name == "RvcExpander":
        impl = HERE / "RvcCheck.prp"
        pins = dict(x="io_in", fsOff="io_fsIsOff", bits="io_out_bits", illegal="io_ill")
    elif name == "VTypeGen":
        impl = HERE / "TypeCheck.prp"
        if width == 8:
            text += (rtl / "VSetFuncUnit.sv").read_text() + "\n"
            bound = 4
        else:
            impl = specialize(work, impl, BACK / "VTypeGen.prp", decodeWidth=width)
            bound = 6
        pins = vtype_pins(width)
    elif name == "IfuUncacheUnit":
        impl = HERE / "UncacheCheck.prp"
        bound = 8
        pins = uncache_pins()
    elif name == "InstrBoundary":
        impl = HERE / "BoundaryCheck.prp"
        ports = """module Ref(input [31:0] blockSel, maybeRvc, input [4:0] firstEnd, totalEnd,
  input [5:0] firstSize, input firstHalf, secondValid, taken, input [159:0] index,
  output [31:0] ends, output firstPartial, totalPartial, output [607:0] raw);
"""
        pins = dict(clock="1'b0", reset="1'b0", io_req_valid="1'b1", io_req_firstInstrIsHalfRvi="firstHalf",
                    io_req_fetchBlock_0_takenCfiOffset_valid="taken", io_req_fetchBlock_0_takenCfiOffset_bits="firstEnd",
                    io_req_fetchBlock_0_size="firstSize", io_req_fetchBlock_1_valid="secondValid",
                    io_req_ifuData_maybeRvcMap="maybeRvc", io_req_ifuData_blockSel="blockSel",
                    io_req_totalEndPos="totalEnd", io_resp_firstEndIsHalfRvi="firstPartial",
                    io_resp_totalEndIsHalfRvi="totalPartial")
        for i in range(32):
            pins[f"io_req_ifuData_index_{i}"] = f"index[{5*i}+:5]"
            pins[f"io_resp_instrEndMask_{i}"] = f"ends[{i}]"
            offset = 19*i
            for field, width in (("valid", 1), ("isRvc", 1), ("blockSel", 1), ("isCrossBlockInstr", 1),
                                 ("startOffset", 5), ("endOffset", 5), ("index", 5)):
                pins[f"io_resp_rawInstrVec_{i}_{field}"] = f"raw[{offset}+:{width}]"
                offset += width
        # The last parcel has no successor. CIRCT removes this constant output.
        ports += "  assign " + pins.pop("io_resp_rawInstrVec_31_isCrossBlockInstr") + " = 1'b0;\n"
    elif name == "VectorMove":
        impl = BACK / "VectorMove.prp"
        # Expand the architectural predicate into Yunsuan's per-byte enables.
        ports = """module Ref(input [127:0] a, b, mask, input [63:0] scalar, input [7:0] index,
  input [1:0] sew, input broadcast, vm, output [127:0] result, operand);
  wire [7:0] base = index & (8'hff << (4-sew));
  wire [15:0] byteEnable;
  for (genvar j=0; j<16; j++)
    assign byteEnable[j] = index[7] ? 1'b0 : mask[base[6:0] + (j>>sew)];
  wire [127:0] src = broadcast ? {64'b0,scalar} : b;
  wire [4:0] op = {2'b0,broadcast,sew};
  VectorMove unmasked(.io_in_bits_opcode(op), .io_in_bits_info_vm(1'b1),
    .io_in_bits_info_vsew(sew), .io_in_bits_vs2(a), .io_in_bits_vs1(src),
    .io_in_bits_mask('1), .io_out_bits_vd(operand));
"""
        pins = dict(io_in_bits_opcode="op", io_in_bits_info_vm="vm", io_in_bits_info_vsew="sew",
                    io_in_bits_vs2="a", io_in_bits_vs1="src", io_in_bits_mask="byteEnable", io_out_bits_vd="result")
    elif name.startswith("DCacheEccDetect"):
        if name.endswith("_160"):
            impl = CACHE / "DCacheTagDetect.prp"
        pins = {k: "io_" + k for k in ("encoded", "valid", "errorMask", "correctable", "uncorrectable")}
    elif name == "DCacheEccCorrect":
        bound = 6
        pins["tagEnable"] = "io_tagEnable"
        for key in ("tag", "tagErrorMask", "correctedTag", "data", "dataErrorMask", "correctedData"):
            count = 4 if "tag" in key.lower() else 32
            pins[key] = [f"io_{key}_{i}" for i in range(count)]
    elif name == "MSHRSelector":
        # CIRCT prunes idle[15]. The last slot is the mux default.
        ports = "module Ref(input [15:0] idle, output [15:0] chosen);\n"
        pins = {f"io_idle_{i}": f"idle[{i}]" for i in range(15)}
        pins["io_out_bits"] = "chosen"
    elif name == "VSetFuncUnit":
        impl = BACK / "VSetFuncUnit.prp"
        _, pins = serial_swap.vector(text, ifu_swap.interface)
        pins["kind"] = list(reversed(pins["kind"].strip("{}").split(", ")))
    elif name == "CMOUnit":
        pins.update({k: "io_" + v for k, v in dict(
            valid="req_valid", opcode="req_bits_opcode", address="req_bits_address", accept="req_chanA_ready",
            grant="resp_chanD_valid", denied="resp_chanD_bits_denied", corrupt="resp_chanD_bits_corrupt",
            ready="resp_to_lsq_ready", sleep="wfi_wfiReq", available="req_ready", send="req_chanA_valid",
            command="req_chanA_bits_opcode", target="req_chanA_bits_address", receive="resp_chanD_ready",
            response="resp_to_lsq_valid", reject="resp_to_lsq_bits_denied", poison="resp_to_lsq_bits_corrupt",
            safe="wfi_wfiSafe", channel="channel_sel").items()})
        bound = 6
    elif name == "ICacheReplacer":
        pins.update(allocate="io_victim_req_valid", row="io_victim_req_bits_vSetIdx", victim="io_victim_resp_way")
        for port, suffix in [("sets", "bits_vSetIdx"), ("valid", "valid"), ("ways", "bits_way")]:
            pins[port] = [f"io_touch_req_{i//2}_{i%2}_{suffix}" for i in range(4)]
        bound = 6 if sets == 4 else 4
    else:
        raise ValueError(name)
    if name in ("MSHRSelector", "VectorMove", "InstrBoundary"):
        _, inputs, outputs = ifu_swap.interface(text, name)
        if set(pins) != inputs.keys() | outputs.keys():
            raise ValueError(f"{name}: review interface")
    else:
        ports, pins = adapt(text, name, pins)
    ref = work / "ref.sv"
    ref.write_text("`define SYNTHESIS\n" + text + ports + instantiate(name, pins) + "endmodule\n")
    return ref, impl, f"{impl.stem}.{impl.stem}", bound
