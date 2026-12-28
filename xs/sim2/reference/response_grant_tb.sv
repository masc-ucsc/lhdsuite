// Stock OpenLLC TxDat selector against the compiled Pyrope arbiter.
// Exercise stalls, idle cycles, simultaneous offers and repeated resets.
module response_grant_tb;
  logic advance, clock, reset;
  logic [15:0] valid, ref_grant, dut_grant;
  Ref ref_model(.grant(ref_grant), .*);
  ResponseGrant dut(.grant(dut_grant), .*);
  initial begin
    clock = 0;
    for (int i = 0; i < 65536; ++i) begin
      reset = i % 4093 == 0;
      advance = (i % 11 > 2) && ($urandom_range(3) != 0);
      valid = i % 29 == 0 ? 16'b0 : i % 31 == 0 ? 16'hffff : 16'($urandom);
      #1;
      if (!reset && dut_grant !== ref_grant)
        $fatal(1, "cycle %d, offers %h, advance %b, stock %h, Pyrope %h", i, valid, advance, ref_grant, dut_grant);
      clock = 1;
      #1;
      clock = 0;
    end
    $display("PASS 65536 response selections");
    $finish;
  end
endmodule
