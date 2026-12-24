// Reduce one register with a scalar loop, including the accumulator from
// the preceding register. The optional Chisel unit is experimental.
module VectorReducePair;
  bit [127:0] data, mask, prior;
  bit [63:0] seed;
  bit [2:0] fn, uop;
  bit [1:0] sew;
  bit [7:0] index, length;
  bit vm, vta;
  wire [127:0] result;
  PyVectorReduce translated(.*);

  `ifdef VECTOR_PATCH
    wire [127:0] upstream;
    IntegerReduction referenceUnit(
      .in_ex_0_valid(1'b1), .in_ex_0_bits_ctrl_opcode({6'b0,fn,1'b0,sew}),
      .in_ex_0_bits_ctrl_uopIdx(uop), .in_ex_0_bits_ctrl_vm(vm),
      .in_ex_0_bits_ctrl_vtype_vta(vta), .in_ex_0_bits_data_vl(length),
      .in_ex_0_bits_data_v0(mask), .in_ex_0_bits_data_src_0({64'b0,seed}),
      .in_ex_0_bits_data_src_1(data), .in_ex_0_bits_data_src_2(prior),
      .out_ex_0_bits_data_vec_normal(upstream));
  `endif

  int patched;
  initial begin
    for (int t=0; t<32768; t++) begin
      int width;
      bit [63:0] active, acc, elem;
      bit [127:0] expected;
      sew=t[1:0];
      fn=t[4:2];
      uop=t[7:5];
      vm=t[8];
      vta=t[9];
      width=8<<sew;
      index=uop*(128/width);
      length=t[14:10]==0 ? 0 : $urandom_range(1024/width);
      data={$urandom,$urandom,$urandom,$urandom};
      mask={$urandom,$urandom,$urandom,$urandom};
      prior={$urandom,$urandom,$urandom,$urandom};
      seed={$urandom,$urandom};
      #1;
      active=64'hffffffffffffffff>>(64-width);
      acc=seed&active;
      for (int j=0; j<128/width; j++) begin
        if (index+j<length && (vm || mask[index+j])) begin
          elem=(data>>(j*width))&active;
          case (fn)
            0: acc=(acc+elem)&active;
            1: acc&=elem;
            2: acc|=elem;
            3: acc^=elem;
            4: if (elem<acc) acc=elem;
            5: if ($signed(elem<<(64-width))<$signed(acc<<(64-width))) acc=elem;
            6: if (elem>acc) acc=elem;
            7: if ($signed(elem<<(64-width))>$signed(acc<<(64-width))) acc=elem;
          endcase
        end
      end
      expected=prior;
      if (length!=0)
        expected=((vta ? '1 : prior) & ~{64'b0,active}) | {64'b0,acc};
      if (result!==expected)
        $fatal(1,"case %d op %d SEW %d VL %d port %h expected %h",t,fn,width,length,result,expected);
      `ifdef VECTOR_PATCH
        if (upstream!==expected)
          $fatal(1,"case %d op %d SEW %d VL %d Chisel %h expected %h",t,fn,width,length,upstream,expected);
        patched++;
      `endif
    end
    $display("PASS 32768 integer reductions against scalar loop, %0d experimental Chisel comparisons",patched);
    $finish;
  end
endmodule

