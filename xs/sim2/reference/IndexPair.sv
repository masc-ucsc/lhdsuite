module IndexPair;
  bit clock, reset;
  bit [2:0] uop;
  bit [7:0] index, length;
  bit [1:0] sew;
  bit vm, vma, vta;
  bit [127:0] mask, prior;
  bit [15:0] enabled;
  bit [4:0] beginByte, endByte;
  wire [127:0] data, result, raw, expected;
  wire [7:0] next;
  integer lanes, base;
  integer count=0;

  IndexReference reference(.clock, .reset, .uop, .sew, .beginByte, .endByte,
    .enabled, .vma, .vta, .old(prior), .raw, .result(expected));
  IndexUnit port(.*);
  initial begin
    for (int width=0; width<4; width++) begin
      sew=width;
      lanes=16 >> width;
      for (int regnum=0; regnum<8; regnum++) begin
        uop=regnum;
        base=regnum*lanes;
        for (int start=0; start<lanes; start++) begin
          for (int n=0; n<=lanes+(regnum<7); n++) begin

            for (int mode=0; mode<8; mode++) begin
              {vm,vma,vta}=mode;
              index=base+start;
              length=base+n;
              beginByte=start << width;
              endByte=n>=lanes ? 16 : n << width;
              prior={$urandom,$urandom,$urandom,$urandom};
              mask={$urandom,$urandom,$urandom,$urandom};
              for (int i=0;i<16;i++) enabled[i]=vm || mask[base+(i >> width)];
              #1;
              if (raw !== data || result !== (index<length ? expected : prior) || next !== base+lanes)
                $fatal(1,"sew %0d uop %0d start %0d vl %0d mode %0d raw %h/%h merged %h/%h",sew,uop,index,length,mode,raw,data,expected,result);
              count++;
            end
          end
        end
      end
    end
    $display("PASS %0d vector index and merge cases",count);
    $finish;
  end
endmodule
