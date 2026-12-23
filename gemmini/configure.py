#!/usr/bin/env python3
"""Build a Gemmini profile and its C interface from GemminiConfig.prp."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "pyrope2"
CONFIG = (SOURCE / "GemminiConfig.prp").read_text()


def options(body):
    # Profiles contain scalar literals only. Reject expressions instead of
    # evaluating arbitrary Pyrope or silently dropping a configuration key.
    parsed = {}
    for item in body.split(","):
        if not item.strip():
            continue
        key, value = map(str.strip, item.split("=", 1))
        parsed[key] = value == "true" if value in ("true", "false") else int(value, 0)
    return parsed


DEFAULTS = options(CONFIG.split("comb params(", 1)[1].split(")", 1)[0])
PROFILES = {name: options(body) for name, body in re.findall(r"pub const (\w+)\s*=\s*params\(([^)]*)\)", CONFIG)}


def header(c, opcode):
    dim = c["tileRows"] * c["meshRows"]
    bits, acc = c["inputBits"], c["accBits"]
    exp = c["floatExp"]
    limit = c["dmaMaxBytes"]

    def rows(name, width):
        matrices = c[name + "Matrices"]
        return matrices * dim if matrices else c[name + "CapacityKB"] * 8192 // (dim * width)

    text = ["#ifndef GEMMINI_PARAMS_H", "#define GEMMINI_PARAMS_H", "#include <stdint.h>",
            "#include <limits.h>", "#include <float.h>"]

    def define(name, value=""):
        text.append(f"#define {name} {value}".rstrip())

    define("XCUSTOM_ACC", opcode)
    define("DIM", dim)
    define("ADDR_LEN", 32)
    define("BANK_NUM", c["spBanks"])
    define("BANK_ROWS", rows("sp", bits) // c["spBanks"])
    define("ACC_ROWS", rows("acc", acc))
    define("MAX_BYTES", limit)
    define("MAX_BLOCK_LEN", max(1, limit * 8 // (dim * bits)))
    define("MAX_BLOCK_LEN_ACC", max(1, limit * 8 // (dim * acc)))
    for name, enabled in {
        "HAS_MVIN_SCALE": c["mvinScale"],
        "HAS_MVIN_ACC_SCALE": c["mvinScaleAcc"] or c["mvinScaleShared"],
        "ACC_READ_SMALL_WIDTH": c["accReadSmallWidth"],
        "ACC_READ_FULL_WIDTH": c["accReadFullWidth"],
        "HAS_FIRST_LAYER_OPTIMIZATIONS": c["hasFirstLayerOptimizations"],
        "HAS_NORMALIZATIONS": c["hasNormalizations"],
    }.items():
        if enabled:
            define(name)
    if c["hasNormalizations"]:
        define("NORM_STAT_IDS", 2)

    if exp:
        define("ELEM_T_IS_FLOAT")
        if bits < 32:
            define("ELEM_T_IS_LOWPREC_FLOAT")
        define("ELEM_T_EXP_BITS", exp)
        define("ELEM_T_SIG_BITS", bits - exp)
        define("ACC_T_EXP_BITS", 8)
        define("ACC_T_SIG_BITS", 24)
        text.extend(["typedef float elem_t;" if bits == 32 else "typedef uint16_t elem_t;",
                     "typedef float acc_t;", "typedef double full_t;",
                     "static const float elem_t_max = FLT_MAX, elem_t_min = -FLT_MAX;"])
    else:
        text.extend([f"typedef int{bits}_t elem_t;", f"typedef int{acc}_t acc_t;", "typedef int64_t full_t;",
                     f"static const elem_t elem_t_max = INT{bits}_MAX, elem_t_min = INT{bits}_MIN;"])
    define("row_align(n)", "__attribute__((aligned((n)*DIM*sizeof(elem_t))))")
    define("row_align_acc(n)", "__attribute__((aligned((n)*DIM*sizeof(acc_t))))")
    for name, enabled in [("scale", c["mvinScale"]), ("scale_acc", c["mvinScaleAcc"] or c["mvinScaleShared"]),
                          ("acc_scale", c["accScale"])]:
        text.extend([f"typedef {'float' if enabled else 'int32_t'} {name}_t;", f"typedef uint32_t {name}_t_bits;"])
    if c["accScale"]:
        define("ACC_SCALE_T_IS_FLOAT")
        define("ACC_SCALE_EXP_BITS", 8)
        define("ACC_SCALE_SIG_BITS", 24)
    define("ACC_SCALE_IDENTITY", "1.0f" if c["accScale"] else "0")
    define("MVIN_SCALE_IDENTITY", "1.0f" if c["mvinScale"] else "0")
    text.append("""
