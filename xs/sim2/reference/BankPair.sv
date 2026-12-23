// S3 request at the leading edge. Compare the result at S5, before
// accepting that cycle's request. Alternating banks sustain one per cycle.
module BankPair;
  reg clock=0, reset=1, valid=0, write=0;
  reg [12:0] addr=0;
  reg [511:0] payload=0, expected[0:8191];
  wire [511:0] upstream, port;
  wire ref_error, port_error;
  wire [547:0] codeword = a5[0] ? original.ds._arrays_1_io_r_resp_data_0_data
                                : original.ds._arrays_0_io_r_resp_data_0_data;
  reg [547:0] damaged, clean;
  reg [511:0] raw;
  integer cycle, count=0, k, lane;
  reg [12:0] a4, a5;
  reg v4=0, v5=0;
  BankReference original(.clock,.reset,.valid,.write,.set(addr[9:0]),.way(addr[12:10]),.payload,.value(upstream),.error(ref_error));
  DataStorage translated(.clock,.reset,.addr,.tap(13'b0),.wr(addr),.enable(write && valid),.data(payload),.read(port),.lookup(valid && !write),.error(port_error));
  task tick;
    begin
      #4;
      if (v5) begin
        if (translated.s5 !== codeword) $fatal(1,"ECC layout mismatch at %h ref %h port %h", a5,codeword,translated.s5);
        if (ref_error !== 0 || port_error !== 0) $fatal(1,"unexpected ECC error");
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
    // Stop at S5 with a read of bank zero. Perturb each payload and
    // check bit at the decoder inputs. XSCache reports uncorrected data.
    valid=1; addr=0; tick;
    valid=0; tick;
    #4;
    clean=codeword;
    if (translated.s5 !== clean || port !== expected[0]) $fatal(1,"bad fault setup");
    force original.ds._arrays_0_io_r_resp_data_0_data=damaged;
    force translated.s5=damaged;
    for (k=0;k<1096;k=k+1) begin
      damaged=clean ^ (548'b1 << (k%548));
      if (k>=548) damaged=damaged ^ (548'b1 << ((k+1)%548));
      for (lane=0;lane<4;lane=lane+1) raw[128*(3-lane)+:128]=damaged[137*lane+:128];
      #2;
      if (ref_error !== 1 || port_error !== 1 || upstream !== raw || port !== raw)
        $fatal(1,"S5 ECC fault mismatch %d", k);
    end
    $display("PASS %0d S3 to S5 comparisons and 1096 ECC faults", count);
    $finish;
  end
endmodule
