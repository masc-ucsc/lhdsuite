"""Replace the two LiveHD RAM encodings with width-specialized opaque interfaces."""

import re
from pathlib import Path


def preprocess(src, out):
    s = Path(src).read_text()
    # Avoid slang emitting RTLIL module names with escaped whitespace.
    s = re.sub(
        r"(?m)^([^ \n]+) \\([^ \n]+) +\(",
        lambda m: m[0] if m[1] == "module" else m[1] + " safeinst_" + m[2].encode().hex() + "(",
        s,
    )
    sizes = {}

    # A whole-array read makes LiveHD emit a packed register with explicit
    # writes. Keep that port and each addressed port on the opaque boundary.
    def packed(m):
        n, bits = int(m[1]) + 1, int(m[2]) + 1
        key = m[3]
        addr = max(1, (n - 1).bit_length())
        ports = ["input clk"]
        args = ["clock"]
        reset = "if (reset) begin" in m[0]
        if reset:
            ports.append("input reset")
            args.append("reset")
        writes = m[4].splitlines()
        for i, line in enumerate(writes):
            en, idx, val = re.fullmatch(r" +if \((.*)\) " + key + r"\[(.*)\] <= (.*);", line).groups()
            ports.extend([f"input we{i}", f"input [{addr - 1}:0] wa{i}", f"input [{bits - 1}:0] wd{i}"])
            args.extend([en, idx, val])
        full = False
        r = 0
        for line in m[5].splitlines():
            dest, idx = re.fullmatch(r"assign (.*) = " + key + r"(?:\[(.*)\])?;", line).groups()
            if idx is None:
                full = True
                ports.append(f"output [{n * bits - 1}:0] all_data")
            else:
                ports.extend([f"input [{addr - 1}:0] ra{r}", f"output [{bits - 1}:0] rd{r}"])
                args.append(idx)
                r += 1
            args.append(dest)
        name = f"SRAM_{n}x{bits}_{r}r{len(writes)}wpacked{int(reset)}_{int(full)}"
        sizes[name] = "(* blackbox *) module " + name + "(" + ",\n".join(ports) + ");\nendmodule\n"
        return name + " " + key + "(" + ", ".join(args) + ");\n"

    s = re.sub(
        r"(?m)^reg \[(\d+):0\]\[(\d+):0\] (__lhdmem_\w+_data);\n"
        r"(?:wire .* \3_rst = .*\ninitial begin\n(?:  .*\n)+end\n)?"
        r"always @\(posedge clock\) begin\n(?:  if \(reset\) begin\n(?:    .*\n)+  end else begin\n)?"
        r"((?: +if .*\n)+)(?:  end\n)?end\n((?:assign .* = \3.*;\n)+)",
        packed,
        s,
    )
    if re.search(r"(?m)^reg .*__lhdmem_\w+_data;\n(?:wire .*_data_rst|always @\(posedge)", s):
        raise ValueError("unhandled packed memory")

    def specialize(m):
        r, w = map(int, m.group(1, 2))
        bits, n, lanes = [
            int(re.search(r"\." + k + r"\((\d+)\)", m[3])[1]) for k in ["BITS", "SIZE", "WENSIZE"]
        ]
        name = f"SRAM_{n}x{bits}_{r}r{w}w{lanes}m"
        ports = ["input clk"]
        addr = max(1, (n - 1).bit_length())
        for i in range(r):
            ports.extend(
                [
                    f"input [{addr - 1}:0] rd_addr_{i}",
                    f"input rd_enable_{i}",
                    f"output [{bits - 1}:0] rd_dout_{i}",
                ]
            )
        for i in range(w):
            ports.extend(
                [
                    f"input [{addr - 1}:0] wr_addr_{i}",
                    f"input [{lanes - 1}:0] wr_enable_{i}",
                    f"input [{bits - 1}:0] wr_din_{i}",
                ]
            )
        sizes[name] = "(* blackbox *) module " + name + "(" + ",\n".join(ports) + ");\nendmodule\n"
        return name + " " + m[4] + "("

    s = re.sub(r"(?m)^cgen_memory_(\d+)rd_(\d+)wr\w* #\((.*)\) (\w+)\(", specialize, s)
    if re.search(r"(?m)^cgen_memory_", s):
        raise ValueError("unhandled memory")
    Path(out).write_text(s + "\n" + "\n".join(sizes.values()))
    return " ".join("--blackboxed-module " + n for n in sizes)
