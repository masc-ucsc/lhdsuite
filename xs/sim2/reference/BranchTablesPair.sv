// Forward the actual S2 metadata to training. Separate writes from reads.
// After cold allocation, use direction errors to train longer histories.
module BranchTablesPair;
  bit clock, reset, read0, read1, update, retire, taken, miss;
  bit [63:0] pc, target;
  bit [4:0] position;
  wire [48:0] second = {pc[49:5] + 45'd1, 4'b0};
  wire hit, base, provider, quick, late;
  wire used, ready;
  bit started;
  wire [2:0] selected, idx[10];
  wire [9:0] useProvider;
  bit [7:0] tables;
  wire [63:0] dest;
  wire [9:0] found, count, provided, early, finalDir;
  wire [49:0] address[10];
  PyBranchTables port(.*);
  `include "branch_table_pins.svh"

  task automatic tick;
    #2; clock = 1; #2; clock = 0;
  endtask
  int hits, providers, diffs;
  initial begin
    reset = 1;
    repeat (4) tick();
    reset = 0;
    repeat (1024) begin
      started = tage.io_sramResetDone;
      tick();
      if (ready !== started) $fatal(1, "TAGE startup mismatch at %0t, Pyrope=%b stock registered=%b", $time, ready, started);
    end
    if (!ready) $fatal(1, "TAGE never ready");
    for (int n = 0; n < 4096; n++) begin
      pc = 64'h80000000 + (n & 31)*128 + (n[0] ? 32 : 0);
      target = pc + (n[1] ? 64'h200 : -64'h120);
      position = n[4:0];
      read0 = 1;
      tick();
      read0 = 0;
      read1 = 1;
      tick();
      read1 = 0;
      if (hit !== (|found))
        $fatal(1, "lookup %d PC %h pos %d hit %b/%b", n, pc, position, hit, found);
      for (int i = 0; i < 10; i++) begin
        if (found[i]) begin
          if (dest[50:1] !== address[i] || base !== count[i])
            $fatal(1, "lookup %d base %b/%b target %h/%h", n, base, count[i], dest, {address[i],1'b0});
          if (provider && (used !== useProvider[i] || selected !== idx[i]))
            $fatal(1, "lookup %d table %d/%d used %b/%b", n, selected, idx[i], used, useProvider[i]);
          if (provider) tables[selected] = 1;
          if ({provider,quick,late} !== {provided[i],early[i],finalDir[i]})
            $fatal(1, "lookup %d provider/fast/late %b%b%b/%b%b%b",n,provider,quick,late,provided[i],early[i],finalDir[i]);
        end
      end
      hits += hit;
      providers += provider;
      diffs += quick != late;
      taken = n < 32 || (n >= 64 && $urandom_range(1));
      miss = !hit || late != taken;
      update = 1;
      tick();
      update = 0;
      retire = 1;
      tick();
      retire = 0;
      repeat (8) tick();
    end
    if (tables != 255 || hits != 4064 || providers == 0 || diffs == 0) $fatal(1, "coverage %d %d %d", hits, providers, diffs);
    $display("PASS BranchTables 4096 lookups, %d hits, %d providers, %d fast/late differences across 8 tables", hits, providers, diffs);
    $finish;
  end
endmodule
