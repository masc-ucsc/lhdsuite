"""Drive XiangShan's actual integer RF and three-way per-bank arbiter."""
print("""module IntegerPair;
  bit clock, reset;
  bit [71:0] address;
  bit [575:0] data;
  bit [8:0] enable;
  bit [287:0] rd;
  wire [3071:0] words, golden;
  bit [2:0] valid;
  bit [32:0] age;
  bit [7:0] row[3];
  bit [2:0] channel[3];
  bit flag[3], former[3];
  wire [2:0] grant, ready;
  int start, conflicts;
  PyRegFile filePort(.read(rd), .*);
  Oldest arb(.*);
  IntRegFile fileRef(.clock, .reset,""")
pins = []
for p in range(12):
    for bank in range(4):
        k = 4*p + bank
        pins.extend([f".io_readPorts_{p}_addr_{bank}(rd[{6*k}+:6])",
                     f".io_readPorts_{p}_data_{bank}(golden[{64*k}+:64])"])
for p in range(9):
    pins.extend([f".io_writePorts_{p}_wen(enable[{p}])",
                 f".io_writePorts_{p}_addr(address[{8*p}+:8])",
                 f".io_writePorts_{p}_data(data[{64*p}+:64])"])
print(",\n".join(pins) + ");")
print("OldestArbiter_42 arbRef(.clock,.reset,")
pins = []
for i in range(3):
    args = dict(valid=f"valid[{i}]", ready=f"ready[{i}]", bits_addr="6'd0",
                bits_robIdx_value=f"row[{i}]", bits_robIdx_flag=f"flag[{i}]",
                bits_robIdx_isFormer=f"former[{i}]", bits_chanelIdx=f"channel[{i}]",
                bits_issueValid=f"valid[{i}]")
    pins.extend(f".io_in_{i}_{k}({v})" for k, v in args.items())
print(",\n".join(pins) + ");")
print("""
  initial begin
    reset = 1;
    repeat(3) begin #2; clock=1; #2; clock=0; end
    reset=0;
    for (int n=0; n<16384; n++) begin
      start = n<25 ? n*9 : $urandom_range(223);
      enable = n<25 ? '1 : $urandom;
      for(int j=0; j<9; j++) begin
        address[j*8+:8]=(start+j)%224;
        data[j*64+:64]={$urandom,$urandom};
      end
      for(int j=0; j<48; j++)
        rd[j*6+:6]=j<4 ? start/4 : $urandom_range(55);
      valid=$urandom;
      start=$urandom_range(159);
      for (int j=0; j<3; j++) begin
        int offset, at;
        offset=$urandom_range(79);
        at=start+offset;
        flag[j]=(at>=160);
        row[j]=at%160;
        former[j]=$urandom;
        channel[j]=($urandom_range(1)*4)+j;
        age[j*11+:11]=offset*16+8*!former[j]+channel[j];
      end
      #1;
      if (grant !== (valid & ready)) $fatal(1,"read contention at %d, Pyrope %b stock %b",n,grant,valid&ready);
      if ($countones(valid)>1) conflicts++;
      #1; clock=1; #1;
      if (n>=25 && words !== golden) $fatal(1,"register read at %d",n);
      #1; clock=0;
    end
    $display("PASS IntegerPair %d contested cycles, %d bank reads",conflicts,48*(16384-25));
    $finish;
  end
endmodule
""")
