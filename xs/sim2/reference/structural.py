"""Audit the elaborated LiveHD trees. Instance counts do not establish LEC."""
import argparse
import csv
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
XS = HERE.parents[1]
TOPS = {"stock": "XSTile", "outer": "OpenLLC", "top": "WideSystem.WideSystem"}


def instances(lines, root):
    """Preserve occurrences across specialization and loop-body wrappers."""
    stack = []
    for raw in lines:
        m = re.fullmatch(r"( *)(?:(\S+) +: )?(\S+) +\[\d+ nodes?\]", raw.rstrip())
        if not m or len(m[1]) % 2:
            raise ValueError(f"unexpected tool tree row {raw!r}")
        depth = len(m[1]) // 2
        if depth == 0 and (stack or m[3] != root):
            raise ValueError(f"expected one tree rooted at {root}")
        if depth > len(stack) or (depth and not m[2]):
            raise ValueError("truncated hierarchy")
        stack[depth:] = [m[2] or root]
        if ".__loop" in m[3]:
            continue
        name = m[3].rsplit("/", 1)[-1].split("__")[0]
        if root != TOPS["top"]:
            name = re.sub(r"_\d+$", "", name)
        yield name, ".".join(stack), m[3]
    if not stack:
        raise ValueError(f"missing {root}")


def count(rows, name):
    return sum(fnmatchcase(r[0], name) for r in rows)


def report(trees, output):
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["area", "resource", "stock_boundary", "stock_instances",
                     "wide_boundary", "wide_instances", "relationship"])
    for line in (HERE / "boundaries.txt").read_text().splitlines():
        area, resource, gold, port = line.split()
        ref = count(trees["outer" if area == "llc" else "stock"], gold)
        impl = count(trees["top"], port)
        if not ref:
            raise ValueError(f"unresolved reference {gold}")
        relation = "no separate peer" if port == "-" else "absent" if not impl else "review"
        writer.writerow([area, resource, gold, ref, port, impl if port != "-" else "", relation])


def check_default(rows):
    """Require integrated instances, including the specialization sizes."""
    expected = {
        "IntIssueQueue.IntIssueQueue": 6,
        "IntForward.Bypass": 1, "LoadWake.Source": 25,
        "LoadWake.Tracker": 1, "LoadWake.FpTracker": 1,
        "GrantBuffer.GrantBuffer": 4, "BankedFetch.Link": 1,
        "ICacheWayLookup.ICacheWayLookup": 1, "ICacheWayLookup.Pointers": 1,
        "LoadDependencies.LoadDependencies": 1, "ChiRequest.TXREQ": 4,
        "ChiSnoop.RXSNP": 4, "ChiReceive.Receive": 4, "ChiData.RXDAT": 4,
        "ChiData.CopyBack": 4, "ChiRetry.Retry": 4, "ChiRetry.Entry": 64,
        "ChiLink.Link": 1,
        "ChiCredit.Pool": 1, "ChiCredit.Queue": 2,
        "ICacheMainPipe.ICacheMainPipe": 1, "ICachePrefetchPipe.ICachePrefetchPipe": 1,
        "ICacheMissUnit.ICacheMissUnit": 1, "ICacheDataArray.ICacheDataArray": 1,
        "RegCache.Bank": 2, "RegCache.Victims": 2,
        "LoadQueueReplay.LoadQueueReplay": 1, "Stride.Stride": 1,
        "VecRename.VecRename": 1, "Vector.Vector": 1,
        "L2Slice.L2Slice": 4, "LlcReadPath.readSlice": 4,
        "PageWalk.PageWalk": 5, "PageCache.PageCache": 1,
        "FrontendTrigger.FrontendTrigger": 1, "ICacheMetaArray.ICacheMetaArray": 1,
    }
    for family, n in expected.items():
        found = count(rows, family)
        if found != n:
            raise ValueError(f"expected {n} instances of {family}, got {found}")
    for family, signature in (("RegCache.Bank", "_N_24_W_6_R_25_"),
                              ("RegCache.Bank", "_N_12_W_3_R_25_"),
                              ("ICacheWayLookup.Pointers", "_N_32_W_7_"),
                              ("ChiCredit.Queue", "_N_0x4e_"), ("ChiCredit.Queue", "_N_2_"),
                              ("Stride.Stride", "_N_16_A_50_L1_2_L2_5_")):
        if sum(signature in spec for f, _, spec in rows if f == family) != 1:
            raise ValueError(f"missing or repeated specialization {family} {signature}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--check-default", action="store_true",
                   help="require the recorded WideSystem default resource counts and sizes")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--rtl", type=Path)
    group.add_argument("--reuse", action="store_true")
    group.add_argument("--trees", action="store_true")
    args = p.parse_args()
    work = args.work.resolve()
    lhd = os.environ.get("LHD", "lhd")
    trees = {}
    for key, root in TOPS.items():
        out = work / key
        out.mkdir(parents=True, exist_ok=True)
        graph = f"lg:{out}/lg/"
        if args.rtl:
            if (out / "lg").exists():
                p.error("use a fresh work directory")
            cwd = XS if key == "top" else args.rtl.resolve()
            files = (["core/pyrope2/WideSystem.prp"] if key == "top" else
                     (cwd / "filelist.f").read_text().splitlines())
            with (out / "compile.log").open("w") as log:
                subprocess.run([lhd, "compile", *files, "--top", root.split(".")[-1],
                                "--emit-dir", graph, "--workdir", out / "w"],
                               cwd=cwd, stdout=log, stderr=subprocess.STDOUT, check=True)
        if not args.trees:
            with (out / "tree").open("w") as log:
                subprocess.run([lhd, "tool", "tree", graph, "--top", root,
                                "--hier", "--max", "0"], stdout=log, check=True)
        trees[key] = list(instances((out / "tree").read_text().splitlines(), root))
        with (out / "instances.csv").open("w") as f:
            writer = csv.writer(f)
            writer.writerow(["family", "path", "specialization"])
            writer.writerows(trees[key])
    if args.check_default:
        check_default(trees["top"])
    report(trees, sys.stdout)


if __name__ == "__main__":
    main()
