# The mascrtl "SCOORE" FPU: a fluid (valid/retry) pipelined floating-point unit
# (add/sub, mult, divide, sqrt; 32- and 64-bit IEEE plus some integer ops),
# built from the retry-stage library. Verilog is the verbatim mascrtl source;
# pyrope/ is GENERATED from it (see README.md for the recipe).

filegroup(
    name = "verilog",
    srcs = glob([
        "verilog/*.v",
        "verilog/*.h",
    ]) + ["verilog/filelist.f"],
    visibility = ["//visibility:public"],
)

filegroup(
    name = "verilog_filelist",
    srcs = ["verilog/filelist.f"],
    visibility = ["//visibility:public"],
)

filegroup(
    name = "pyrope",
    srcs = glob(["pyrope/*.prp"]) + glob(["pyrope/manifest.json"], allow_empty = True),
    visibility = ["//visibility:public"],
)

filegroup(
    name = "pyrope_top",
    srcs = ["pyrope/fpu.prp"],
    visibility = ["//visibility:public"],
)

# The clean fluid tree (README "pyrope2"): one `fluid stage` per pipeline
# register, no stage_*/retry-flop modules. Same top and ports as fpu.v.
filegroup(
    name = "pyrope2",
    srcs = glob(["pyrope2/*.prp"]),
    visibility = ["//visibility:public"],
)

filegroup(
    name = "pyrope2_top",
    srcs = ["pyrope2/fpu.prp"],
    visibility = ["//visibility:public"],
)

# Simulation drivers: the .prp drives `lhd sim` (both language modes, via
# `import("lg:fpu")`), the .cpp is its Verilator twin with an IEEE-754 oracle;
# fpu2_stress_tb.prp is the fluid-aware random valid/retry test of pyrope2.
filegroup(
    name = "sim",
    srcs = glob([
        "sim/*.prp",
        "sim/*.cpp",
    ]),
    visibility = ["//visibility:public"],
)

# Verilog (ref) = pyrope2 (impl) state correspondence: every fluid flop and
# busy flag, one `ref=impl` pair per line (formal.lec.match spelling), for
# //bench:fpu_lec_pyrope2.
filegroup(
    name = "pyrope2_lec_map",
    srcs = ["verif/pyrope2.map"],
    visibility = ["//visibility:public"],
)

# Formal assert sidecar for the `fp_op_predec` unit (the opcode predecoder).
filegroup(
    name = "verif",
    srcs = glob(["verif/*.prp"]),
    visibility = ["//visibility:public"],
)

# No checked-in variants: bug1/comment1 are generated on fp_op_predec.prp
# (CORES generated_variants).
filegroup(
    name = "tests",
    srcs = glob(["tests/**"], allow_empty = True),
    visibility = ["//visibility:public"],
)

# The timing constraints of the synthesis benchmarks (bench/defs.bzl `sdc`).
exports_files(glob(["synth/*.sdc"]), visibility = ["//visibility:public"])
