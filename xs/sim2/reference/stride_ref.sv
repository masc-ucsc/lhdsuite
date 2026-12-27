module Ref(input clock, reset, enable, confidence, valid,
           input [1:0] degree, input [24:0] pc, input [49:0] address,
           output ready, output [57:0] l1, output [56:0] l2);
  wire rn, rf, rh;
  wire [39:0] nr, fr;
  wire [15:0] nm, fm;
  StrideMetaArray stock(
    .clock(clock), .reset(reset), .io_enable(enable), .io_fdbkDegree(degree),
    .io_confidence(confidence), .io_train_req_valid(valid),
    .io_train_req_ready(ready), .io_train_req_bits_pc({25'b0,pc}),
    .io_train_req_bits_vaddr(address),
    .io_l1_prefetch_req_valid(rn), .io_l1_prefetch_req_bits_confidence(rh),
    .io_l1_prefetch_req_bits_region(nr), .io_l1_prefetch_req_bits_bit_vec(nm),
    .io_l2_prefetch_req_valid(rf), .io_l2_prefetch_req_bits_region(fr),
    .io_l2_prefetch_req_bits_bit_vec(fm));
  assign l1 = rn ? {rn,rh,nr,nm} : 58'b0;
  assign l2 = rf ? {rf,fr,fm} : 57'b0;
endmodule
