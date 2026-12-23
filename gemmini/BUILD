load("@rules_shell//shell:sh_test.bzl", "sh_test")

ACCELERATOR = [
    "pyrope2/Arithmetic.prp",
    "pyrope2/CounterFile.prp",
    "pyrope2/DMA.prp",
    "pyrope2/ExecuteController.prp",
    "pyrope2/FloatingPoint.prp",
    "pyrope2/Gemmini.prp",
    "pyrope2/GemminiConfig.prp",
    "pyrope2/GemminiISA.prp",
    "pyrope2/LoopConv.prp",
    "pyrope2/LoopMatmul.prp",
    "pyrope2/MemoryLink.prp",
    "pyrope2/Normalizer.prp",
    "pyrope2/ReadAhead.prp",
    "pyrope2/ReservationStation.prp",
    "pyrope2/Scratchpad.prp",
    "pyrope2/SpatialArray.prp",
]

# Gemmini (ucb-bar DNN accelerator generator), standalone TPU-like core: a 4x4
# systolic mesh (8-bit inputs, 32-bit accumulators) + AccumulatorMem, without
# the RoCC/rocket-chip front end. Verilog = GemminiTPU.sv from the Chisel 6.2.0
# extraction in /mada/users/frabieik/gemmini_tpu (`sbt "runMain gemmini.Top"`);
# pyrope/ = `lhd compile verilog --top GemminiTPU` (lhd d088d9039).

filegroup(
    name = "verilog",
    srcs = glob(["verilog/*.sv"]) + ["verilog/filelist.f"],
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
    srcs = glob(["pyrope/GemminiTPU.prp"]),
    visibility = ["//visibility:public"],
)

# The hand-maintained, loop-cleaned tree. Same top.
filegroup(
    name = "pyrope2",
    srcs = glob(["pyrope2/*.prp"], exclude = ACCELERATOR),
    visibility = ["//visibility:public"],
)

filegroup(
    name = "pyrope2_top",
    srcs = ["pyrope2/GemminiTPU.prp"],
    visibility = ["//visibility:public"],
)

filegroup(
    name = "sim",
    srcs = glob(["sim/*.prp", "sim/*.cpp"], allow_empty = True),
    visibility = ["//visibility:public"],
)

filegroup(
    name = "verif",
    srcs = glob(["verif/*.prp"], allow_empty = True),
    visibility = ["//visibility:public"],
)

filegroup(
    name = "tests",
    srcs = glob(["tests/**"], allow_empty = True),
    visibility = ["//visibility:public"],
)

# The timing constraints of the synthesis benchmarks (bench/defs.bzl `sdc`).
exports_files(glob(["synth/*.sdc"]), visibility = ["//visibility:public"])

filegroup(
    name = "accelerator",
    srcs = ACCELERATOR + [
        "//chipyard:pyrope2",
        "//rocket:pyrope2",
    ],
    visibility = ["//visibility:public"],
)

sh_test(
    name = "accelerator_test",
    size = "large",
    srcs = ["sim2/check.sh"],
    args = [
        "$(rlocationpath @livehd//lhd:lhd)",
        "$(rlocationpath @livehd//lhd:lhd_simrt)",
    ],
    data = glob(["sim2/*.prp"]) + [
        ":accelerator",
        "@livehd//lhd:lhd",
        "@livehd//lhd:lhd_simrt",
    ],
)
