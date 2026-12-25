"""Additional in-place substitutions for the pinned XiangShan hierarchy."""
import re
import subprocess

import ifu_swap
import lec_blocks
import lsu_swap

L2 = ("SourceB", "MSHRCtl", "Slice")
FREE = ("StdFreeList", "StdFreeList_1", "StdFreeList_2", "StdFreeList_3")
CACHE = {"DCacheEccDetect_160", "DCacheEccCorrect", "MSHRSelector", "SourceB", "CMOUnit"}
SWAPS = CACHE | {"BusyTable", "ICacheReplacer"}
PATHS = {
    "CtrlBlock": ("Rename", "Dispatch"),
    "Rename": FREE,
    "Dispatch": ("BusyTable",),
    "ICache": ("ICacheReplacer",),
    "DCacheWrapper": ("DCache",),
    "DCache": ("LoadPipe", "MainPipe", "MissQueue"),
    "LoadPipe": ("DCacheEccDetect_160",),
    "MainPipe": ("DCacheEccCorrect",),
    "MissQueue": ("CMOUnit",),
    "Slice": ("MSHRCtl",),
    "MSHRCtl": ("MSHRSelector", "SourceB"),
}
PARENTS = {
    "Backend": ("CtrlBlock", "Region"),
    "Frontend": ("Ifu", "IBuffer", "ICache"),
    "MemBlock": ("NewLoadUnit", "DCacheWrapper"),
}


def snapshot(name, work, stock, lhd, adapter):
    _, inputs, _ = ifu_swap.interface(stock, name)
    width = inputs["io_enqData_value"].width + 1
    folder = work / name
    folder.mkdir()
    source = lec_blocks.specialize(folder, lec_blocks.HERE / "SnapshotPorts.prp", lec_blocks.BACK / "Snapshot.prp")
    text = source.read_text()
    if text.count("Bits=7") != 1:
        raise ValueError("Review SnapshotPorts parameters")
    source.write_text(text.replace("Bits=7", f"Bits={width}"))
    pins = dict(clock="clock", reset="reset", enq="io_enq", deq="io_deq", redirect="io_redirect",
                data=["io_enqData_value", "io_enqData_flag"],
                flush=[f"io_flushVec_{i}" for i in range(4)],
                slots=[f"io_snapshots_{i}_{field}" for i in range(4) for field in ("value", "flag")])
    return adapter(folder, name, lhd, stock, source, pins)


def icache(work, stock, lhd, adapter):
    name = "ICacheReplacer"
    _, inputs, _ = ifu_swap.interface(stock, name)
    sets = 1 << inputs["io_victim_req_bits_vSetIdx"].width
    source = lec_blocks.specialize(work / name, lec_blocks.CACHE / "ICacheReplacer.prp", iSets=sets)
    pins = dict(clock="clock", reset="reset", allocate="io_victim_req_valid",
                row="io_victim_req_bits_vSetIdx", victim="io_victim_resp_way")
    for port, suffix in [("sets", "bits_vSetIdx"), ("valid", "valid"), ("ways", "bits_way")]:
        pins[port] = [f"io_touch_req_{i//2}_{i%2}_{suffix}" for i in range(4)]
    return adapter(work, name, lhd, stock, source, pins)


