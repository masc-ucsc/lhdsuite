// Yunsuan's move datapath takes one bit per byte. In RVV the
// predicate is one bit per element, indexed across the LMUL group.
module VectorMovePair;
  bit [127:0] a, b, mask;
  bit [63:0] scalar;
  bit [7:0] index;
  bit [1:0] sew;
  bit broadcast, vm;
  bit [15:0] byteEnable;
  wire [127:0] operand, result, expectResult, expectOperand;
  wire [127:0] src=broadcast ? {64'b0,scalar} : b;
  wire [4:0] op={2'b0,broadcast,sew};
  PyVectorMove translated(.*);
  VectorMove upstream(.io_in_bits_opcode(op), .io_in_bits_info_vm(vm),
    .io_in_bits_info_vsew(sew), .io_in_bits_vs2(a), .io_in_bits_vs1(src),
    .io_in_bits_mask(byteEnable), .io_out_bits_vd(expectResult));
  VectorMove unmasked(.io_in_bits_opcode(op), .io_in_bits_info_vm(1'b1),
    .io_in_bits_info_vsew(sew), .io_in_bits_vs2(a), .io_in_bits_vs1(src),
    .io_in_bits_mask('1), .io_out_bits_vd(expectOperand));
  initial begin
    for (int i=0; i<32768; i++) begin
      sew=i[1:0];
      broadcast=i[2];
      vm=i[3];
      a={$urandom,$urandom,$urandom,$urandom};
      b={$urandom,$urandom,$urandom,$urandom};
      mask={$urandom,$urandom,$urandom,$urandom};
      scalar={$urandom,$urandom};
      index=(i[6:4]*(16>>sew))+($urandom%(16>>sew));
      for (int j=0; j<16; j++)
        byteEnable[j]=mask[(i[6:4]*16+j)>>sew];
      #1;
      if (result!==expectResult || operand!==expectOperand)
        $fatal(1,"case %d sew %d index %d result %h/%h operand %h/%h",i,sew,index,
               expectResult,result,expectOperand,operand);
    end
    $display("PASS 32768 vector moves, merges and broadcasts");
    $finish;
  end
endmodule
