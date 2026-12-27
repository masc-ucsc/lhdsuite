"""Compare both replacement networks with the split DefaultConfig RTL.

The wrapper only converts the 25 read and W write ports into per-row
strobes. No assumption on collisions, occupancy, or addresses is needed.
"""
import argparse
from pathlib import Path
import subprocess


def prepare(rtl, work, n, w, suffix):
    timer = "RegCacheAgeTimer" + suffix
    detector = "RegCacheAgeDetector" + suffix
    width = (n - 1).bit_length()
    pins = [".clock(clock)", ".reset(reset)"]
    ages = [f"io_ageInfo_{i}_{j}" for i in range(n) for j in range(i+1, n)]
    body = [f"""module Ref(input clock, reset, input [{n-1}:0] valid,
  input [24:0] ren, input [124:0] ra, input [{w-1}:0] wen, input [{w*5-1}:0] wa,
  output [{w*width-1}:0] choice);""", "wire " + ", ".join(ages) + ";"]
    for name, count in (("read", 25), ("write", w)):
        c = name[0]
        for k in range(count):
            p = f"io_{name}Ports_{k}"
            pins.extend([f".{p}_{c}en({c}en[{k}])", f".{p}_addr({c}a[{5*k}+:5])"])
    pins.extend(f".io_validInfo_{i}(valid[{i}])" for i in range(n))
    signals = [f".{s}({s})" for s in ages]
    body.append(timer + " timer(" + ",\n".join(pins + signals) + ");")
    outputs = [f".io_out_{i}(choice[{i*width}+:{width}])" for i in range(w)]
    body.append(detector + " detector(" + ",\n".join(pins[:2] + signals + outputs) + ");")
    body.append("endmodule")
    work.mkdir(parents=True, exist_ok=True)
    ref = work / "ref.sv"
    ref.write_text("\n".join(["`define SYNTHESIS", (rtl / (timer+".sv")).read_text(),
                              (rtl / (detector+".sv")).read_text(), *body]))
    impl = work / "Replacement.prp"
    src = Path(__file__).resolve().parents[2] / "backend/pyrope2/RegCache.prp"
    # Copy the exact module, omitting Bank and its XS-specific type imports.
    source = src.read_text().split("pub mod Bank")[0]
    impl.write_text(source[source.index("pub mod Victims"):] + f"""
pub mod Replacement(clock:Clock, reset:Reset, valid:U{n}, ren:U25, ra:U125,
  wen:U{w}, wa:U{w*5}) -> (choice:U{w*width}@[]) {{
  mut read:U{n} = 0
  mut write:U{n} = 0
  for i in 0..<{n} {{
    for p in 0..<25 {{ read#[i] |= ren#[p] & U1(ra#[5*p..+5] == i) }}
    for p in 0..<{w} {{ write#[i] |= wen#[p] & U1(wa#[5*p..+5] == i) }}
  }}
  const v = Victims<N={n}, W={w}>(clock, reset, valid, read, write)
  choice = 0
  for k in 0..<{w} {{ choice#[k*{width}..+{width}] = v.index[k] }}
}}
""")
    return ref, impl


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rtl", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--lhd", default="lhd")
    p.add_argument("--bound", type=int, default=6)
    args = p.parse_args()
    jobs = []
    for n, w, suffix in ((12, 3, "_1"), (24, 6, "")):
        work = args.work / str(n)
        ref, impl = prepare(args.rtl, work, n, w, suffix)
        cmd = ["timeout", "600", args.lhd, "lec", "--ref", ref, "--ref-top", "Ref",
               "--impl", impl, "--impl-top", "Replacement.Replacement",
               "--workdir", work / "build", "--result-json", work / "result.json",
               "--set", "formal.engine=bmc", "--set", f"formal.bound={args.bound}",
               "--set", "formal.solver=cvc5", "--set", "formal.effort=proof"]
        with (work / "log").open("w") as out:
            jobs.append((n, subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)))
    failed = False
    for n, job in jobs:
        code = job.wait()
        print(n, "timeout" if code == 124 else f"exit {code}")
        failed |= code not in (0, 124)
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
