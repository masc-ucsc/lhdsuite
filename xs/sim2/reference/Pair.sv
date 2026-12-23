// Compare both designs at the same edge. Invalid prediction payloads are don't-care.
module Pair;
  reg clock=0, reset=1;
  reg [35:0] eligible=0, enq=0;
  reg lookup=0, consume=0, fast=0, resolve=0, taken=0;
  reg [63:0] start=0, trainPc=0, dest=0;
  reg [4:0] pos=0;
  reg [3:0] attr=0;
  wire [35:0] oldest, selected;
  wire hit, predicted;
  wire [63:0] target, address;
  wire [4:0] position, offset;
  wire [3:0] attribute, kind;
  ComponentReference reference(.predAttr(attribute), .*);
  AgeDetector age(.clock, .reset, .eligible, .enq, .oldest(selected));
  MicroBtb btb(.clock, .reset, .lookup, .consume, .start,
    .\fast.valid (fast), .\fast.start (trainPc), .\fast.target (dest),
    .\fast.position (pos), .\fast.attr (attr), .\fast.taken (taken),
    .\resolve.valid (resolve), .\resolve.start (trainPc), .\resolve.target (dest),
    .\resolve.position (pos), .\resolve.attr (attr), .\resolve.taken (taken),
    .hit(predicted), .target(address), .position(offset), .attr(kind));
  reg [31:0] rnd=123;
  integer i, a, b, hits=0;
  task step;
    begin #3 clock=1; #3 clock=0; #1; end
  endtask
  initial begin
    step;
    reset=0;
    for (i=0; i<8192; i=i+1) begin
      rnd=rnd*1664525+1013904223;
      a=rnd[15:8]%18;
      b=(a+1+rnd[7:0]%17)%18;
      enq[17:0]=rnd[22] ? 18'b1<<a : 0;
      enq[35:18]=rnd[23] ? 18'b1<<b : 0;
      eligible={rnd[11:8],rnd};
      lookup=i==0 || rnd[0] || rnd[31];
      consume=i!=0 && lookup;
      fast=rnd[7];
      resolve=rnd[6];
      taken=rnd[5] || rnd[3];
      // More PCs than ways, with consistent targets and occasional conflicts.
      start=64'h80000000+2*rnd[29:24];
      trainPc=64'h80000000+2*rnd[18:13];
      dest=trainPc+32+2*(rnd[12:10]==0);
      pos=rnd[18:14];
      attr={rnd[17:16],2'b01};
      step;
      if ((^oldest)===1'bx || oldest!==selected)
        $fatal(1,"cycle %0d age %h vs %h",i,oldest,selected);
      if (hit===1'bx || hit!==predicted)
        $fatal(1,"cycle %0d micro BTB hit %b vs %b",i,hit,predicted);
      if (hit) begin
        hits=hits+1;
        if ((^{target,position,attribute})===1'bx ||
            {target,position,attribute}!=={address,offset,kind})
          $fatal(1,"cycle %0d prediction %h/%h/%h vs %h/%h/%h",
                 i,target,position,attribute,address,offset,kind);
      end
    end
    if (hits==0) $fatal(1,"no predictions");
    $display("PASS 8192 cycles, %0d prediction hits",hits);
    $finish;
  end
endmodule
