"""Map each sizing profile separately, preserving the architectural default as the only stock comparison."""
import argparse
import csv
import gzip
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import report
import synth

HERE = Path(__file__).resolve().parent
XS = HERE.parents[2]
PAIRS = HERE.parent / "memories/block-summary.csv"
PROFILES = {
    "default": {},
    "shallow": dict(robSize=128, intPregs=192, intBanks=2, alus=4, branches=2,
                    issueEntries=16, branchEntries=14, l2Misses=8, nMissEntries=8,
                    tageEntries=2048, ibufSize=40, writeBanks=2),
    "deep": dict(robSize=192, intPregs=256, intBanks=8, alus=8, branches=4,
                 issueEntries=24, branchEntries=20, l2Misses=32, nMissEntries=32,
                 tageEntries=8192, ibufSize=64, writeBanks=8, vlen=256),
    "single": dict(intBanks=1),
    "pairs": dict(highDensityRobCompression="false"),
    "steering": dict(writeBanks=8),
    "halfsets": dict(l2Sets=512, sets=128),
    "twice": dict(l2Sets=2048, ways=8),
    "no_compression": dict(robCompression="false"),
}
BLOCKS = ("Tile", "Rob", "IntRegion", "Vector", "CoupledL2", "L2Directories", "DCache", "MissQueue", "Tage", "Ftq", "IBuffer")


def build(work, profile, livehd, lhd, jobs):
    work.mkdir(parents=True)
    root = work / "xs"
    for folder in ["core", "cache", "common", "frontend", "backend", "mem"]:
        shutil.copytree(XS / folder / "pyrope2", root / folder / "pyrope2")
    shutil.copytree(XS.parent / "chipyard/pyrope2", work / "chipyard/pyrope2")
    cfg = root / "common/pyrope2/XSConfig.prp"
    changes = ", ".join(f"{k}={v}" for k, v in PROFILES[profile].items())
    default = "pub const standard = params()"
    text = cfg.read_text()
    if text.count(default) != 1:
        raise ValueError("Check standard configuration declaration")
    cfg.write_text(text.replace(default, f"pub const standard = params({changes})"))
    rtl = work / "WideSystem.v"
    build_dir = work / "compile"
    subprocess.run([lhd, "compile", root / "core/pyrope2/WideSystem.prp",
                    "--workdir", build_dir, "--emit", rtl, "--diag-fmt", "pretty"], check=True)
    with (work / "mem").open("w") as out:
        subprocess.run([lhd, "tool", "memory", "--top", "WideSystem.WideSystem",
                        f"lg:{build_dir}/lgdb", "--max", "0", "--diag-fmt", "json"], stdout=out, check=True)
    with gzip.open(XS.parent / "tech/asap7/asap7-rvt-ff.lib.gz", "rb") as src, (work / "ff.lib").open("wb") as dest:
        shutil.copyfileobj(src, dest)
    (work / "latches.v").write_text(synth.LATCH)
    folder = work / "pyrope"
    synth.elaborate(folder, "WideSystem", rtl, livehd / "tech/rtl")
    with ThreadPoolExecutor(jobs) as pool:
        failed = [code for code in pool.map(synth.run, synth.batches(folder, "WideSystem")) if code]
    if failed:
        raise RuntimeError(f"{len(failed)} mapping batches failed")
    report.collect(folder, work / "mem", "WideSystem.WideSystem")


def check_ports(folder, profile):
    """Check the logical RF interface and the per-instruction ROB ownership table."""
    cfg = PROFILES[profile]
    banks = cfg.get("intBanks", 4)
    depth = cfg.get("intPregs", 224) // banks
    rob = cfg.get("robSize", 160)
    lanes = 1 if profile == "no_compression" else 2 if profile == "pairs" else 8
    # Expected read, write and completion counts for these three issue configurations.
    reads, writes, completions = {
        "shallow": (10, 7, 9), "deep": (16, 11, 15)
    }.get(profile, (12, 9, 12))
    expected = [("rf", depth, 64, reads, writes, reads)] * banks
    expected.append(("owner", rob * lanes, (rob - 1).bit_length() + 1, completions, 8, 0))
    actual = []
    with (folder / "mem").open() as stream:
        for line in stream:
            row = json.loads(line)
            path = row.get("path", "")
            if ".cpu.back.dp.rf.rows" in path:
                name = "rf"
            elif path.endswith(".cpu.back.ring.banks.owner"):
                name = "owner"
            else:
                continue
            if (row["whole_array_read"] or row["whole_array_write"]
                    or row["reads"] != row["read_addresses"] or row["writes"] != row["write_addresses"]):
                raise ValueError(f"{profile}: unexpected array access at {path}")
            staged = sum(p["address"]["registered"] for p in row["ports"] if p["kind"] == "r")
            actual.append((name, row["depth"], row["width"], row["reads"], row["writes"], staged))
    if sorted(actual) != sorted(expected):
        raise ValueError(f"{profile}: expected {expected}, found {actual}")



def summarize(work):
    groups = {name: expr for name, _, expr in report.groups(PAIRS)}
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(["profile", "block", *report.Counts._fields])
    for profile in PROFILES:
        folder = work / profile
        check_ports(folder, profile)
        tree, _ = report.collect(folder / "pyrope", folder / "mem", "WideSystem.WideSystem")
        for name in BLOCKS:
            output.writerow([profile, name, *report.measure(tree, groups[name])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("profile", choices=[*PROFILES, "summary"])
    parser.add_argument("--jobs", type=int, default=12)
    parser.add_argument("--livehd", type=Path, default=os.getenv("LIVEHD"))
    parser.add_argument("--lhd", default=os.getenv("LHD", "lhd"))
    args = parser.parse_args()
    if args.profile == "summary":
        summarize(args.work)
    elif args.livehd:
        build(args.work.resolve() / args.profile, args.profile, args.livehd.resolve(), args.lhd, args.jobs)
    else:
        parser.error("Set LIVEHD or use --livehd")
