"""Compare ALU queue ranks with the two sort stages in XiangShan Dispatch.sv."""

import re

from reduced_lec import main, read


def rank(src, work, bits):
    # Cut at the six pre-sort loads and enqueue counts. Compose the two
    # combinational cones across the IQSort/ValidCnt pipeline boundary.
    text = read(src, "Dispatch")
    stmt = {}
    for m in re.finditer(r"^  (?:wire\s+(?:\[\d+:0\]\s+)?|assign\s+)(\w+)\s*=\s*([^;]+);", text, re.MULTILINE):
        name = m[1]
        stmt[name] = m[0].replace("assign ", "wire ")
    for name, expr in re.findall(r"^    (IQSort(?:ValidCnt)?_alu_\d+(?:_\d+)?) <=\s*([^;]+);", text, re.MULTILINE):
        width = "[4:0]" if "ValidCnt" in name else ""
        stmt[name] = f"wire {width} {name} = {expr};"
    ref = [f"module Ref(input [{bits * 6 - 1}:0] load,input [11:0] arriving,output [35:0] selected);"]
    done = set()
    for i, exu in enumerate([0, 2, 4, 6, 7, 8]):
        base = "_issueQueueCountAddEnq_T" + (f"_{2 * exu}" if exu else "")
        extra = f"needAppendIQValidNumVec_{exu}"
        # At most two enqueues and at most 20 resident entries.
        sample = f"load[{bits * i} +: {bits}]"
        if bits == 5:
            sample = f"({sample} > 5'd20 ? 5'd20 : {sample})"
        ref.append(f"wire [4:0] {base}={sample};")
        ref.append(f"wire [3:0] {extra}=arriving[{2 * i} +: 2];")
        done.update((base, extra))

    def emit(name):
        if name in done:
            return
        done.add(name)
        line = stmt[name]
        for dep in re.findall(r"\b[a-zA-Z_]\w*", line.split("=", 1)[1]):
            if dep in stmt:
                emit(dep)
        ref.append(line)

    for i in range(6):
        for j in range(6):
            name = f"minIQSel_alu_{i}_{j}"
            emit(name)
            ref.append(f"assign selected[{6 * i + j}]={name};")
    if not all(f"IQSortValidCnt_alu_{i}" in done for i in range(6)):
        raise ValueError("expected both rank stages")
    ref.append("endmodule")
    sample = f"load#[{bits}*i..+{bits}]"
    if bits == 5:
        sample = f"if {sample} > 20 {{ 20 }} else {{ {sample} }}"
    return (
        "\n".join(ref),
        f"""const rank=import("../../backend/pyrope2/DispatchRank.rank")
pub comb Check(load:U{bits * 6},arriving:U12)->(selected:U36) {{
  mut counts:[6]U{bits}=nil
  mut extra:[6]U2=nil
  for i in 0..<6 {{
    counts[i]={sample}
    extra[i]=arriving#[2*i..+2]
  }}
  const order=rank<B={bits},N=6>(load=counts,arriving=extra)
  for i in 0..<6 {{
    for j in 0..<6 {{
      selected#[6*i+j]=U1(order.position[j]==i)
    }}
  }}
}}""",
    )


if __name__ == "__main__":
    main(
        {
            "ties": (1, "Six ALUs, one-bit pre-sort loads, two-bit arrivals", 0, lambda s, w: rank(s, w, 1)),
            "full": (
                1,
                "Six ALUs with 0 to 20 resident entries and two-bit arrivals",
                0,
                lambda s, w: rank(s, w, 5),
            ),
            "rank": (1, "Six ALUs, four-bit pre-sort loads, two-bit arrivals", 0, lambda s, w: rank(s, w, 4)),
        },
        __doc__,
    )
