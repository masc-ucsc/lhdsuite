"""Map the two DefaultConfig tile designs and audit their opaque RAMs."""

import argparse
import gzip
import hashlib
import json
import mmap
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from report import report
from sram import preprocess

MAP = """read_rtlil batch.il
proc
memory_collect
setattr -set keep 1 t:M* t:SRAM_* t:$mem_v2
opt -fast
wreduce
peepopt
alumacc
opt -fast -full
techmap
opt -fast
techmap -map ../../latches.v
dfflibmap -liberty ../../ff.lib
abc -fast -liberty ../../ff.lib
clean
tee -o mapped.json stat -json
"""

LATCH = r"""
module \$_DLATCH_N_ (input E, D, output Q);
 DLLx1_ASAP7_75t_R _TECHMAP_REPLACE_ (.CLK(E), .D(D), .Q(Q));
endmodule
module \$_DLATCH_P_ (input E, D, output Q);
 DHLx1_ASAP7_75t_R _TECHMAP_REPLACE_ (.CLK(E), .D(D), .Q(Q));
endmodule
"""


def batches(d, top):
    """Intern elaborated RTLIL bottom-up, then map each implementation once.

    Slang emits separate module definitions per occurrence. The key includes
    the body with the child implementation IDs, so equal short names cannot
    merge different specializations. Keep every occurrence in the parent.
    """

    with (d / "source.il").open("rb") as f:
        il = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    auto = re.search(rb"(?m)^autoidx \d+\n", il)[0]
    mods = {}
    for m in re.finditer(rb"(?m)^module \\(\S+)\n", il):
        end = il.find(b"\nend\n", m.end() - 1)
        assert end > 0
        mods[m[1]] = (m.end(), end + 5)
    types, bodies, stubs, info, cache = {}, {}, {}, {}, {}
    child = re.compile(rb"(?m)^  cell \\(\S+) \\(\S+)$")

    def visit(key):
        if key in types:
            return types[key]
        name = key.split(b"$" + top.encode() + b".")[0]
        tag = name
        a, b = mods[key]
        body = il[a:b]
        sub = {}

        def replace(m):
            t = visit(m[1])
            sub[m[2].decode()] = t.decode()
            return b"  cell \\" + t + b" \\" + m[2]

        body = child.sub(replace, body)
        body = re.sub(rb"(?m)^ +attribute \\(?:src|hdlname) .*\n", b"", body)
        # Normalize auto-generated IDs in first-use order only for the
        # comparison. Synthesis receives the original signals and logic.
        ids = {}
        norm = re.sub(rb"\$\d+", lambda m: ids.setdefault(m[0], b"$" + str(len(ids)).encode()), body)
        sig = (name, hashlib.sha256(norm).digest())
        if sig in cache:
            types[key] = cache[sig]
            return cache[sig]
        ports = re.findall(rb"(?m)^  wire .*?\b(?:input|output|inout) \d+ .*\n", body)
        if not name.startswith(b"SRAM_"):
            tag = b"M" + str(len(info)).encode()
            ram = re.findall(rb"(?m)^  memory width (\d+) size (\d+) ", body)
            assert len(ram) == body.count(b"\n  memory ")
            info[tag.decode()] = {"name": name.decode(), "sub": sub, "ram": [(int(y), int(x)) for x, y in ram]}
            bodies[tag] = b"module \\" + tag + b"\n" + body
        stubs[tag] = b"attribute \\blackbox 1\nmodule \\" + tag + b"\n" + b"".join(ports) + b"end\n"
        cache[sig] = types[key] = tag
        return tag

    root = visit(top.encode())
    assert set(types) == set(mods), list(set(mods) - set(types))[:3]
    (d / "index.json").write_text(json.dumps({"root": root.decode(), "modules": info}))
    print(d, len(mods), len(info), sum(map(len, bodies.values())), flush=True)
    jobs = []

    def emit(group):
        # Other batches supply the child implementations. Their real ports
        # still determine signal directions when mapping the parent.
        folder = d / f"b{len(jobs):04d}"
        folder.mkdir(exist_ok=True)
        deps = {c.encode() for t in group for c in info[t.decode()]["sub"].values()}
        with (folder / "batch.il").open("wb") as f:
            f.write(auto)
            for t in sorted(deps - set(group)):
                f.write(stubs[t])
            for t in group:
                f.write(bodies[t])
        (folder / "map.ys").write_text(MAP)
        jobs.append(folder)

    group = []
    size = 0
    for t in sorted(bodies, key=lambda t: -len(bodies[t])):
        group.append(t)
        size += len(bodies[t])
        if size > 1800000 or len(group) >= 20:
            emit(group)
            group = []
            size = 0
    if group:
        emit(group)
    return jobs


