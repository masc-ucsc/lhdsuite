module CompressUnitPair;
  bit [7:0] valid, actual, simple, solo;
  bit forceSingle, fault;
  wire [7:0] heads, tails, refHeads, refTails;
  wire [63:0] former, latter, refFormer, refLatter;
  wire [15:0] kinds, refKinds;
  PyCompressUnit port(.*);
  CompressUnit reference(
    `include "compress_pins.svh"
    .io_forceNoCompress(forceSingle));

  int entries, paired;
  initial begin
    for (int n = 0; n < 131072; n++) begin
      valid = n[16] ? $urandom : n[15:8];
      simple = n[16] ? $urandom : n[7:0];
      actual = valid & (n[16] && n[1] ? $urandom : 255);
      solo = n[16] && n[2] ? $urandom : 0;
      fault = n[0];
      forceSingle = n[16] && n[5:3] == 0;
      #1;
      if ({heads,tails,former,latter,kinds} !== {refHeads,refTails,refFormer,refLatter,refKinds})
        $fatal(1, "case %d v=%h a=%h simple=%h solo=%h heads=%h/%h tails=%h/%h former=%h/%h latter=%h/%h kind=%h/%h",
          n,valid,actual,simple,solo,heads,refHeads,tails,refTails,former,refFormer,latter,refLatter,kinds,refKinds);
      entries += $countones(heads);
      for (int i = 0; i < 8; i++)
        paired += heads[i] && kinds[2*i+:2] != 0;
    end
    $display("PASS CompressUnit 131072 groups, %d entries, %d pairs",entries,paired);
    $finish;
  end
endmodule
