// Adversarial training, region wrap, confidence, repeated PCs and PLRU eviction.
module StrideCheck;
  bit clock, reset, enable, valid, confidence;
  bit [1:0] degree;
  bit [24:0] pc;
  bit [49:0] address;
  wire ready, near, far, high, rr, rn, rf, rh;
  wire [39:0] nearRegion, farRegion, nr, fr;
  wire [15:0] nearMask, farMask, nm, fm;
  Stride dut(.*);
  StrideMetaArray stock(
    .clock, .reset, .io_enable(enable), .io_fdbkDegree(degree),
    .io_confidence(confidence), .io_train_req_valid(valid),
    .io_train_req_ready(rr), .io_train_req_bits_pc({25'b0,pc}),
    .io_train_req_bits_vaddr(address),
    .io_l1_prefetch_req_valid(rn), .io_l1_prefetch_req_bits_confidence(rh),
    .io_l1_prefetch_req_bits_region(nr), .io_l1_prefetch_req_bits_bit_vec(nm),
    .io_l2_prefetch_req_valid(rf), .io_l2_prefetch_req_bits_region(fr),
    .io_l2_prefetch_req_bits_bit_vec(fm));
  int nearCount, farCount;
  bit [49:0] pos[32];
  int id;
  initial begin
    for (int i=0; i<50000; i++) begin
      reset = i%8191 == 0;
      confidence = $urandom;
      degree = $urandom;
      enable = ($urandom % 8) != 0;
      valid = ($urandom % 4) != 0;
      id = i%1024 < 512 ? $urandom%4 : $urandom%32;
      pc = (id * 25'h14243) & 25'h1ffffff;
      if (i%17 == 0) pos[id] += $urandom_range(127,0);
      else if (i%31 == 0) pos[id] = $urandom;
      else if (id%2 == 0) pos[id] += 128 + id*8;
      else pos[id] -= 256 + id*16;
      address = pos[id];
      #1;
      if (!reset && ready !== rr) $fatal(1, "edge %0d ready", i);
      #1 clock = 1;
      #1 clock = 0;
      if ({near,far} !== {rn,rf}) $fatal(1,"edge %0d valid got %b%b expected %b%b",i,near,far,rn,rf);
      if (rn && {high,nearRegion,nearMask} !== {rh,nr,nm}) $fatal(1,"edge %0d L1",i);
      if (rf && {farRegion,farMask} !== {fr,fm}) $fatal(1,"edge %0d L2",i);
      nearCount += rn;
      farCount += rf;
    end
    if (nearCount < 1000 || farCount < 1000) $fatal(1, "insufficient requests");
    $display("PASS 50000 edges L1 %0d L2 %0d",nearCount,farCount);
    $finish;
  end
endmodule
