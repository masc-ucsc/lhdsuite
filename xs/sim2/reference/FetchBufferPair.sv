module FetchBufferPair;
  bit clock, reset, flush, accept, accepted;
  bit [31:0] serial;
  bit [6:0] tag;
  bit [2:0] offset;
  bit [6:0] enq;
  bit [5:0] size, prior;
  bit [35:0] mask;
  wire ready, empty, refReady, refEmpty;
  wire [7:0] valid, refValid;
  wire [399:0] pcs, refPCs;
  wire [255:0] ops, refOps;
  wire [55:0] tags, refTags;
  PyFetchBuffer port(.*);
  IBuffer reference(.clock, .reset, .io_flush(flush),
    .io_fromBackend_decodeCanAccept(accept), .io_in_ready(refReady),
    .io_in_bits_prevIBufEnqPtr_value(enq % 48), .io_in_bits_prevIBufEnqPtr_flag(enq >= 48),
    .io_in_valid(|size), .io_in_bits_prevInstrCount(prior),
    .io_in_bits_valid(mask), .io_in_bits_enqEnable(mask),
    `include "fetchbuffer_pins.svh"
    .io_empty(refEmpty));
  int delivered, stops, clears, partial;
  initial begin
    reset = 1;
    repeat (4) begin #2; clock = 1; #2; clock = 0; end
    reset = 0;
    for (int n = 0; n < 32768; n++) begin
      #1;
      flush = $urandom_range(99) == 0;
      accept = $urandom_range(4) != 0;
      prior = !ready && !flush ? size : $urandom_range(15);
      mask = ((36'b1 << size) - 1) << offset;
      #2;
      if ({valid, ready, empty} !== {refValid, refReady, refEmpty})
        $fatal(1, "cycle %d valid %h/%h ready %b/%b empty %b/%b", n,valid,refValid,ready,refReady,empty,refEmpty);
      for (int i = 0; i < 8; i++)
        if (valid[i] && {pcs[50*i+:50], ops[32*i+:32], tags[7*i+:7]} !==
                        {refPCs[50*i+:50], refOps[32*i+:32], refTags[7*i+:7]})
          $fatal(1, "cycle %d lane %d pc %h/%h tag %h/%h", n,i,pcs[50*i+:50],refPCs[50*i+:50],tags[7*i+:7],refTags[7*i+:7]);
      delivered += accept && !flush ? $countones(valid) : 0;
      stops += !ready;
      clears += flush;
      partial += !accept && valid != 0 && valid != 255;
      accepted = refReady;
      clock = 1;
      #2; clock = 0;
      if (flush || accepted) begin
        enq = flush ? 0 : (enq + size) % 96;
        offset = flush ? 0 : (offset + size) % 4;
        serial += 36;
        tag++;
        size = prior;
      end
    end
    if (!stops || !partial || !delivered || !clears) $fatal(1, "IBuffer coverage");
    $display("PASS FetchBuffer 32768 cycles, %d instructions, %d stalls, %d flushes", delivered, stops, clears);
    $finish;
  end
endmodule
