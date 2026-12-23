// S3 request at the leading edge. Compare the result at S5, before
// accepting that cycle's request. Alternating banks sustain one per cycle.
module BankPair;
  reg clock=0, reset=1, valid=0, write=0;
  reg [12:0] addr=0;
  reg [511:0] payload=0, expected[0:8191];
  wire [511:0] upstream, port;
  integer cycle, count=0, k, lane;
  reg [12:0] a4, a5;
  reg v4=0, v5=0;
  BankReference original(.clock,.reset,.valid,.write,.set(addr[9:0]),.way(addr[12:10]),.payload,.value(upstream));
  DataStorage translated(.clock,.addr,.tap(13'b0),.wr(addr),.enable(write && valid),.data(payload),.read(port));
  task tick;
    begin
      #4;
      if (v5) begin
        if (upstream !== expected[a5] || port !== expected[a5])
          $fatal(1,"S5 mismatch cycle %0d row %0h reference %h Pyrope %h expected %h",
                 cycle,a5,upstream,port,expected[a5]);
        count=count+1;
      end
      v5=v4; a5=a4; v4=valid && !write; a4=addr;
      #1 clock=1; #5 clock=0;
    end
  endtask
  initial begin
    repeat (4) tick;
    reset=0;
    for (cycle=0;cycle<16384;cycle=cycle+1) begin
      // An odd multiplier permutes all rows and alternates low set bits.
      valid=1; write=cycle<8192;
      addr=write ? cycle : cycle*1877;
      if (write) begin
        for (lane=0;lane<16;lane=lane+1)
          payload[32*lane+:32]=(lane+1)*32'h6a09333d ^ cycle*32'h15a4e35;
        expected[addr]=payload;
      end
      tick;
    end
    valid=0; tick; tick;
    // Same-bank reads separated by the mandatory bubble.
    for (k=0;k<256;k=k+1) begin
      valid=1; addr=k*32; tick;
      valid=0; tick;
    end
    tick; tick;
    if (count!=8448) $fatal(1,"lost read response");
    $display("PASS %0d S3 to S5 read comparisons", count);
    $finish;
  end
endmodule
