"""Specialize the full RAT and free-list implementations for the split Chisel RTL."""
import re
import subprocess

import ifu_swap
import lec_blocks

TABLES = tuple("RenameTable" + (f"_{i}" if i else "") for i in range(4))
LISTS = tuple(name.replace("RenameTable", "StdFreeList") for name in TABLES)


def emit(work, name, stock, lhd):
    header, ins, outs = ifu_swap.interface(stock, name)
    folder = work / name
    folder.mkdir()
    pins = {k: k for k in ("clock", "reset")}
    pins["redirect"] = "io_redirect"
    for key, port in (("enq", "snptEnq"), ("deq", "snptDeq"), ("select", "snptSelect"), ("useSaved", "useSnpt")):
        pins["control." + key] = "io_snpt_" + port
    wires = []
    used = set()

    def lanes(pattern, count):
        return "{" + ", ".join(pattern.format(i) for i in reversed(range(count))) + "}"

    snapshots = sum(k.startswith("io_snpt_flushVec_") for k in ins)
    pins["control.flush"] = lanes("io_snpt_flushVec_{}", snapshots)
    base = name.split("_")[0]
    width = sum(k.startswith("io_allocateReq_") for k in ins)
    commit = sum(k.startswith("io_old_pdest_") for k in outs)
    if name in LISTS:
        commit = sum(k.startswith("io_freeReq_") for k in ins)
        size = len(re.findall(r"^  reg +\[\d+:0\] +freeList_\d+;", stock, re.M))
        first = int(re.search(r"freeList_0 <= \d+'h([0-9A-Fa-f]+);", stock)[1], 16)
        params = dict(physical=first + size, first=first, B=outs["io_allocatePhyReg_0"].width)
        pins.update(allocate="io_doAllocate", commit="io_commit_doCommit", walk="io_walk",
                    canAllocate="io_canAllocate", available="", perf=lanes("io_perf_{}_value", 4))
        for key, field in (("request", "allocateReq"), ("candidate", "allocatePhyReg"), ("walkReq", "walkReq"),
                           ("archAlloc", "commit_archAlloc"), ("release", "freeReq"), ("tags", "freePhyReg")):
            pins[key] = lanes(f"io_{field}_{{}}", width if key in ("candidate", "request") else commit)
    else:
        width = commit
        count = sum(k.startswith("io_readPorts_") for k in outs)
        size = len(re.findall(r"^  reg +\[\d+:0\] +arch_table_\d+;", stock, re.M))
        bits = outs["io_old_pdest_0"].width
        params = dict(N=size, B=bits, sources=count // width, identity="false" if name == TABLES[0] else "true")
        pins.update(valid="", base="specBase", committed="archBase", old=lanes("io_old_pdest_{}", commit),
                    result=lanes("io_readPorts_{}_data", count),
                    free=lanes("io_need_free_{}", commit) if "io_need_free_0" in outs else "")
        wires.append(f"  wire [{size*bits-1}:0] specBase, archBase;")
        for key in outs:
            if key.startswith(("io_diffRatBase_", "io_debug_rdata_", "io_debug_vl")):
                bus = "specBase" if key.startswith("io_diffRatBase_") else "archBase"
                index = 0 if key == "io_debug_vl" else int(key.split("_")[-1])
                assert index < size
                wires.append(f"  assign {key} = {bus}[{index*bits}+:{bits}];")
                used.add(key)
        for i in range(count):
            pins[f"reads.{i}.hold"] = f"io_readPorts_{i}_hold"
            pins[f"reads.{i}.addr"] = f"io_readPorts_{i}_addr" if size > 1 else "1'b0"
        for bank in ("spec", "arch"):
            for i in range(commit):
                for field in ("addr", "enable", "data"):
                    net = f"io_{bank}WritePorts_{i}_" + ("wen" if field == "enable" else field)
                    pins[f"{bank}.{i}.{field}"] = "1'b0" if size == 1 and field == "addr" else net

    if not min(size, width, commit, snapshots):
        raise ValueError(f"Review {name} geometry")
    source = lec_blocks.specialize(folder, lec_blocks.BACK / (base + ".prp"), lec_blocks.BACK / "Snapshot.prp",
                                   renameWidth=width, rabWidth=commit, snapshots=snapshots)
    text = source.read_text()
    start = text.index("pub mod " + base + "<")
    end = text.index(">(", start)
    signature = text[start:end]
    for key, value in params.items():
        signature, n = re.subn(rf"\b{key}=\w+", f"{key}={value}", signature, count=1)
        if not n:
            raise ValueError(key)
    source.write_text(text[:start] + signature + text[end:])
    path = folder / (base + ".v")
    subprocess.run([lhd, "compile", source, "--top", f"{base}.{base}", "--emit", path,
                    "--workdir", folder / "compile", "--diag-fmt", "pretty"], check=True)
    generated = path.read_text()
    _, pi, po = ifu_swap.interface(generated, base)
    if pins.keys() != pi.keys() | po.keys():
        raise ValueError((name, pins.keys() ^ (pi.keys() | po.keys())))
    connections = []
    for port, expr in pins.items():
        side = ins if port in pi else outs
        names = re.findall(r"\bio_\w+|\bclock\b|\breset\b", expr)
        if names and sum(side[p].width for p in names) != (pi | po)[port].width:
            raise ValueError((name, port, expr))
        used.update(names)
        connections.append(f"    .\\{port} ({expr})")
    if used != ins.keys() | outs.keys():
        raise ValueError((name, used ^ (ins.keys() | outs.keys())))
    return "\n".join([ifu_swap.namespace(generated, name), header, *wires, f"  XsPrp{name}_{base} impl(",
                      ",\n".join(connections), "  );", "endmodule", ""])
