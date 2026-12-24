// Drive the DefaultConfig Directory and the S1-S3 path of a complete
// Pyrope slice. Supply tag and metadata writes for all 8192 lines.
// Only issue opposite data banks on consecutive accepted S1 requests.
module L2SlicePair;
  bit clock, reset, request, writeLine;
  bit [9:0] row;
  bit [29:0] tag;
  bit [7:0] wayOH;
  wire ready, done, found, error, accepted, hit, miss, bankBusy;
  wire [9:0] resultSet;
  wire [29:0] resultTag;
  wire [2:0] resultWay;
  wire [57:0] key={16'b0,tag,row,2'b10};
  wire [57:0] responseKey;
  wire [511:0] data;
  wire grant, corrupt;
  // Construct an uncontended S5 GrantData from each S3 directory hit.
  // In the full Chisel slice MainPipe and DataStorage supply this task.
  bit [57:0] s4, s5;
  bit valid4, valid5, second, acknowledge;
  bit [7:0] ackSink;
  bit [255:0] firstBeat;
  wire [255:0] beatData;
  wire [7:0] sink, sourceId;
  wire beatValid, denied, bad;
  function automatic bit [511:0] payload(input bit [57:0] address);
    return {{4{6'h3f,~address}},{4{6'b0,address}}};
  endfunction
  `include "lookup_pins.svh"
  `include "grant_pins.svh"
  PyL2Slice translated(
    .clock, .reset, .ack(2'b11), .allow(1'b0), .clients(2'b01),
    .hint(1'b0), .host('0), .load(1'b0), .offset('0), .word('0),
    .\probe.valid (1'b0), .\probe.key ('0),
    .\request.valid (request), .\request.key (key),
    .\store.valid (writeLine), .\store.key (key),
    .\store.bits (payload(key)), .\store.corrupt (1'b0),
    .accepted, .hit, .miss, .bankBusy,
    .\response.valid (grant), .\response.key (responseKey),
    .\response.bits (data), .\response.corrupt (corrupt)
  );

  function automatic bit [29:0] lineTag(input bit [12:0] index);
    return 30'h20000000 | (index*17);
  endfunction
  int cycle, hits, misses, blocked, grants;
  bit [57:0] s2, s3;
  bit valid2, valid3;
  bit [8191:0] returned;
  always @(posedge clock) begin
    valid2<=request && ready;
    valid3<=valid2;
    valid4<=done && found;
    valid5<=valid4;
    s2<=key;
    s3<=s2;
    s4<=s3;
    s5<=s4;
    acknowledge<=beatValid && second;
    ackSink<=sink;
    if (beatValid && !second) firstBeat<=beatData;
    if (beatValid) second<=!second;
  end
  task automatic tick;
    #2;
    if (!reset) begin
      if (accepted!==(ready && request) || bankBusy!==(request && !ready))
        $fatal(1,"cycle %d set %d ready %b accepted %b busy %b",cycle,row,ready,accepted,bankBusy);
      if (request && !ready) blocked++;
      if (done!==valid3 || (hit || miss)!==done || (done && (hit!==found || miss===found)))
        $fatal(1,"cycle %d key %h valid %b/%b hit %b/%b miss %b",cycle,s3,done,valid3,found,hit,miss);
      if (done) begin
        if (resultSet!==s3[11:2] || found!==s3[41])
          $fatal(1,"cycle %d unexpected result for key %h",cycle,s3);
        if (found) begin
          hits++;
          if (error || resultTag!==s3[41:12] || lineTag({resultWay,resultSet})!==resultTag)
            $fatal(1,"cycle %d tag %h way %d error %b",cycle,resultTag,resultWay,error);
        end else misses++;
      end
      if ((second && !beatValid) || grant!==(beatValid && second) || (beatValid && (bad || denied)))
        $fatal(1,"cycle %d grant %b D valid %b second %b",cycle,grant,beatValid,second);
      if (grant) begin
        bit [12:0] index;
        index=(responseKey[41:12]-30'h20000000)/17;
        if (corrupt || data!==payload(responseKey) ||
            data!=={beatData,firstBeat} || sourceId!==responseKey[9:2] || returned[index] ||
            responseKey!=={16'b0,lineTag(index),index[9:0],2'b10})
          $fatal(1,"bad or duplicate grant at cycle %d key %h",cycle,responseKey);
        returned[index]=1;
        grants++;
      end
    end
    clock=1; #2; clock=0; #1;
    cycle++;
  endtask
  initial begin
    reset=1;
    repeat(4) tick();
    reset=0;
    repeat(1100) tick();
    writeLine=1;
    for (int i=0; i<8192; i++) begin
      row=i[9:0];
      tag=lineTag(i);
      wayOH=1<<i[12:10];
      tick();
    end
    writeLine=0;
    repeat(8) tick();
    for (int i=0; i<8192; i+=2) begin
      request=1;
      for (int j=0; j<3; j++) begin
        // S3 of the first acquire updates replacement state. The
        // third request targets its bank and must stall in both.
        row=(i+j)%1024;
        tag=lineTag((i+j)%8192);
        tick();
      end
      request=0;
      repeat(2) tick();
    end
    repeat(32) tick();
    // Leave the outer port backpressured for independent tag misses.
    request=1;
    for (int j=0; j<16; j++) begin
      row=j;
      tag=j;
      tick();
    end
    request=0;
    repeat(4) tick();
    if (hits!=8192 || misses!=16 || blocked!=4096 || grants!=8192 || !(&returned))
      $fatal(1,"hits %d misses %d blocked %d grants %d",hits,misses,blocked,grants);
    $display("PASS 8192 L2 hits, 16 misses, 4096 bank stalls, 8192 slice grants");
    $finish;
  end
endmodule
