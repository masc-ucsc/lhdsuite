module LFSTPair;
  bit clock, reset, clear, redirect, disabled, noSpec, waitStore;
  bit [7:0] valid, store, recover;
  bit [47:0] ids;
  bit [63:0] sq;
  bit [1:0] issue, hit;
  bit [15:0] issued;
  bit [11:0] labels;
  wire [7:0] shouldWait, strict, refWait, refStrict;
  wire [63:0] target, refTarget;
  PyLFST port(.*);
  `include "lfst_pins.svh"
  int redirects, waits, stricts;
  bit [7:0] tailPtr;
  bit [5:0] owner[256];
  initial begin
    for (int t=0; t<32768; t++) begin
      reset=t<4;
      redirect=t%57==56;
      recover=tailPtr-($urandom%12);
      disabled=t%31==0;
      noSpec=t%29==0;
      waitStore=t%3==0;
      valid=redirect ? 0 : $urandom;
      store=$urandom;
      hit=$urandom;
      issue=$urandom;
      for (int j=0; j<2; j++) begin
        issued[8*j+:8]=tailPtr-1-($urandom%12);
        labels[6*j+:6]=owner[issued[8*j+:8]];
      end
      for (int i=0; i<8; i++) begin
        sq[8*i+:8]=tailPtr;
        ids[6*i+:6]=t%3==0 ? (t/3)%64 : $urandom;
        if (store[i] && valid[i]) begin
          owner[tailPtr]=ids[6*i+:6];
          tailPtr++;
        end
      end
      #2;
      if (!reset) begin
        waits+=$countones(shouldWait);
        stricts+=$countones(strict);
        if ({shouldWait,strict,target} !== {refWait,refStrict,refTarget})
          $fatal(1,"cycle %0d wait %h/%h strict %h/%h target %h/%h",t,shouldWait,refWait,strict,refStrict,target,refTarget);
      end
      if (redirect) begin
        redirects++;
        tailPtr=recover;
      end
      clock=1; #2; clock=0; #1;
    end
    if (!stricts || !waits || !redirects) $fatal(1,"missing LFST coverage");
    $display("PASS 32764 LFST cycles, %0d redirects, %0d waits, %0d strict",redirects,waits,stricts);
    $finish;
  end
endmodule
