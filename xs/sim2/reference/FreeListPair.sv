// DefaultConfig integer free list. Return only previously allocated tags.
module FreeListPair;
  bit clock, reset, redirect, allocate, commit, walk, useSaved, enq, deq;
  bit [1:0] sel;
  bit [3:0] flush;
  bit [7:0] archAlloc, request, walkReq, returned;
  bit [63:0] tags;
  wire canAllocate, expectReady;
  wire [7:0] available;
  wire [63:0] candidate, expectTags;
  `include "freelist_pins.svh"

  bit [7:0] pending[$];
  bit [223:0] live;
  int phase, blocked, checked, redirects, releases;
  bit recovery;
  initial begin
    for (int i=0; i<24576; i++) begin
      recovery=i>=16384;
      phase=recovery ? i%32 : i%256;
      reset=phase<4;
      enq=recovery && phase==8;
      redirect=recovery && phase==17;
      useSaved=redirect && i[5];
      walk=recovery && phase==19;
      walkReq=walk ? $urandom : 0;
      deq=recovery && phase==26;
      allocate=!reset && (walk || !recovery || phase<17 || phase>19);
      request=reset || walk ? 0 : (!recovery && phase<36 ? 255 : $urandom);
      returned=0;
      tags=0;
      if (reset) begin
        pending.delete();
        live=0;
      end
      if (!recovery && phase>=36) begin
        for (int j=0; j<8; j++) begin
          if (pending.size()>0 && $urandom_range(1)) begin
            returned[j]=1;
            tags[j*8+:8]=pending.pop_front();
            live[tags[j*8+:8]]=0;
            releases++;
          end
        end
      end
      // Model simultaneous register retirement and return.
      archAlloc=returned;
      commit=|returned;
      #2;
      if (!reset) begin
        checked++;
        if (redirect) redirects++;
        if (!canAllocate) blocked++;
        if (available!==upstream.freeRegCntReg || canAllocate!==expectReady || candidate!==expectTags)
          $fatal(1,"cycle %d free %d/%d ready %b/%b tags %h/%h",i,
                 upstream.freeRegCntReg,available,expectReady,canAllocate,expectTags,candidate);
        if (!recovery && canAllocate) begin
          for (int j=0; j<8; j++) begin
            if (request[j]) begin
              if (candidate[j*8+:8]==0 || live[candidate[j*8+:8]])
                $fatal(1,"cycle %d duplicate or zero tag %d",i,candidate[j*8+:8]);
              live[candidate[j*8+:8]]=1;
              pending.push_back(candidate[j*8+:8]);
            end
          end
        end
      end
      clock=1; #2; clock=0; #1;
    end
    if (!blocked || !releases || redirects!=256) $fatal(1,"incomplete stimulus");
    $display("PASS %0d free list cycles, %0d blocked, %0d returned tags, %0d redirects",
             checked,blocked,releases,redirects);
    $finish;
  end
endmodule
