"""Replay LiveHD vector lane transactions against stock Yunsuan Verilator modules."""

import re
import sys

from replay_module import replay


def wrapper(rtl):
    # The FMUL append/significand and all exception sidebands go into FALU.
    # A stable transaction exercises the datapath independently of scheduling.
    fields = re.findall(r"input\s+io_in_inCtrlFromVFMul_(\w+)", (rtl / "VectorFALU.sv").read_text())
    assert len(fields) == 25
    wires = "\n".join(f"wire {k};" for k in fields)
    send = ",".join(f".io_outToFADD_FMULToFADDCtrl_{k}({k})" for k in fields)
    receive = ",".join(f".io_in_inCtrlFromVFMul_{k}(fused & {k})" for k in fields)
    return f"""
module Pair(input clock, reset, start, input [63:0] a,b,d,input [5:0] fn,input [1:0] sew,
            input [2:0] rm, input [8:0] code,input [3:0] src,dst,
            output [63:0] sum,product,quotient,converted,output [4:0] sf,pf,cf,
            output [19:0] qf,output ready,done);
  wire fused=fn>=40;
  wire [63:0] mul;
  wire [52:0] extra;
  {wires}
  VectorFMUL m(.clock,.reset,.io_fire(1'b1),.io_in_isFMUL(!fused),.io_in_isNeg(fused && fn[0]),
      .io_in_fp_fmt(sew),.io_in_round_mode(rm),.io_in_fp_a(fused && !fn[2]?d:a),.io_in_fp_b(b),
      .io_out_fpResult(product),.io_out_fflagsVec_0(pf),.io_outToFADD_fpA(mul),.io_outToFADD_fpAAppend(extra),{send});
  wire [9:0] op={{3'b0,fn==2 || fn==39,3'b0,sew,1'b1}};
  VectorFALU add(.clock,.io_fire(1'b1),.io_in_opcode(op),.io_in_fpA(fused?mul:(fn==39?b:a)),
      .io_in_fpB(fused?(fn[2]?d:a):(fn==39?a:b)),.io_in_fpAAppend(fused?extra:0),
      .io_in_roundMode(rm),.io_in_isSubFromVFMul(fused && (fn[1]^fn[0])),{receive},
      .io_out_fpResult(sum),.io_out_fflagsVec_0(sf));
  VectorFloatDivider div(.clock,.reset,.io_start_valid_i(start),.io_start_ready_o(ready),
      .io_flush_i(1'b0),.io_fp_format_i(sew),.io_opa_i(fn==33?b:a),.io_opb_i(fn==33?a:b),
      .io_is_sqrt_i(fn==19),.io_rm_i(rm),.io_finish_valid_o(done),.io_fpdiv_res_o(quotient),.io_fflags_o(qf));
  wire [63:0] norm,narrow; wire [4:0] nf,xf;
  wire truncate = code[2:1]==0 && src>dst;
  assign converted = truncate?narrow:norm;
  assign cf=truncate?xf:nf;
  CVT64NarrowConvert nc(.clock,.reset,.io_in_fire(1'b1),.io_in_ctrl_opType(code),.io_in_ctrl_rm(rm),
      .io_in_ctrl_inSew1H(src),.io_in_ctrl_outSew1H(dst),.io_in_ctrl_isScalarFpInst(1'b0),.io_in_data_src(a),
      .io_out_ex2_res(narrow),.io_out_ex2_fflags(xf));
  CVT64 conv(.clock,.reset,.io_in_fire(1'b1),.io_in_ctrl_opType(code),.io_in_ctrl_rm(rm),
      .io_in_ctrl_inSew1H(src),.io_in_ctrl_outSew1H(dst),.io_in_data_src(a),
      .io_out_ex2_res(norm),.io_out_ex2_fflags(nf));
endmodule
"""


if __name__ == "__main__":
    sys.exit(replay(wrapper, "FloatElement.prp", "vector_float.cpp", "VF", 59904))
