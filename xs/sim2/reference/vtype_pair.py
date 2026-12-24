"""Connect packed Pyrope vector types to the DefaultConfig decoder."""
ref = [".clock", ".reset", ".in_canUpdateVType(update)",
       ".in_commitVType_vtype_valid(commit)", ".in_commitVType_hasVsetvl(setVl)",
       ".in_walkVType_valid(walk)", ".in_walkToArchVType(toArch)"]
port = [".clock", ".reset", ".inst", ".valid", ".update", ".after",
        ".\\before (prior)"]
for name in ("walk", "walked", "toArch", "setVl", "fromVl", "commit", "committed"):
    port.append(f".\\control.{name} ({name})")


def vtype(name, bits, base=0):
    for field, offset, width in (("illegal", 8, 1), ("vma", 7, 1), ("vta", 6, 1),
                                 ("vsew", 3, 3), ("vlmul", 0, 3)):
        ref.append(f".{name}_{field}({bits}[{base+offset}+:{width}])")


vtype("in_walkVType_bits", "walked")
vtype("in_vsetvlVType", "fromVl")
vtype("in_commitVType_vtype_bits", "committed")
for i in range(8):
    ref.extend([f".in_insts_{i}_valid(valid[{i}])",
                f".in_insts_{i}_bits(inst[{32*i}+:32])"])
    vtype(f"out_vtype_{i}", "expectAfter", 9*i)
    vtype(f"out_specvtype_{i}", "expectPrior", 9*i)
for module, pins in (("VTypeGen upstream", ref), ("PyVTypeGen translated", port)):
    print(module + "(\n  " + ",\n  ".join(pins) + "\n);")
