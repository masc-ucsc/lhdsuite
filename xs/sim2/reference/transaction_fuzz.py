"""Compare reduced transaction LEC pairs with identical long Verilator stimuli."""

import argparse
import os
from pathlib import Path
import subprocess


CASES = {
    "slots": ({"free": 6, "count": 2}, {"chosen": 9}),
    "rab": ({"redirect": 1, "push": 1, "pop": 1, "restore": 1, "sel": 1, "last": 1,
             "alloc": 2, "drop": 2, "commit": 3, "walk": 3},
            {"head": 3, "tail": 3, "cursor": 3, "drained": 1, "committing": 1,
             "walking": 1, "walkDone": 1, "commitDone": 1, "ready": 1,
             "dispatch": 1, "commits": 2, "walks": 2}),
}


def bench(inputs, outputs):
    lines = ["module Bench;", "bit clock, reset;", "logic [31:0] state = 32'h51a702c3;"]
    for name, width in inputs.items():
        lines.append(f"logic [{width-1}:0] {name};")
    for name, width in outputs.items():
        lines.append(f"wire [{width-1}:0] ref_{name}, dut_{name};")
    for module, instance in (("Ref", "ref"), ("Check", "dut")):
        ports = [f".{p}" for p in ("clock", "reset", *inputs)]
        ports.extend(f".{p}({instance}_{p})" for p in outputs)
        lines.append(f"{module} {instance}_inst({', '.join(ports)});")
    # Exercise the same arbitrary input space as the formal wrappers.
    # This includes illegal queue traffic. Reset periodically to cover
    # both startup and wraparound without constraining data on reset.
    lines.extend(["initial begin", "for (int i=0; i<65536; i++) begin",
                  "reset = (i%257 == 0);",
                  "state = 32'd1664525 * state + 32'd1013904223;",
                  "{" + ", ".join(inputs) + "} = state[31 -: " + str(sum(inputs.values())) + "];",
                  "#1; clock = 1; #1; clock = 0; #1;"])
    for name in outputs:
        lines.append(f'if (ref_{name} !== dut_{name}) $fatal(1, "edge %0d state=%h {name} ref=%h dut=%h", '
                     f'i, state, ref_{name}, dut_{name});')
    return "\n".join([*lines, 'end', '$display("PASS 65536 cycles");', '$finish;', 'end', 'endmodule', ''])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sweep", type=Path, help="lec_sweep.py output with transactions_lec/{rab,slots}")
    parser.add_argument("--lhd", default=os.environ.get("LHD", "lhd"))
    parser.add_argument("--livehd", type=Path, required=True)
    args = parser.parse_args()
    for case, ports in CASES.items():
        pair = args.sweep.resolve() / "transactions_lec" / case
        out = pair / "fuzz"
        out.mkdir(exist_ok=True)
        (out / "Bench.sv").write_text(bench(*ports))
        with (out / "build.log").open("w") as log:
            subprocess.run([args.lhd, "compile", pair / "sim2/reference/Check.prp", "--top", "Check.Check",
                            "--workdir", out / "build", "--emit", out / "Check.v"], stdout=log, stderr=log, check=True)
            subprocess.run(["verilator", "--binary", "--timing", "-Wno-fatal", "--x-initial", "0",
                            "-j", "4", "--top-module", "Bench", "--Mdir", out / "obj",
                            f"-I{args.livehd.resolve()}/tech/rtl", pair / "ref.sv", out / "Check.v", out / "Bench.sv"],
                           stdout=log, stderr=log, check=True)
        print(case, flush=True)
        subprocess.run([out / "obj/VBench"], cwd=out, check=True)


if __name__ == "__main__":
    main()
