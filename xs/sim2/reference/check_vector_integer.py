"""Check RVV integer lanes against independent arbitrary-precision arithmetic."""

import argparse
from collections import Counter
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TEST = """const vi=import("VectorInteger")

pub mod Lane(a:U64,b:U64,d:U64,carry:U1,fn:U6,form:U3,sew:U2,leftSize:U2,sub:U5,vxrm:U2) -> (data:U64@[],clipped:U1@[]) {
  const r=vi.execute(a,b,d,carry,fn,form,sew,leftSize,sub,vxrm)
  data=r.data
  clipped=r.saturated
}
test Lane.corners {
  mut v=Lane
  mut seed:U64=0x12345678fedcba98
  tick 8192 {
    const kind=clock%32
    const fn=if kind<4 {16+kind} elif kind<8 {39} elif kind<20 {36+kind}
      elif kind==20 {56} elif kind<27 {37+kind} elif kind<29 {kind+21} else {18}
    const sew=if kind<8 { (clock/32)%4 } else { (clock/32)%3 }
    const ext=kind>=29
    const wide=(kind>=8 and kind<12) or (kind>=16 and kind<20)
    v.sew=if ext {3} else {sew}
    v.leftSize=if ext {(kind-29)#[0..+2]} elif wide {(sew+1)#[0..+2]} else {sew}
    v.form=if ext {2} elif kind<12 or (kind>=27 and kind<=28) {0} elif fn==62 {6} else {2}
    v.fn=fn#[0..+6]
    v.sub=if ext {(2+2*(kind-29)+(clock/128)%2)#[0..+5]} else {0}
    v.vxrm=if fn==39 {kind%4} else {(clock/96)%4}
    v.carry=(clock/32/5)%2
    const sign=1<<((8<<sew)-1)
    const pattern=clock/128
    v.a=if pattern==0 {sign} elif pattern==1 {0} elif pattern==2 {sign-1} elif pattern==3 {0xffffffffffffffff} else {seed}
    v.b=if pattern==0 {sign} elif pattern==1 {0} elif pattern==2 {1} elif pattern==3 {0xffffffffffffffff} else {(seed>>31) | (seed<<33)#[0..+64]}
    v.d=seed ^ 0x80ff7e5555555555
    step
    puts("VINT {v.fn} {v.form} {v.sew} {v.leftSize} {v.sub} {v.carry} {v.vxrm} {v.a} {v.b} {v.d} {v.data} {v.clipped}")
    wrap seed=seed*6364136223846793005+1442695040888963407
  }
}
"""


def signed(x, width):
    sign = 1 << (width - 1)
    return (x ^ sign) - sign


def rounded(x, amount, mode):
    quotient, remainder = divmod(x, 1 << amount)
    twice = 2 * remainder
    unit = 1 << amount
    if mode == 0:
        return quotient + (twice >= unit)
    if mode == 1:
        return quotient + (twice > unit or (twice == unit and quotient % 2))
    if mode == 3 and remainder:
        return quotient | 1
    return quotient


def reference(fn, form, sew, left, sub, cin, mode, a, b, d):
    width, src = 8 << sew, 8 << left
    x, y = a % (1 << src), b % (1 << width)
    sx, sy = signed(x, src), signed(y, width)
    if fn == 18 and form == 2:
        return width, sx if sub & 1 else x, False
    if fn <= 19:
        value = x - y - cin if fn >= 18 else x + y + cin
        return (1, int(value < 0 or value >= 1 << width), False) if fn & 1 else (width, value, False)
    if fn <= 47:
        amount = width - 1 if fn == 39 else y % src
        value = sx * sy if fn == 39 else sx if fn & 1 else x
        if fn in (44, 45):
            return width, value >> amount, False
        fixed = rounded(value, amount, mode)
        low = -(1 << (width - 1)) if fn & 1 else 0
        result = max(low, min(low + (1 << width) - 1, fixed))
        return width, result, result != fixed
    if fn < 56:
        lhs, rhs = (sx, sy) if fn & 1 else (x, y)
        if form == 0:
            rhs = b
        return width * 2, lhs - rhs if fn & 2 else lhs + rhs, False
    products = {56: x*y, 58: sx*y, 59: sx*sy, 60: x*y, 61: sx*sy, 62: sx*y, 63: x*sy}
    return width * 2, products[fn] + (d if fn >= 60 else 0), False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--lhd", default="lhd")
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    for name in ("VectorInteger.prp", "VectorALU.prp"):
        shutil.copyfile(ROOT / "backend/pyrope2" / name, args.work / name)
    bench = args.work / "Lane.prp"
    bench.write_text(TEST)
    log = args.work / "lanes.log"
    with log.open("w") as output:
        subprocess.run([args.lhd, "sim", bench, "--workdir", args.work / "sim",
                        "--set", "sim.vcd=false", "--diag-fmt", "pretty"],
                       stdout=output, stderr=subprocess.STDOUT, check=True)
    coverage = Counter()
    errors = []
    for row in re.findall(r"puts:VINT ([0-9 ]+)", log.read_text()):
        *case, data, clipped = map(int, row.split())
        width, expected, overflow = reference(*case)
        coverage[(case[0], case[2])] += 1
        if data % (1 << width) != expected % (1 << width) or clipped != overflow:
            errors.append((case, data, clipped, expected, overflow))
    print(f"{sum(coverage.values())} inputs, {len(coverage)} function/SEW pairs, {len(errors)} mismatches")
    if errors or sum(coverage.values()) != 8192:
        raise SystemExit(f"First mismatches (inputs, data, vxsat, expected, overflow) {errors[:4]}")


if __name__ == "__main__":
    main()
