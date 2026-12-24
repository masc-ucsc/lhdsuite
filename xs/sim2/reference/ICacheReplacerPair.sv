module ICacheReplacerPair;
  bit clock, reset, allocate;
  bit [3:0] valid;
  bit [31:0] sets;
  bit [7:0] ways, row;
  wire [1:0] victim, refWay;
  PyICacheReplacer port(.*);
  ICacheReplacer reference(.clock, .reset,
    .io_victim_req_valid(allocate), .io_victim_req_bits_vSetIdx(row),
    .io_victim_resp_way(refWay),
    .io_touch_req_0_0_valid(valid[0]), .io_touch_req_0_0_bits_vSetIdx(sets[7:0]), .io_touch_req_0_0_bits_way(ways[1:0]),
    .io_touch_req_0_1_valid(valid[1]), .io_touch_req_0_1_bits_vSetIdx(sets[15:8]), .io_touch_req_0_1_bits_way(ways[3:2]),
    .io_touch_req_1_0_valid(valid[2]), .io_touch_req_1_0_bits_vSetIdx(sets[23:16]), .io_touch_req_1_0_bits_way(ways[5:4]),
    .io_touch_req_1_1_valid(valid[3]), .io_touch_req_1_1_bits_vSetIdx(sets[31:24]), .io_touch_req_1_1_bits_way(ways[7:6]));
  int overlaps, fills;
  initial begin
    reset = 1;
    repeat (4) begin #2; clock = 1; #2; clock = 0; end
    reset = 0;
    for (int n = 0; n < 32768; n++) begin
      valid = $urandom;
      ways = $urandom;
      sets[7:0] = n[0] ? row : $urandom;
      sets[15:8] = sets[7:0] + 1;
      sets[23:16] = n[1] ? sets[7:0] : $urandom;
      sets[31:24] = sets[23:16] + 1;
      overlaps += allocate && valid[2] && valid[0] && sets[7:0] == row && sets[23:16] == row;
      row = n[2] ? sets[7:0] : n[7:0];
      allocate = $urandom_range(1);
      fills += allocate;
      #2;
      if (victim !== refWay)
        $fatal(1, "cycle %d set %d victim %d/%d", n, row, victim, refWay);
      clock = 1;
      #2; clock = 0;
    end
    if (!overlaps || !fills) $fatal(1, "replacer coverage");
    $display("PASS ICacheReplacer 32768 cycles, %d allocations, %d three-way overlaps", fills, overlaps);
    $finish;
  end
endmodule
