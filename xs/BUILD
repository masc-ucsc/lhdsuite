load("@rules_shell//shell:sh_test.bzl", "sh_test")

filegroup(
    name = "pyrope2",
    srcs = glob(["*/pyrope2/*.prp"]) + ["//chipyard:pyrope2"],
    visibility = ["//visibility:public"],
)

sh_test(
    name = "xs_test",
    size = "large",
    srcs = ["sim2/check.sh"],
    args = [
        "$(rlocationpath @livehd//lhd:lhd)",
        "$(rlocationpath @livehd//lhd:lhd_simrt)",
    ],
    data = glob(["sim2/*.prp", "sim2/*.py", "programs/*.hex", "programs/training/*.hex", "programs/*.sig"]) + [
        ":pyrope2",
        "@livehd//lhd:lhd",
        "@livehd//lhd:lhd_simrt",
    ],
)