static inline int64_t gemmini_shift(int64_t x, int n) {
    if (n <= 0) return n <= -64 ? 0 : (int64_t)((uint64_t)x << -n);
    if (n >= 64) return 0;
    uint64_t half = UINT64_C(1) << (n - 1);
    uint64_t tail = (uint64_t)x & (half * 2 - 1);
    int64_t q = x >> n;
    return q + (tail > half || (tail == half && (q & 1)));
}
static inline double gemmini_round(double x) {
    if (x >= 0x1p52 || x <= -0x1p52) return x;
    int64_t q = (int64_t)x;
    double r = x - q;
    return q + (r > .5 || (r == .5 && (q & 1))) - (r < -.5 || (r == -.5 && (q & 1)));
}
static inline int64_t gemmini_scale(double x, int64_t lo, int64_t hi) {
    return x >= hi ? hi : x <= lo ? lo : (int64_t)gemmini_round(x);
}""")
    define("ROUNDING_RIGHT_SHIFT_BITS(x,n)", "gemmini_shift((x),(n))")
    define("ROUNDING_RIGHT_SHIFT(x,n)", "((x)/(1ULL<<(n)))" if exp else "gemmini_shift((x),(n))")
    define("ROUND_NEAR_EVEN(x)", "gemmini_round(x)")
    for name, enabled, width in [("MVIN_SCALE", c["mvinScale"], bits), ("ACC_SCALE", c["accScale"], bits),
                                 ("MVIN_SCALE_ACC", c["mvinScaleAcc"] or c["mvinScaleShared"], acc)]:
        product = "((x)*(s))"
        if not exp:
            product = f"gemmini_scale({product},INT{width}_MIN,INT{width}_MAX)"
        define(name + "(x,s)", product if enabled else "(x)")
    return "\n".join(text + ["#endif", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=sorted(PROFILES))
    parser.add_argument("--set", action="append", default=[], metavar="name=value")
    parser.add_argument("--opcode", type=int, default=3, choices=range(4))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--header", type=Path, default=Path("gemmini_params.h"))
    parser.add_argument("--lhd", default="lhd")
    args = parser.parse_args()
    values = PROFILES[args.profile] | options(",".join(args.set))
    for key, value in values.items():
        if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
            parser.error(f"unknown option or incorrect type for {key}")
    c = DEFAULTS | values
    if c["inputBits"] not in (8, 16, 32, 64) or c["accBits"] not in (8, 16, 32, 64):
        parser.error("the C interface supports widths of 8, 16, 32 and 64 bits")
    out = args.out.resolve()
    dest = out / "gemmini" / "pyrope2"
    if dest == SOURCE:
        parser.error("use a separate output directory")
    dest.mkdir(parents=True, exist_ok=True)
    for lib, name in [("chipyard", "FloatMath"), ("rocket", "Float")]:
        target = out / lib / "pyrope2"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE.parent / lib / "pyrope2" / (name + ".prp"), target / (name + ".prp"))
    files = (HERE / "BUILD").read_text().split("ACCELERATOR = [", 1)[1].split("]", 1)[0]
    for path in re.findall(r'"(pyrope2/\w+\.prp)"', files):
        shutil.copyfile(HERE / path, dest / Path(path).name)
    params = ", ".join(f"{k}={str(v).lower()}" for k, v in sorted(values.items()))
    (dest / "GemminiConfig.prp").write_text(CONFIG + f"\npub const selected=params({params})\n")
    top = dest / "Gemmini.prp"
    top.write_text(top.read_text().replace("C=cfg.standard", "C=cfg.selected"))
    subprocess.run([args.lhd, "compile", top, "--workdir", out / "build", "--diag-fmt", "pretty"], check=True)
    (out / args.header).write_text(header(c, args.opcode))


if __name__ == "__main__":
    main()
