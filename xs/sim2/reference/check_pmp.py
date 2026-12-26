"""Exercise all 32 PMP address CSRs against the generated CSR handler."""

import sys

from replay_module import replay


def wrapper(_rtl):
    pins = []
    for i in range(32):
        for field, bit in zip("RWXAL", (0, 1, 2, 3, 7), strict=True):
            pins.append(f".io_in_pmpCfg_{i}_{field}(fields[{8 * (i % 8) + bit} +: {2 if field == 'A' else 1}])")
        pins.append(f".io_out_pmpAddrRData_{i}(words[{64 * i} +: 64])")
    return f"""
module Pair(input clock, reset, enable, input [4:0] idx, input [63:0] fields, data, output [63:0] word);
  wire [2047:0] words;
  PMPEntryHandleModule dut(.clock(clock),.reset(reset),.io_in_wen(enable),.io_in_ren(1'b1),
    .io_in_addr(12'h3b0+idx),.io_in_wdata(data),{",".join(pins)});
  assign word=words[idx*64 +: 64];
endmodule
"""


if __name__ == "__main__":
    sys.exit(replay(wrapper, "PmpBank.prp", "pmp_bank.cpp", "PMP", 32768))
