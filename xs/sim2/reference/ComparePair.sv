module ComparePair;
  bit clock, reset, broadcast, vm, vma;
  bit [1:0] sew;
  bit [2:0] fn;
  bit [7:0] index, length;
  bit [63:0] scalar;
  bit [127:0] a, b, rhs, mask, prior, want;
  wire [15:0] raw, expected;
  wire [127:0] result;
  integer lanes, base;
  VectorCompare port(.*);
  CompareReference refAlu(.a, .b(rhs), .sew, .fn, .clock, .reset, .expected);
  initial begin
    for (int t=0; t<32768; t++) begin
      {broadcast,vm,vma,sew,fn}=t[7:0];
      lanes=16 >> sew;
      base=lanes*t[10:8];
      index=base+$urandom%lanes;
      length=base+$urandom%(lanes+1);
      scalar={$urandom,$urandom};
      a={$urandom,$urandom,$urandom,$urandom};
      b={$urandom,$urandom,$urandom,$urandom};
      case (sew)
        0: rhs={16{scalar[7:0]}};
        1: rhs={8{scalar[15:0]}};
        2: rhs={4{scalar[31:0]}};
        3: rhs={2{scalar}};
      endcase
      if (!broadcast) rhs=b;
      if (t[11+:2]==0) a=rhs;
      prior={$urandom,$urandom,$urandom,$urandom};
      mask={$urandom,$urandom,$urandom,$urandom};
      #1;
      want=prior;
      if (index<length) begin
        for (int i=0; i<128; i++) begin
          if (i>=length) want[i]=1;
          else if (i>=index && (vm || mask[i])) want[i]=expected[i-base];
          else if (i>=index && vma) want[i]=1;
        end
      end
      if (raw!==expected || result!==want)
        $fatal(1,"case %0d sew %d fn %d raw %h/%h mask %h/%h",t,sew,fn,raw,expected,result,want);
    end
    $display("PASS 32768 vector comparisons and packed writes");
    $finish;
  end
endmodule
