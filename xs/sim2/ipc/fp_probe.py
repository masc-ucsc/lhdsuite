"""Add SQ address availability and early load/store progress to the stock miss trace."""

from forward_probe import PREFIX, main
from miss_probe import probe as misses


def probe(header):
    lines = [misses(header).removesuffix("}")]

    def pin(name):
        field = PREFIX + name
        if field + ";" not in header:
            raise ValueError(field)
        return "static_cast<unsigned long long>(rootp->" + field + ")"

    for i in range(2):
        for label, prefix, addr in (
            ("STA", f"inner_StoreUnit_{i}__DOT__s0__DOT__", "vaddr"),
            ("LDA", f"inner_LoadUnit_{i}__DOT__s0__DOT__", "vaddr"),
            ("STPA", f"inner_StoreUnit_{i}__DOT__s1__DOT__", "paddr"),
        ):
            lines.append(
                f"if ({pin(prefix + 'pipeOutValid')}) fprintf(stderr, "
                f'"{label} %u {i} %llx\\n", cycle, {pin(prefix + "pipeOutBits_" + addr)});'
            )
        sq = "inner_lsq__DOT__storeQueue__DOT__physicalQueue__DOT__ctrlEntries_" + str(i)
        a, d = pin(sq + "_addrValid"), pin(sq + "_dataValid")
        lines.append(
            f"static int old{i} = 0; int sq{i} = {a} + 2*{d}; "
            f'if (old{i} != sq{i}) fprintf(stderr,"SQ %u {i} %d\\n",cycle,sq{i}); old{i}=sq{i};'
        )
    return "\n".join(lines + ["}"])


if __name__ == "__main__":
    main(probe, __doc__)