def scoreboard(work, stock, lhd):
    """Leave the load dependency pipeline and physical register state in place."""
    size = int(re.search(r"^  wire +\[(\d+):0\] +table_0 =", stock, re.M)[1]) + 1
    source = lec_blocks.specialize(work / "busy", lec_blocks.BACK / "BusyTable.prp", intPregs=size)
    path = work / "BusyTable.v"
    subprocess.run([lhd, "compile", source, "--emit", path, "--workdir", work / "compile_busy",
                    "--diag-fmt", "pretty"], check=True)
    body = path.read_text()
    _, inputs, outputs = ifu_swap.interface(stock, "BusyTable")
    _, ip, op = ifu_swap.interface(body, "BusyTable")
    # The per-register wakeup reduction has a different temporary name in
    # each elaboration. Capture the signal, never its Chisel logic.
    updates = re.compile(r"^        table_r_(\d+) <=\s+~\((\w+) \| wbMask\[(\d+)\]\)[^;]+;", re.M)
    wake = {}

    def drive(m):
        reg, signal, idx = m.groups()
        if int(idx) + 1 != int(reg) or int(reg) in wake:
            raise ValueError(m[0])
        wake[int(reg)] = signal
        return f"        table_r_{reg} <= prpBusy[{idx}];"

    text = updates.sub(drive, stock)
    if set(wake) != set(range(1, size)):
        raise ValueError(f"Check BusyTable updates ({len(wake)} for {size} registers)")
    n = op["ready"].width
    lanes = ip["valid"].width
    for i in range(n):
        text = lsu_swap.replace(text, rf"^  assign io_read_{i}_resp =[^;]+;", f"  assign io_read_{i}_resp = prpReady[{i}];")
    if (len([p for p in outputs if p.endswith("_resp")]) != n or
            len([p for p in inputs if p.startswith("io_allocPregs") and p.endswith("_valid")]) != lanes or
            inputs["io_read_0_req"].width * n != ip["request"].width or
            inputs["io_allocPregs_0_bits"].width * lanes != ip["bypass"].width):
        raise ValueError("Review BusyTable ports")
    wires = f"\n  wire [{size-2}:0] prpBusy;\n  wire [{n-1}:0] prpReady;\n"
    pins = dict(allocate="allocMask", write="wbMask", current="table_0", busy="prpBusy", ready="prpReady",
                wake=lsu_swap.join(wake[i] for i in range(size-1, 0, -1)),
                cancel=lsu_swap.join(f"ldCancelMask_ld2Cancel_{i}" for i in range(size-1, 0, -1)),
                request=lsu_swap.join(f"io_read_{i}_req" for i in reversed(range(n))),
                valid=lsu_swap.join(f"io_allocPregs_{i}_valid" for i in reversed(range(lanes))),
                bypass=lsu_swap.join(f"io_allocPregs_{i}_bits" for i in reversed(range(lanes))))
    inst = "  XsPrpBusyTable_BusyTable updateTable(\n" + ",\n".join(f"    .{k}({v})" for k, v in pins.items()) + "\n  );\n"
    text = text.replace("\n);", "\n);" + wires, 1).replace("endmodule", inst + "endmodule", 1)
    return ifu_swap.namespace(body, "BusyTable") + "\n" + text


def source_b(work, stock):
    _, inputs, _ = ifu_swap.interface(stock, "SourceB")
    widths = tuple(inputs["io_task_bits_" + k].width for k in ("set", "tag", "alias"))
    banks, l2sets, sets = {(8, 34, 1): (1, 256, 64), (10, 30, 2): (4, 1024, 256)}[widths]
    # The stored GrantAck number has the source ID width, not the
    # number of bits used to index the pending grant vector.
    wait_widths = re.findall(r"^  reg +\[(\d+):0\] +probes_\d+_waitG;", stock, re.M)
    if len(wait_widths) != 4 or len(set(wait_widths)) != 1:
        raise ValueError("Review SourceB GrantAck widths")
    cache = lec_blocks.CACHE
    return lec_blocks.specialize(work / "source", cache / "SourceB.prp", cache / "L2DirectoryPipe.prp",
                                 cache / "DataECC.prp", cache / "RRIP.prp", l2Banks=banks, l2Sets=l2sets, sets=sets,
                                 sourceBits=int(wait_widths[0]) + 1)


def probe_arbiter(work, name, stock, rtl, lhd, adapter):
    source = source_b(work, (rtl / "SourceB.sv").read_text())
    pins = dict(clock="clock", reset="reset", ready="io_out_ready", issue="io_out_valid",
                pending=[f"io_in_{i}_valid" for i in range(4)], accept=[f"io_in_{i}_ready" for i in range(4)])
    for field in ("opcode", "param", "alias", "index", "tag"):
        suffix = "set" if field == "index" else field
        pins[f"chosen.{field}"] = f"io_out_bits_{suffix}"
        for i in range(4):
            pins[f"probes.{i}.{field}"] = f"io_in_{i}_bits_{suffix}"
    return adapter(work, name, lhd, stock, source, pins, "ProbeSelect")


def icache_state(stock, compiled):
    """Match logical rows to banked, postorder PLRU state."""
    for name in ("victimVSetIdx", "victimWay", "victimValid"):
        yield name, "translated." + name
    # Read the row parameter, not the compiler's global loop ordinal.
    rows = re.findall(r" (u_loop_\d+__li\d+)\(\s*\.j\(\d+'sd(\d+)\)", compiled)
    count = len(re.findall(r"^  reg +\[\d+:0\] +state_vec_\w+;", stock, re.M))
    if not count or len(rows) != count or {int(j) for _, j in rows} != set(range(count)):
        raise ValueError("Review ICacheReplacer row mapping")
    for inst, row in rows:
        index = int(row)
        bank = "1_" if index % 2 else ""
        yield f"state_vec_{bank}{index//2}", f"translated.{inst}.tree"


