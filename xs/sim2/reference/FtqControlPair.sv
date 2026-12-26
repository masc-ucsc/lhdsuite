// Exercise the stock FTQ with one prediction per block, variable fetch
// bandwidth, repeated and batched commits, and both override stages.
module FtqControlPair;
  bit s2, s3, accepted;
  bit [6:0] allocated;
  bit [63:0] start, pc2, pc3;
  bit [4:0] position;
  bit pfReady, confirm;
  wire [6:0] pfTag, refTag;
  wire [63:0] pfPC, pfNext;
  wire [49:0] refPC, refNext;
  wire [3:0] pairing, refPair;
  wire [1:0] crosses, refCross;
  wire pfValid, refPF;
  int pairs, singles, kinds;
  bit clock, reset, reserve, ready, two, override2, override3, retired;
  bit [6:0] at2, at3, last;
  wire [6:0] head, next, tag, bpu, fetch;
  wire canPredict, valid, space, commit, refValid, refSpace, refCommit;
  PyFtqControl port(.*, .hold(1'b0), .flush(1'b0), .restart(7'd0));
  Ftq reference(.clock, .reset,
    .io_fromBpu_meta_valid(s3), .io_fromBpu_prediction_valid(reserve || override2 || override3), .io_fromBpu_prediction_ready(refSpace),
    .io_fromBpu_prediction_bits_blocks_0_bits_startPc_addr(start[50:1]),
    .io_fromBpu_prediction_bits_blocks_0_bits_endPosition(position),
    .io_fromBpu_prediction_bits_s2Override(override2),
    .io_fromBpu_prediction_bits_s3Override(override3),
    .io_fromBpu_s2FtqPtr_value(at2[5:0]), .io_fromBpu_s2FtqPtr_flag(at2[6]),
    .io_fromBpu_s3FtqPtr_value(at3[5:0]), .io_fromBpu_s3FtqPtr_flag(at3[6]),
    .io_toBpu_bpuPtr_flag(bpu[6]), .io_toBpu_bpuPtr_value(bpu[5:0]),
    .io_toBpu_train_ready(1'b1), .io_toBpu_commit_valid(refCommit),
    .io_toICache_toPrefetch_ready(pfReady),
    .io_toICache_toPrefetch_valid(refPF),
    .io_toICache_toPrefetch_bits_req_0_ftqIdx_flag(refTag[6]),
    .io_toICache_toPrefetch_bits_req_0_ftqIdx_value(refTag[5:0]),
    .io_toICache_toPrefetch_bits_req_0_startVAddr_addr(refPC),
    .io_toICache_toPrefetch_bits_req_1_startVAddr_addr(refNext),
    .io_toICache_toPrefetch_bits_req_0_isCrossLine(refCross[0]),
    .io_toICache_toPrefetch_bits_req_1_isCrossLine(refCross[1]),
    .io_toICache_toPrefetch_bits_twoPrefetchCase_value(refPair), .io_toICache_toMainPipe_ready(ready),
    .io_toICache_toMainPipe_valid(refValid),
    .io_toICache_toMainPipe_bits_req_0_ftqIdx_value(fetch[5:0]),
    .io_toICache_toMainPipe_bits_req_0_ftqIdx_flag(fetch[6]),
    .io_fromICache_fromMainPipe_realTwoFetchValid(two),
    .io_fromBackend_commit_valid(retired), .io_fromBackend_commit_bits_flag(last[6]),
    .io_fromBackend_commit_bits_value(last[5:0]));
  int overrides, stops, chunks, commits;
  bit [6:0] depth, outstanding, backlog;
  initial begin
    reset = 1;
    repeat (4) begin #2; clock = 1; #2; clock = 0; end
    reset = 0;
    last = 127;
    for (int n = 0; n < 32768; n++) begin
      #1;
      depth = next - tag;
      backlog = tag - last - 1;
      outstanding = next - last - 1;
      reserve = $urandom_range(3) != 0;
      pfReady = n[4:2] >= 2;
      confirm = s3;
      ready = n[8:6] != 0 && $urandom_range(3) != 0;
      two = ready && depth >= 2 && $urandom_range(1);
      override2 = s2 && outstanding >= 2 && $urandom_range(12) == 0;
      override3 = !override2 && s3 && outstanding >= 3 && $urandom_range(12) == 0;
      if (override2 || override3) reserve = 0;
      start = override3 ? pc3 : override2 ? pc2 : 64'h80000000 + {n[7], 9'b0} + 32 * ((n ^ (n >> 2)) % 6);
      position = n[3] ? 31 : 12;
      retired = n[8:6] != 5 && backlog >= 5 && $urandom_range(2) != 0;
      if (retired) last = last + $urandom_range(3);
      #2;
      if (!canPredict || {next,tag,valid,space,commit} !== {bpu,fetch,refValid,refSpace,refCommit})
        $fatal(1, "cycle %d BPU %d/%d fetch %d/%d valid %b/%b space %b/%b commit %b/%b",
               n,next,bpu,tag,fetch,valid,refValid,space,refSpace,commit,refCommit);
      if ({pfValid,pfTag} !== {refPF,refTag} ||
          (refPF && {pairing,pfPC[50:1],crosses[0]} !== {refPair,refPC,refCross[0]}) ||
          (refPF && refPair != 0 && {pfNext[50:1],crosses[1]} !== {refNext,refCross[1]}))
        $fatal(1, "cycle %d valid %d/%d tag %d/%d pair %d/%d pc %h/%h cross %b/%b",
               n,pfValid,refPF,pfTag,refTag,pairing,refPair,pfPC[50:1],refPC,crosses,refCross);
      if (refPF && pfReady) begin
        pairs += pairing != 0;
        singles += pairing == 0;
        kinds |= pairing;
      end
      overrides += override2 || override3;
      stops += !space;
      commits += commit;
      chunks += two && valid;
      accepted = reserve && space;
      allocated = next;
      clock = 1;
      #2; clock = 0;
      pc3 = pc2;
      pc2 = start;
      s3 = s2 && !override3;
      at3 = at2;
      s2 = accepted;
      at2 = allocated;
    end
    $display("FTQ prefetch %d pairs %d singles, cases %h",pairs,singles,kinds);
    if (kinds != 15 || !pairs || !singles || !stops || !chunks || !overrides || !commits) $fatal(1, "FTQ coverage");
    $display("PASS FtqControl 32768 cycles, %d overrides, %d stalls, %d commits", overrides, stops, commits);
    $finish;
  end
endmodule
