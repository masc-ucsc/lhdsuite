"""Lower an elaborated MixedLockstepConfig and stage its ChipTop synthesis RTL."""

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path


def lower(fir, work, firtool):
    # Chisel 6 records Scala enum names on memory-port subfields. These debug
    # annotations have no hardware effect and newer firtool rejects those targets.
    filtered = work / "native.fir"
    with fir.open("rb") as src, filtered.open("wb") as dst:
        dst.write(src.readline())
        circuit, marker, first = src.readline().partition(b":%[")
        if not marker:
            raise ValueError("expected inline Chisel annotations in the circuit header")
        annotations = [first]
        for line in src:
            if line.rstrip() == b"]]":
                break
            annotations.append(line)
        items = json.loads(b"".join(annotations) + b"]")
        hardware = [
            item
            for item in items
            if not item["class"].startswith("chisel3.experimental.EnumAnnotations$")
        ]
        dst.write(circuit + b":%[" + json.dumps(hardware).encode() + b"]\n")
        shutil.copyfileobj(src, dst)
    rtl = work / "rtl"
    subprocess.run(
        [
            firtool,
            filtered,
            "--disable-annotation-unknown",
            "--disable-annotation-classless",
            "--disable-all-randomization",
            "--strip-debug-info",
            "--lowering-options=disallowLocalVariables,disallowPackedArrays",
            "--split-verilog",
            "-o",
            rtl,
        ],
        check=True,
    )
    return rtl


def filelists(rtl, work):
    # The simulation harness and its DPI devices sit outside ChipTop.
    external = {
        "SimDRAM",
        "SimJTAG",
        "SimTSI",
        "SimUART",
        "ClockSourceAtFreqMHz",
        "TestHarness",
    }
    files = [rtl / name for name in (rtl / "filelist.f").read_text().splitlines()]
    files = [p for p in files if p.suffix in (".sv", ".v") and p.stem not in external]

    def write_list(name, files):
        (work / name).write_text("".join(str(p.resolve()) + "\n" for p in files))

    write_list("reference.f", files)

    # Preserve the unmodified reference for Verilator. These equivalent
    # spellings expose clock types in the direct Slang-to-Pyrope frontend.
    typed = work / "clock_cells"
    typed.mkdir(exist_ok=True)

    def inline_pad(m):
        ports = dict(re.findall(r"\.(\w+)\s*\(\s*([^()]*)\s*\)", m[2]))
        if ports.get("ie") == "1'h1":
            return f"assign {ports['i']} = {ports['pad']};"
        if ports.get("oe") == "1'h1":
            return f"assign {ports['pad']} = {ports['o']};"
        return m[0]

    for path in files:
        if path.name == "ChipTop.sv":
            body = re.sub(
                r"GenericDigital(In|Out)IOCell\s+\w+\s*\((.*?)\);",
                inline_pad,
                path.read_text(),
                flags=re.DOTALL,
            )
        elif path.name == "JtagTapController.sv":
            body = re.sub(r"wire\s+clock_falling = ~clock;", "", path.read_text())
            body = body.replace("posedge clock_falling", "negedge clock")
        elif path.name == "EICG_wrapper.v":
            body = (
                path.read_text()
                .replace("en_latched && in", "in & en_latched")
                .replace("en || test_en", "en | test_en")
            )
        else:
            continue
        (typed / path.name).write_text(body)
    write_list(
        "pyrope.f",
        [
            typed / p.name
            if p.name in ("ChipTop.sv", "JtagTapController.sv", "EICG_wrapper.v")
            else p
            for p in files
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fir", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--firtool", default="firtool")
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    filelists(lower(args.fir, args.work, args.firtool), args.work)
