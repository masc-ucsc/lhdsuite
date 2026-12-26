"""Replay a flat frontend LEC witness against a fresh pair of Verilog modules."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from ifu_swap import interface


def testbench(pair, witness):
    name = pair.name
    ref = (pair / "ref.sv").read_text()
    impl = (pair / "impl.sv").read_text()
    _, inputs, outputs = interface(ref, name)
    if "clock" not in inputs or "reset" not in inputs:
        raise ValueError("Expected a clocked swap with synchronous reset")
    impl, count = re.subn(rf"\bmodule\s+{re.escape(name)}\s*\(", "module Replacement(", impl)
    if count != 1:
        raise ValueError(f"Expected one {name} definition")
    lines = [ref, impl, "module Test;", "integer failures = 0;"]
    for pin, port in inputs.items():
        lines.append(f"logic [{port.width - 1}:0] {pin};")
    for module, instance in ((name, "gold"), ("Replacement", "dut")):
        connections = [f".{pin}({pin})" for pin in inputs]
        for pin, port in outputs.items():
            lines.append(f"wire [{port.width - 1}:0] {instance}_{pin};")
            connections.append(f".{pin}({instance}_{pin})")
        lines.append(f"{module} {instance}(" + ",".join(connections) + ");")
    lines.append("task sample(input integer t);")
    for pin in outputs:
        lines.append(
            f'if (gold_{pin} !== dut_{pin}) begin failures++; $display("%d {pin} %h %h", t, gold_{pin}, dut_{pin}); end'
        )
    lines += ["endtask", "initial begin", "clock=0;"]
    cycles = json.loads(witness.read_text())["trace"]["cycles"]
    if not cycles:
        raise ValueError("Empty trace")
    for t, cycle in enumerate(cycles):
        values = {v["name"]: int(v["value"]) for v in cycle["inputs"]}
        values["reset"] = int(cycle["reset_asserted"])
        if unknown := values.keys() - inputs.keys():
            raise ValueError(f"Unrecognized witness pins {unknown}")
        for pin, port in inputs.items():
            if pin != "clock":
                value = values.get(pin, 0) % (1 << port.width)
                lines.append(f"{pin}={port.width}'h{value:x};")
        lines.append(f"#1;sample({2 * t});clock=1;#1;sample({2 * t + 1});clock=0;#1;")
    lines += ['if (failures) $fatal(1,"output mismatches: %d",failures);', "$finish;end endmodule"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair", type=Path, help="Case directory emitted by frontend_hierarchy.py")
    parser.add_argument("witness", type=Path, help="simfail_<block>.json from the original LEC run")
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    args.work.mkdir(parents=True)
    (args.work / "test.sv").write_text(testbench(args.pair, args.witness))
    subprocess.run(
        ["verilator", "--binary", "--timing", "--top-module", "Test", "-j", "6", "-Wno-fatal", "test.sv"],
        cwd=args.work,
        check=True,
    )
    subprocess.run(["obj_dir/VTest"], cwd=args.work, check=True)


if __name__ == "__main__":
    main()