def run(d):
    with (d / "log").open("w") as log:
        result = subprocess.run(
            ["yosys", "-Q", "-s", "map.ys"], check=False, cwd=d, stdout=log, stderr=subprocess.STDOUT
        )
    print(d.name, result.returncode, flush=True)
    return result.returncode


def elaborate(folder, top, source, include):
    folder.mkdir()
    work = folder.parent
    if top == "WideSystem":
        sv = work / "opaque.sv"
        boxes = preprocess(source, sv)
        flags = f"-I{include} {boxes} {sv}"
        cwd = work
    else:
        flags = "-f filelist.f"
        cwd = source
    # Preserve the actual hardware hierarchy. The generated loop helpers
    # have constant input indices only at their instantiation sites.
    script = folder / "read.ys"
    script.write_text(f"""read_slang --keep-hierarchy --ignore-timing --ignore-initial --ignore-assertions -DSYNTHESIS --top {top} {flags}
hierarchy -check -top {top}
write_rtlil {folder}/input.il
""")
    with (folder / "read.log").open("w") as log:
        subprocess.run(
            ["yosys", "-Q", "-m", "slang", script], cwd=cwd, stdout=log, stderr=subprocess.STDOUT, check=True
        )
    if top == "WideSystem":
        script = folder / "loops.ys"
        script.write_text(f"""read_rtlil {folder}/input.il
flatten -noscopeinfo t:*__loop*
hierarchy -check -top WideSystem
write_rtlil {folder}/source.il
""")
        with (folder / "loops.log").open("w") as log:
            subprocess.run(["yosys", "-Q", script], stdout=log, stderr=subprocess.STDOUT, check=True)
    else:
        (folder / "input.il").rename(folder / "source.il")


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--rtl", type=Path, help="DefaultConfig directory with filelist.f")
    parser.add_argument("--wide", type=Path, help="LiveHD WideSystem.v")
    parser.add_argument("--livehd", type=Path, default=os.getenv("LIVEHD"))
    parser.add_argument("--audit", type=Path, required=True, help="top_memory.py output")
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    work = args.work.resolve()
    if not args.report_only:
        if not all([args.rtl, args.wide, args.livehd]):
            parser.error("Provide --rtl, --wide and --livehd or use --report-only")
        if any((work / label).exists() for label in ("stock", "pyrope")):
            parser.error("Use a fresh directory for mapping")
        work.mkdir(parents=True, exist_ok=True)
        lib = here.parents[3] / "tech/asap7/asap7-rvt-ff.lib.gz"
        with gzip.open(lib, "rb") as src, (work / "ff.lib").open("wb") as dest:
            shutil.copyfileobj(src, dest)
        (work / "latches.v").write_text(LATCH)
        include = args.livehd.resolve() / "tech/rtl"
        with ThreadPoolExecutor(args.jobs) as pool:
            futures = {}
            for side, top, src in [("stock", "XSTile", args.rtl), ("pyrope", "WideSystem", args.wide)]:
                folder = work / side
                elaborate(folder, top, src.resolve(), include)
                for batch in batches(folder, top):
                    futures[batch] = pool.submit(run, batch)
            failed = [p for p, f in futures.items() if f.result()]
            if failed:
                raise RuntimeError(f"See logs in {failed}")
    report(
        work / "stock",
        work / "pyrope",
        args.audit,
        work / "results",
        here.parent / "memories/block-summary.csv",
    )


if __name__ == "__main__":
    main()
