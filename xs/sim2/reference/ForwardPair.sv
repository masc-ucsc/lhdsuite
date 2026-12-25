// Compare the S3 bytes of a 16-byte load. Store-buffer writes enter
// in order and the optional SQ bytes take precedence over both.
module ForwardPair;
  bit clock, reset, push, drain, valid, hit, meta;
  bit [3:0] offset;
  bit [1:0] lane;
  bit [15:0] requested, fault, mask, newest, effective;
  bit [127:0] store, buffered, sq, cache;
  wire [127:0] data, expected;
  wire [1:0] issued, scalarReady;
  wire [3:0] first;
  wire ready, full, partial, bad;
  PyForward port(.*);
  `include "forward_pins.svh"

  task automatic step;
    #1; clock=1; #1; clock=0; #1;
  endtask
  int completeCount, partialCount, misses, faults, mixed;
  initial begin
    reset=1;
    repeat (3) step();
    reset=0;
    for (int t=0; t<32768; t++) begin
      bit [15:0] need, supplied, failed;
      bit [1:0] halves;
      bit [3:0] firstBad;
      int stalls;
      lane=t[5:4];
      offset=t[3:0];
      cache={$urandom,$urandom,$urandom,$urandom};
      sq={$urandom,$urandom,$urandom,$urandom};
      newest=t[6] ? $urandom : 0;
      requested=($urandom | 1) & (16'hffff >> offset);
      need=requested<<offset;
      halves={|need[15:8],|need[7:0]};
      fault=t%7==1 ? $urandom : 0;
      failed=fault & requested;
      for (int i=15; i>=0; i--) if (failed[i]) firstBad=i;
      effective=0;
      push=1;
      repeat(2) begin
        mask=t[8:7]==0 ? 16'hffff : t[8:7]==1 ? 0 : $urandom;
        store={$urandom,$urandom,$urandom,$urandom};
        for (int i=0; i<16; i++)
          if (mask[i]) buffered[i*8+:8]=store[i*8+:8];
        effective|=mask;
        step();
      end
      push=0;
      valid=1;
      step();
      if (issued || ready) $fatal(1,"early response %d",t);
      meta=1;
      step();
      // A rejected S2 retries through launch and S1 before the next S2.
      stalls=3*(t%4);
      hit=0;
      repeat (stalls) begin
        if (ready) $fatal(1,"consumed blocked response %d",t);
        step();
        misses++;
      end
      meta=0;
      hit=1;
      drain=1;
      #1;
      supplied=(newest|effective)&need;
      if (issued!==halves || scalarReady!==~halves || ready)
        $fatal(1,"port ownership %d got %b scalar %b expected %b",t,issued,scalarReady,halves);
      if (full!==(supplied==need) || partial!==(supplied!=0 && supplied!=need))
        $fatal(1,"coverage %d need %h supplied %h full %b partial %b",t,need,supplied,full,partial);
      completeCount+=full;
      partialCount+=partial;
      mixed+=|(newest&effective&need);
      step();
      if (!ready || bad!==(failed!=0) || (bad && first!==firstBad))
        $fatal(1,"S3 status %d ready %b bad %b byte %d fail mask %h",t,ready,bad,first,failed);
      faults+=bad;
      for (int i=0; i<16; i++)
        if (requested[i] && data[i*8+:8]!==expected[i*8+:8])
          $fatal(1,"case %d byte %d need %h SQ %h SB %h got %h expected %h",t,i,need,newest,effective,data,expected);
      // Hold the matching owner through the edge that consumes S3.
      step();
      valid=0;
      drain=0;
      step();
      if (ready) $fatal(1,"stale S3 response");
    end
    if (!completeCount || !partialCount || !mixed || !faults || !misses)
      $fatal(1,"missing forwarding coverage");
    $display("PASS 32768 forwarding cases, %0d full, %0d partial, %0d overlapping, %0d faults, %0d blocked cycles",
      completeCount,partialCount,mixed,faults,misses);
    $finish;
  end
endmodule
