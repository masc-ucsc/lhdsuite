// Exercise the actual DefaultConfig directory. Use an empty set so
// the preferred victim is way zero. The next S1 sees the current S3.
module RefillPair;
  bit clock, reset, request;
  bit [9:0] row;
  bit [159:0] rows;
  bit [47:0] ways;
  bit [15:0] valid, dirHit, blockRefill;
  wire ready, early, done, replay, fast, response, retry;
  wire [7:0] chosen, occupied;
  wire [2:0] pick;
  wire fire = request && ready;
  wire [7:0] concurrent = response && !retry ? (8'b1 << pick) : 0;
  `include "directory_pins.svh"
  Refill port(.*);
  FreeWay select_way(.occupied, .pick);
  int checks, stalls;
  initial begin
    reset = 1;
    for (int cycle=0; cycle<10000; cycle++) begin
      reset = cycle < 3;
      request = cycle > 1100 && cycle < 9998 && cycle%11 != 0;
      row = cycle[0];
      valid = $urandom;
      dirHit = $urandom;
      blockRefill = $urandom;
      for (int i=0; i<16; i++) begin
        ways[3*i+:3] = $urandom;
        rows[10*i+:10] = row ^ ($urandom & 1);
        if (i<8 && cycle%3 != 0) begin
          ways[3*i+:3] = i;
          rows[10*i+:10] = row;
          valid[i] = cycle[i];
          dirHit[i] = i[0];
          blockRefill[i] = !i[0];
        end
      end
      #2;
      if (!reset && (early !== fast || done !== response))
        $fatal(1, "refill timing at cycle %d", cycle);
      if (done) begin
        checks++;
        if (replay) stalls++;
        if (occupied !== ~upstream.freeWayMask_s3 || retry !== replay ||
            (!retry && chosen !== (8'b1 << pick)))
          $fatal(1, "cycle %d mask %h/%h retry %b/%b way %h/%d", cycle,
                 ~upstream.freeWayMask_s3, occupied, replay, retry, chosen, pick);
      end
      clock=1; #2; clock=0; #1;
    end
    if (checks < 4000 || stalls < 10) $fatal(1, "insufficient coverage");
    $display("PASS %0d refill responses, %0d retries", checks, stalls);
    $finish;
  end
endmodule
