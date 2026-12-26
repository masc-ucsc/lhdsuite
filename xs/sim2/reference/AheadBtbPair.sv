// Isolate one tag per row. Compare settled lookups after each fast update.
// Keep writes and lookups apart so this does not test SRAM contention.
module AheadBtbPair;
  bit clock, reset, lookup, train, taken;
  bit [63:0] pc, target, previous;
  bit [4:0] position, history;
  wire [7:0] index = previous[7:0] ^ {4'b0, history[3:0]};
  wire hit, direction;
  wire [136:0] snapshot;
  wire [4:0] pos;
  wire [63:0] dest;
  wire [3:0] valid, predicted;
  wire [4:0] offset[4];
  wire [49:0] address[4];

  PyAheadBtb port(.clock, .reset, .enable(1'b1), .index, .read(lookup), .readIndex(index), .start(pc), .overrides(32'b0), .predicted(32'b0), .snapshot, .update(snapshot),
    .\fast.valid (train), .\fast.start (pc), .\fast.target (target), .\fast.position (position),
    .\fast.attr (4'd1), .\fast.taken (taken), .\prediction.hit (hit),
    .\prediction.position (pos), .\prediction.target (dest), .\prediction.taken (direction));

  `define WAY(i) \
    , .io_result_entries_``i``_valid(valid[i]) \
    , .io_result_entries_``i``_bits_taken(predicted[i]) \
    , .io_result_entries_``i``_bits_target_addr(address[i]) \
    , .io_result_entries_``i``_bits_cfiPosition(offset[i]) \
    , .io_fastTrain_bits_abtbMeta_entries_``i``_hit(valid[i]) \
    , .io_fastTrain_bits_abtbMeta_entries_``i``_position(offset[i]) \
    , .io_fastTrain_bits_abtbMeta_entries_``i``_attribute_branchType(2'd1) \
    , .io_fastTrain_bits_abtbMeta_entries_``i``_targetLowerBits(address[i][21:0])
  AheadBtb reference(.clock, .reset, .io_enable(1'b1),
    .io_stageCtrl_s0_fire(lookup), .io_stageCtrl_s1_fire(lookup), .io_stageCtrl_s2_fire(lookup),
    .io_startPc_addr(previous[50:1]), .io_newStartPc_addr(pc[50:1]),
    .io_normalPathHist_hist_2_foldedHist(history),
    .io_fastTrain_valid(train), .io_fastTrain_bits_startPc_addr(pc[49:1]),
    .io_fastTrain_bits_branch_target_addr(target[49:1]), .io_fastTrain_bits_branch_taken(taken),
    .io_fastTrain_bits_branch_cfiPosition(position), .io_fastTrain_bits_branch_attribute_branchType(2'd1),
    .io_fastTrain_bits_abtbMeta_valid(1'b1), .io_fastTrain_bits_abtbMeta_setIdx(index[7:2]),
    .io_fastTrain_bits_abtbMeta_bankMask(4'd1 << index[1:0])
    `WAY(0) `WAY(1) `WAY(2) `WAY(3));
  `undef WAY

  task automatic tick;
    #2; clock = 1; #2; clock = 0;
  endtask
  int hits, predictions;
  initial begin
    reset = 1;
    repeat (4) tick();
    reset = 0;
    repeat (80) tick();
    for (int n = 0; n < 4096; n++) begin
      history = $urandom;
      previous = (n & 254) ^ (history & 14);
      history[0] = n[0];
      pc = 64'h80001000 + (n & 255) * 32;
      position = n[4:0];
      target = pc + 32;
      if (n[10:8] == 7) pc ^= 64'h400;
      lookup = 1;
      repeat (2) tick();
      lookup = 0;
      if (hit !== (|valid) || direction !== (|(valid & predicted)))
        $fatal(1, "lookup %d hit %b/%b direction %b/%b", n, hit, valid, direction, predicted);
      for (int i = 0; i < 4; i++)
        if (valid[i] && predicted[i] && (pos !== offset[i] || dest[50:1] !== address[i]))
          $fatal(1, "lookup %d offset or target mismatch", n);
      hits += hit;
      predictions += direction;
      train = n[10:8] != 7;
      taken = n < 256 || $urandom_range(1);
      tick();
      train = 0;
      repeat (7) tick();
    end
    if (hits != 13*256 || predictions < 256 || predictions >= hits) $fatal(1, "insufficient coverage %d %d",hits,predictions);
    $display("PASS AheadBtb 4096 lookups, %d hits, %d taken",hits,predictions);
    $finish;
  end
endmodule
