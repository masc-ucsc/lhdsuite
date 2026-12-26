"""Check ITTAGE region replacement on stock RTL with randomized hits and writes."""

import sys

from replay_module import replay


def wrapper(_rtl):
    pins = [
        ".clock(clock)",
        ".reset(reset)",
        ".io_writeValid(writeIn)",
        ".io_writeRegion(region)",
        ".io_writePointer(pointer)",
        ".io_updateRegion_0('0)",
        ".io_updateRegion_1('0)",
    ]
    for i in range(7):
        idx = i % 5
        src = "train" if i >= 5 else "req"
        read = "trainReq" if i >= 5 else "req"
        resp = "trainResp" if i >= 5 else "resp"
        dest = f"{'ab'[i // 2]}[{30 * (i % 2)}+:30]" if i < 4 else "c" if i == 4 else f"d[{(i - 5) * 30}+:30]"
        pins.extend(
            (
                f".io_{read}Pointer_{idx}({src}[{idx * 4}+:4])",
                f".io_{resp}Hit_{idx}(hit[{i}])",
                f".io_{resp}Region_{idx}({dest})",
            )
        )
    return f"""
module Pair(input clock,reset,writeIn,input [19:0] req,input [7:0] train,input [29:0] region,output [3:0] pointer,output [6:0] hit,output [59:0] a,b,d,output [29:0] c);
 RegionWays dut({",".join(pins)});
endmodule
"""


if __name__ == "__main__":
    sys.exit(replay(wrapper, "Regions.prp", "regions.cpp", "RG", 32768))
