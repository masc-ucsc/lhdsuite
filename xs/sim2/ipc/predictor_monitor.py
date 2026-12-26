"""Observe predictor production, consumption, overrides and training on a scratch wide core."""


def instrument(edit, names):
    stages = {
        "lookup": (
            "bp.produce",
            {
                "pc": "bp.start",
                "ahead": "early.hit",
                "micro": "tiny.hit",
                "taken": "guess.taken",
                "pos": "guess.position",
                "target": "guess.target",
                "hits": "matches",
                "base": "base",
                "quick": "quick.taken",
                "full": "full.taken",
                "chain": "bp.linked",
            },
        ),
        "s1": (
            "fire1",
            {
                "pc": "ip",
                "taken": "one.taken",
                "pos": "one.cfi.position",
                "target": "one.target",
                "ahead": "saved.ahead",
                "hits": "saved.matches",
                "base": "saved.base",
            },
        ),
        "s2": (
            "fire2",
            {
                "pc": "second.cfi.start << 1",
                "taken": "second.taken",
                "pos": "second.cfi.position",
                "target": "second.target",
                "override": "override2",
            },
        ),
        "s3": (
            "fire3",
            {
                "pc": "start",
                "taken": "late.taken",
                "pos": "late.cfi.position",
                "target": "actual",
                "override": "override3",
                "miss": "s3.miss",
                "tage": "s3.banks.directions",
                "sc": "s3.banks.scUsed",
            },
        ),
        "train": (
            "queue.train.branch.valid",
            {
                "pc": "queue.train.branch.start",
                "taken": "queue.train.branch.taken",
                "pos": "queue.train.branch.position",
                "target": "queue.train.branch.target",
                "hit": "queue.train.hit",
                "wrong": "queue.train.miss",
                "hold": "hold",
            },
        ),
        "redirect": ("flush", {"target": "restart"}),
        "preview": ("preview", {"target": "provisional"}),
    }
    pack, emit = [], []
    offset = 0
    for stage, (valid, fields) in stages.items():
        pack.append(f"  observed#[{offset}] = {valid}")
        emit.append(f"      if d.predTrace#[{offset}] != 0 {{")
        offset += 1
        fmt = []
        for key, expression in fields.items():
            width = 64 if key in ("pc", "target", "hits", "base", "tage", "sc") else 8 if key == "pos" else 1
            pack.append(f"  observed#[{offset}..+{width}] = {expression}")
            emit.append(f"        const obs{key} = d.predTrace#[{offset}..+{width}]")
            fmt.append(f"{key}={{obs{key}}}")
            offset += width
        emit.extend([f'        puts("BPU NAME {{clock}} {stage} {" ".join(fmt)}")', "      }"])
    front = "frontend/pyrope2/FetchPipeline"
    core = "core/pyrope2/WideCore"
    system = "core/pyrope2/WideSystem"
    monitor = "sim2/ipc/Monitor"
    bundle = f"predTrace:U{offset}@[], "
    edit(front, "stages:U5@[]", bundle)
    for path in (core, system, monitor):
        edit(path, "trace:U2068@[]", bundle)
    edit(
        front,
        "  firstTaken = one.taken",
        f"  mut observed:U{offset} = 0\n" + "\n".join(pack) + "\n  predTrace = observed\n",
    )
    edit(core, "  trace = back.trace", "  predTrace = front.predTrace\n")
    edit(system, "  trace = cpu.trace", "  predTrace = cpu.predTrace\n")
    edit(
        monitor,
        "  reg sampled:U2068",
        f"  reg bpuSample:U{offset} = nil\n  predTrace = bpuSample\n  bpuSample = core.predTrace\n",
    )
    for name in names:
        edit(monitor, f'      if d.flags!=0 {{ puts("EVENT {name} ', "\n".join(emit).replace("NAME", name) + "\n")
