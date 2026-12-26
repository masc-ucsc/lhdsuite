"""Count mapped standard cells by occurrence and compare corresponding subtrees."""

import csv
import json
import re
from collections import Counter, namedtuple

Counts = namedtuple("Counts", "cells flops latches banks bits")


def decoded(name):
    if name.startswith("safeinst_"):
        return bytes.fromhex(name[9:]).decode()
    return name


def collect(folder, audit, top):
    db = json.loads((folder / "index.json").read_text())
    modules = db["modules"]
    mapped = {}
    for path in sorted(folder.glob("b*/mapped.json")):
        for name, stat in json.loads(path.read_text())["modules"].items():
            t = name.removeprefix("\\")
            assert t not in mapped and not stat["num_processes"] and not stat["num_memories"]
            m = modules[t]
            cells = Counter(stat["num_cells_by_type"])
            # Removing exactly the expected hierarchy and memory instances
            # must leave a nonnegative histogram of only mapped cells.
            cells.subtract(m["sub"].values())
            cells["$mem_v2"] -= len(m["ram"])
            for k, v in cells.items():
                if v and (v < 0 or not k.endswith("_ASAP7_75t_R")):
                    raise ValueError((path, m["name"], k, v))
            flops = sum(v for k, v in cells.items() if k.startswith("DFF"))
            latches = sum(v for k, v in cells.items() if k.startswith(("DHL", "DLL")))
            mapped[t] = Counts(sum(cells.values()), flops, latches, 0, 0)
    if set(modules) != set(mapped):
        raise ValueError("Missing mappings: " + str(set(modules) - set(mapped)))

    instances = {}
    names = {}
    local_flops = {}
    ram = Counter()

    def visit(path, t):
        m = modules[t]
        names[path] = m["name"]
        local_flops[path] = mapped[t].flops
        # Exclude the entire single-array leaf including any internal
        # registered address, enable gating and X-generation logic.
        if m["ram"]:
            assert len(m["ram"]) == 1 and not m["sub"]
            depth, width = m["ram"][0]
            ram[path, depth, width] += 1
            instances[path] = Counts(0, 0, 0, 1, depth * width)
            return
        total = list(mapped[t])
        for inst, child in m["sub"].items():
            if child.startswith("SRAM_"):
                depth, width = map(int, re.match(r"SRAM_(\d+)x(\d+)_", child).groups())
                # Flattened helpers retain the original instance path.
                owner = (path + "." + inst.rpartition(".")[0]).strip(".")
                ram[owner, depth, width] += 1
                total[3] += 1
                total[4] += depth * width
            else:
                p = (path + "." + decoded(inst)).lstrip(".")
                visit(p, child)
                total = [x + y for x, y in zip(total, instances[p])]
        instances[path] = Counts(*total)

    visit("", db["root"])
    expected = Counter()
    packed = Counter()
    emitted = None
    for line in audit.read_text().splitlines():
        r = json.loads(line)
        if r.get("realization") == "inferred-ram":
            p = r["path"].removeprefix(top + ".").removesuffix("." + r["name"])
            # Whole-array transfers with no row ports can become a packed
            # register in emitted SV. Verify the exact owner and both packed
            # dimensions before accounting for these bits as standard cells.
            if r.get("whole_array_read") and r.get("whole_array_write") and r.get("ports") == []:
                if emitted is None:
                    emitted = (folder.parent / "WideSystem.v").read_text()
                tag = "__lhdmem_h" + r["name"].encode().hex() + "_e_data"
                declaration = f'reg [{r["depth"]-1}:0][{r["width"]-1}:0] {tag};'
                body = emitted.partition("module " + names[p] + "(")[2].partition("endmodule")[0]
                if declaration in body and not r["reads"] and not r["writes"]:
                    packed[p] += r["bits"]
                    continue
            expected[p, r["depth"], r["width"]] += 1
    for path, bits in packed.items():
        if local_flops[path] < bits:
            raise ValueError(f"{path} has fewer mapped flops than packed state bits")
    if ram != expected:
        raise ValueError((ram - expected, expected - ram))
    return instances, names