def source_state(compiled):
    """Relate each grant wait, payload and arbiter register to its owner."""
    slots = sorted(map(int, re.findall(r"^reg occupied__li(\d+);", compiled, re.M)))
    if len(slots) != 4 or slots[-1] - slots[0] != 3:
        raise ValueError("Review SourceB slot mapping")
    for i, ordinal in enumerate(slots):
        for old, new in (("valid", "occupied"), ("rdy", "eligible"), ("waitG", "waitG")):
            yield f"probes_{i}_{old}", f"impl.{new}__li{ordinal}"
        for field in ("alias", "set", "tag", "opcode", "param"):
            key = "index" if field == "set" else field
            yield f"probes_{i}_task_{field}", f"impl.payload__li{ordinal}.{key}"
    arb, = re.findall(r"^ProbeArb (\w+)\(", compiled, re.M)
    prefix = f"impl.selected.{arb}."
    yield "issueArb.selLow", prefix + "selLow"
    for pair in ("highArb", "lowArb"):
        for mask in ("pendingMask", "rrGrantMask"):
            yield f"issueArb.{pair}.{mask}", f"{prefix}{pair}.{mask}"


def state_map(work, modules):
    pairs = []
    # All four free lists use the same relative names. Their payload
    # widths differ, so LHD resolves the pairs inside each definition.
    if any(name.startswith("SnapshotGenerator") for name in modules):
        for field in ("flag", "value"):
            pairs.extend([(f"snptEnqPtr_{field}", f"translated.r.put.{field}"),
                          (f"snptDeqPtr_{field}", f"translated.r.take.{field}")])
            for i in range(4):
                pairs.append((f"snapshots_{i}_{field}", f"translated.r.slot__li{i}.{field}"))
        pairs.extend((f"snptValids_{i}", f"translated.r.present__li{i}") for i in range(4))
    if "CMOUnit" in modules:
        cmo = {"state": "phase", "req_opcode": "code", "req_address": "addr", "denied": "failed",
               "corrupt": "damaged", "no_pending": "drained",
               "io_wfi_wfiSafe_last_REG": "idle"}
        if "io_channel_sel" in modules["CMOUnit"][0]:
            cmo["req_channel"] = "selected"
        pairs.extend((key, "impl." + value) for key, value in cmo.items())
    if "VTypeGen" in modules:
        for old, new in (("vtypeSpec", "speculative"), ("vtypeArch", "arch")):
            for field in ("illegal", "vma", "vta", "vsew", "vlmul"):
                pairs.append((f"{old}_{field}", f"translated.g.{new}.{field}"))
    if "DCacheEccCorrect" in modules:
        ways = re.findall(r"^  reg +\[\d+:0\] +tag_(\d+);", modules["DCacheEccCorrect"][0], re.M)
        if not ways:
            raise ValueError("Review ECC tag ways")
        for way in ways:
            pairs.extend([(f"tag_{way}", f"impl.saved__li{way}"),
                          (f"tagErrorMask_{way}", f"impl.mask__li{way}")])
    if "IfuUncacheUnit" in modules:
        fetch = {"uncacheState": "state", "uncachePAddr_addr": "saved.address",
                 "isMmio": "saved.mmio", "itlbPbmt": "saved.pbmt",
                 "uncacheFinish": "result.valid", "uncacheData": "result.bits",
                 "uncacheException_value": "result.exception", "uncacheNeedResend": "result.resend"}
        pairs.extend((key, "translated.u." + value) for key, value in fetch.items())
    if "ICacheReplacer" in modules:
        pairs.extend(icache_state(modules["ICacheReplacer"][0], (work / "ICacheReplacer.v").read_text()))
    if "SourceB" in modules:
        pairs.extend(source_state((work / "SourceB.v").read_text()))
    if pairs:
        if any(len(set(side)) != len(pairs) for side in zip(*pairs)):
            raise ValueError("Every mapped state must have a unique partner")
        (work / "state.map").write_text("".join(f"{a}={b}\n" for a, b in pairs))
