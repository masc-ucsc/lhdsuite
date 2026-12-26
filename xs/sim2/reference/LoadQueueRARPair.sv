// One ROB slot per load, including ROB wrap. Hold the oldest writeback
// while filling the queue, then advance it and retry blocked queries.
module LoadQueueRARPair;
  bit clock, reset, drop;
  bit [47:0] dropped, addr[3];
  bit [7:0] head, slot[3];
  bit [8:0] oldest;
  bit [6:0] age[3];
  bit [2:0] lap, query, previous, accepted, observed;
  wire upFull, full;
  wire [2:0] ready, space, valid, nuke, replay;
  `include "rar_pins.svh"

  int cycles, requests, stalls, violations, aliases, roundId;
  task automatic cycle(input bit [2:0] lanes, input int first);
    query=lanes;
    for (int j=0; j<3; j++) begin
      age[j]=first+j;
      slot[j]=(head+age[j])%160;
      lap[j]=head+age[j]>=160;
    end
    #1;
    if (!reset) begin
      if (upFull!==full) $fatal(1,"RAR replay threshold at cycle %0d, port %b upstream %b",cycles,full,upFull);
      if (space!==ready || previous!==valid || nuke!==(valid & replay))
        $fatal(1,"round %0d t=%0d oldest %0d first %0d query %b ready %b/%b valid %b/%b nuke %b/%b",
          roundId,cycles,oldest,first,lanes,space,ready,previous,valid,nuke,valid & replay);
      cycles++;
      requests+=$countones(query);
      stalls+=$countones(query & ~space);
      violations+=$countones(nuke);
    end
    accepted=space;
    observed=nuke;
    previous=query;
    clock=1; #1; clock=0; #1;
  endtask

  initial begin
    reset=1;
    repeat(4) cycle(0,0);
    // Keep the last reset-cycle release for a load issued on the next edge.
    dropped=48'hff9fffffffff;
    drop=1;
    cycle(0,0);
    reset=0;
    drop=0;
    oldest=1;
    addr[2]=dropped;
    cycle(4,5);
    oldest=6;
    addr[0]=48'hfffff3ffffc0;
    cycle(1,2);
    cycle(0,0);
    if (observed!=1) $fatal(1,"lost release at reset exit");
    oldest=7;
    repeat(4) cycle(0,0);
    for (roundId=0; roundId<256; roundId++) begin
      bit [47:0] base;
      bit [2:0] retry;
      base={$urandom,$urandom} & 48'hfffffffffc00;
      head=$urandom_range(159);
      oldest=0;
      dropped=base;
      // The first load can see a release during enqueue or on the
      // preceding cycle. Later releases reach the CAM after two edges.
      drop=roundId%4==0;
      cycle(0,0);
      drop=roundId%4==1;
      addr[0]=base;
      cycle(1,1);
      drop=roundId%4>=2;
      cycle(0,0);
      drop=0;
      cycle(0,0);
      // Bits 17 and 28 cancel in the high hash and bypass the low hash.
      addr[0]=(base+63) ^ 48'h10020000;
      cycle(1,0);
      cycle(0,0);
      if (observed!=1) $fatal(1,"missing folded line alias at round %0d",roundId);
      aliases++;
      oldest=2;
      repeat(4) cycle(0,0);
      // Hold slot 2. Issue all 96 younger loads out of order.
      for (int i=95; i>=2; i-=3) begin
        drop=$urandom_range(1);
        dropped=base+64*$urandom_range(15);
        for (int j=0; j<3; j++) addr[j]=base+$urandom_range(1023);
        cycle(7,i+1);
      end
      drop=0;
      cycle(7,99);
      retry=~accepted;
      if (retry!=7) $fatal(1,"queue failed to fill");
      cycle(1,2);
      oldest=98;
      repeat(4) begin
        cycle(retry,99);
        retry&=~accepted;
      end
      if (retry) $fatal(1,"queue failed to recover");
      cycle(1,98);
      oldest=102;
      repeat(5) cycle(0,0);
    end
    if (!violations || !stalls) $fatal(1,"incomplete RAR coverage");
    $display("PASS %0d RAR cycles, %0d queries, %0d stalled, %0d replay responses, %0d directed aliases",
      cycles,requests,stalls,violations,aliases);
    $finish;
  end
endmodule