def groups(pairs):
    # The front and L1 boundaries move between the two implementations.
    # Keep the top-level partition disjoint. Detail rows overlap.
    yield "Tile", "", ""
    yield "Fetch", "core.frontend -core.frontend.inner_icache", "cpu.front cpu.q"
    yield (
        "Execution",
        "core.backend core.memBlock -core.memBlock.inner_dcache.dcache",
        "cpu.back cpu.unit cpu.issue sb vlane page",
    )
    yield (
        "Other",
        "-core.frontend -core.backend -core.memBlock -l2top.inner_l2cache",
        "-cpu.front -cpu.q -cpu.back -cpu.unit -cpu.issue -sb -vlane -page -cache.i -cache.d -cache.l2",
    )
    with pairs.open() as f:
        blocks = list(csv.DictReader(f))
    for r in blocks:
        yield r["block"], r["stock_path"], r["pyrope_path"]
    directories = [r for r in blocks if r["block"].startswith("Directory")]
    assert len(directories) == 4
    yield "L2Directories", *(" ".join(r[k] for r in directories) for k in ("stock_path", "pyrope_path"))
    yield "IntRegion", "core.backend.inner_intRegion", "cpu.back.dp cpu.back.queues"
    yield "LSQ", "core.memBlock.inner_lsq", "cpu.back.lq cpu.back.raw cpu.back.rar cpu.back.sq"
    yield (
        "PhysicalRegFiles",
        (
            "core.backend.inner_intRegion.intDataPath.intRegFile "
            "core.backend.inner_fpRegion.fpRegFile core.backend.inner_vecRegion.vfRegFile"
        ),
        None,
    )
    yield "MicroBtb", "core.frontend.inner_bpu.ubtb", "cpu.front.tiny"
    yield "Ras", "core.frontend.inner_bpu.ras core.frontend.inner_bpu.uras", "cpu.front.ret"
    yield "LoadQueueReplay", "core.memBlock.inner_lsq.loadQueue.loadQueueReplay", "cpu.back.lq.replayQ"
    yield "LoadQueue", "core.memBlock.inner_lsq.loadQueue", "cpu.back.lq cpu.back.raw cpu.back.rar"
    yield "Rename", "core.backend.inner_ctrlBlock.rename", "cpu.back.rat"
    yield "Vector", "core.backend.inner_vecRegion", "cpu.unit.vec"
    yield "FPRegion", "core.backend.inner_fpRegion", None
    yield "MissQueue", "core.memBlock.inner_dcache.dcache.missQueue", "cache.d.mq"


def measure(tree, expr):
    if expr is None:
        return None
    result = list(tree[""]) if not expr or expr.startswith("-") else [0] * 5
    for path in expr.split():
        scale = -1 if path.startswith("-") else 1
        result = [x + scale * y for x, y in zip(result, tree[path.lstrip("-")])]
    return Counts(*result)


def report(stock, pyrope, audit, dest, pairs):
    dest.mkdir(parents=True, exist_ok=True)
    xs, xnames = collect(stock, audit / "stock/mem", "XSTile")
    pp, pnames = collect(pyrope, audit / "top/mem", "WideSystem.WideSystem")
    with (dest / "blocks.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        fields = ["block", "stock_path", "pyrope_path"]
        for name in Counts._fields:
            fields.extend([side + "_" + name for side in ("stock", "pyrope", "delta")])
        writer.writerow(fields)
        rows = {}
        for name, a, b in groups(pairs):
            x, y = measure(xs, a), measure(pp, b)
            rows[name] = x, y
            values = [name, a if a else "XSTile", b if b != "" else "WideSystem"]
            for i, v in enumerate(x):
                values.extend([v, y[i], y[i] - v] if y else [v, None, None])
            writer.writerow(values)
        parts = ["Fetch", "Execution", "ICache", "DCache", "CoupledL2", "Other"]
        for side in (0, 1):
            assert tuple(map(sum, zip(*(rows[k][side] for k in parts)))) == rows["Tile"][side]
    with (dest / "hotspots.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["side", "instance", "module", *Counts._fields])
        for label, tree, names in [("stock", xs, xnames), ("pyrope", pp, pnames)]:
            for path, c in sorted(tree.items(), key=lambda x: (-x[1].cells, x[0])):
                if path and path.count(".") <= 5 and c.cells >= 20000:
                    writer.writerow([label, path, names[path].split("__")[0], *c])
