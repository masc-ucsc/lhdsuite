// DefaultConfig integer RAT. One snapshot is taken and read per epoch.
// Sweep the read ports after each recovery, before the next rename.
module RenamePair;
  bit clock, reset, redirect, useSaved, enq, deq;
  bit [1:0] sel;
  bit [3:0] flush;
  bit [4:0] addr[16], arch_addr[8], spec_addr[8];
  bit [7:0] arch_data[8], spec_data[8];
  bit [15:0] hold;
  bit [7:0] arch_enable, spec_enable;
  wire [127:0] result, expectRead;
  wire [63:0] old, expectOld;
  wire [7:0] free, expectFree;
  `include "rename_pins.svh"
  integer phase;
  initial begin
    for (int i=0; i<16384; i++) begin
      reset=i<4;
      phase=i%32;
      enq=phase==8;
      redirect=phase==17;
      useSaved=redirect && i[5];
      deq=phase==26;
      sel=i[6:5];
      hold=phase<4 || (phase>=20 && phase<22) ? 0 : $urandom;
      arch_enable=reset ? 0 : $urandom;
      spec_enable=reset || (phase>=18 && phase<=22) ? 0 : $urandom;
      for (int j=0; j<16; j++)
        addr[j]=(phase>=20 && phase<22) ? (phase-20)*16+j : $urandom;
      for (int j=0; j<8; j++) begin
        arch_addr[j]=1+$urandom%31;
        spec_addr[j]=1+$urandom%31;
        arch_data[j]=$urandom%224;
        spec_data[j]=$urandom%224;
      end
      if (phase==12) begin
        arch_enable=255;
        spec_enable=255;
        for (int j=0; j<8; j++) begin
          arch_addr[j]=7;
          spec_addr[j]=7;
        end
        addr[0]=7;
        hold[0]=0;
      end
      #2; clock=1; #2; clock=0; #1;
      if (!reset && (result!==expectRead || old!==expectOld || free!==expectFree))
        $fatal(1,"cycle %d reads %h/%h old %h/%h free %h/%h",i,
               expectRead,result,expectOld,old,expectFree,free);
    end
    $display("PASS 16384 rename cycles, 512 redirects including 256 snapshot recoveries");
    $finish;
  end
endmodule
