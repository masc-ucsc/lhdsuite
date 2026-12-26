"""Replay LiveHD transactions on a Verilated reference module."""

import argparse
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def replay(wrapper, source, bench, tag, count):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rtl", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    w = args.work.resolve()
    w.mkdir(parents=True, exist_ok=True)
    (w / "Pair.sv").write_text(wrapper(args.rtl))
    with (w / "build.log").open("w") as log:
        build = subprocess.Popen(
            [
                "verilator",
                "--cc",
                "--exe",
                "--build",
                "--top-module",
                "Pair",
                "-Wno-PINMISSING",
                "-Wno-fatal",
                "-j",
                "8",
                "-y",
                args.rtl.resolve(),
                w / "Pair.sv",
                HERE / bench,
            ],
            cwd=w,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        with (w / "sim.log").open("w") as out:
            sim = subprocess.run(
                [
                    os.environ.get("LHD", "lhd"),
                    "sim",
                    HERE / source,
                    "--workdir",
                    w / "sim",
                    "--diag-fmt",
                    "pretty",
                    "--set",
                    "sim.vcd=false",
                ],
                check=False,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        if build.wait() or sim.returncode:
            raise SystemExit(f"See {w}/build.log and sim.log")
    rows = re.findall(rf"puts:{tag} ([0-9 ]+)", (w / "sim.log").read_text())
    if len(rows) != count:
        raise ValueError(f"expected {count} {tag} transactions, got {len(rows)}")
    with (w / "replay.log").open("w") as log:
        result = subprocess.run(
            [w / "obj_dir/VPair"], input="\n".join(rows) + "\n", text=True, stderr=log, check=False
        )
    return result.returncode
