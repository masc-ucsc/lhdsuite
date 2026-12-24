// Compare the index at S0 and the raw tag registered into S1 (position zero).
module PathKeysPair;
  bit clock, reset, taken;
  bit [63:0] pc, target;
  bit [4:0] position;
  wire [10:0] idx[8], refIndex[8];
  wire [12:0] tag[8], refTag[8];
  bit [12:0] expected[8];
  `include "pathkeys_pins.svh"
  initial begin
    reset = 1;
    repeat (4) begin #2; clock = 1; #2; clock = 0; end
    reset = 0;
    for (int n = 0; n < 32768; n++) begin
      pc = {$urandom, $urandom} & 64'hffff_fffe;
      target = {$urandom, $urandom} & 64'hffff_fffe;
      position = $urandom;
      taken = $urandom;
      #2;
      for (int i = 0; i < 8; i++) begin
        if (idx[i] !== refIndex[i]) $fatal(1, "cycle %d T%d index %h vs %h", n, i, idx[i], refIndex[i]);
        expected[i] = tag[i];
      end
      clock = 1;
      #2;
      for (int i = 0; i < 8; i++)
        if (expected[i] !== refTag[i]) $fatal(1, "cycle %d T%d tag %h vs %h", n, i, expected[i], refTag[i]);
      clock = 0;
    end
    $display("PASS PathKeys 32768 cycles, 8 TAGE tables");
    $finish;
  end
endmodule
