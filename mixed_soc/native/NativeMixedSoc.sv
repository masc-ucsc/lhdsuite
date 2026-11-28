// Simulation boundary for the native ChipTop. All external clocks are synchronous
// in this experiment. Counters sample the physical clocks exported by the chip.
module NativeMixedSoc(input logic clock, reset,
  output logic ar_valid, ar_ready, output logic [31:0] ar_addr,
  output logic [3:0] ar_id, output logic [7:0] ar_len,
  output logic r_valid, r_ready, r_last, output logic [3:0] r_id,
  output logic [63:0] r_data, output logic aw_valid, aw_ready,
  output logic [31:0] aw_addr, output logic w_valid, w_ready, w_last,
  output logic [63:0] w_data, output logic [7:0] w_strb,
  output logic b_valid, b_ready, output logic [3:0] b_id,
  output logic [3:0] aw_id, output logic [7:0] aw_len,
  output logic [2:0] ar_size, aw_size, ar_prot, aw_prot,
  output logic [1:0] ar_burst, aw_burst, output logic ar_lock, aw_lock,
  output logic [3:0] ar_cache, aw_cache, ar_qos, aw_qos,
  output logic jtag_tdo, serial_in_ready, serial_out_valid,
  output logic [31:0] serial_out_data,
  output logic uart_tx, output logic [15:0] landed,
  output logic [15:0] mem_ticks, tap_ticks);
  wire mem_clock, tap_clock;
  ChipTop chip(.clock_uncore(clock), .reset_io(reset), .custom_boot(1'b0),
    .clock_tap(tap_clock), .serial_tl_0_clock_in(clock),
    .serial_tl_0_in_valid(1'b0), .serial_tl_0_in_bits_phit(32'b0),
    .serial_tl_0_in_ready(serial_in_ready), .serial_tl_0_out_valid(serial_out_valid),
    .serial_tl_0_out_bits_phit(serial_out_data), .jtag_TDO(jtag_tdo),
    .serial_tl_0_out_ready(1'b1), .jtag_reset(reset), .jtag_TCK(clock),
    .jtag_TMS(1'b1), .jtag_TDI(1'b0), .uart_0_rxd(1'b1), .uart_0_txd(uart_tx),
    .axi4_mem_0_clock(mem_clock), .axi4_mem_0_bits_ar_valid(ar_valid),
    .axi4_mem_0_bits_ar_ready(ar_ready), .axi4_mem_0_bits_ar_bits_addr(ar_addr),
    .axi4_mem_0_bits_ar_bits_id(ar_id), .axi4_mem_0_bits_ar_bits_len(ar_len),
    .axi4_mem_0_bits_ar_bits_lock(ar_lock),
    .axi4_mem_0_bits_ar_bits_cache(ar_cache),
    .axi4_mem_0_bits_ar_bits_prot(ar_prot),
    .axi4_mem_0_bits_ar_bits_qos(ar_qos),
    .axi4_mem_0_bits_ar_bits_size(ar_size), .axi4_mem_0_bits_ar_bits_burst(ar_burst),
    .axi4_mem_0_bits_r_valid(r_valid), .axi4_mem_0_bits_r_ready(r_ready),
    .axi4_mem_0_bits_r_bits_id(r_id), .axi4_mem_0_bits_r_bits_data(r_data),
    .axi4_mem_0_bits_r_bits_last(r_last), .axi4_mem_0_bits_r_bits_resp(2'b0),
    .axi4_mem_0_bits_aw_valid(aw_valid), .axi4_mem_0_bits_aw_ready(aw_ready),
    .axi4_mem_0_bits_aw_bits_addr(aw_addr), .axi4_mem_0_bits_aw_bits_id(aw_id),
    .axi4_mem_0_bits_aw_bits_len(aw_len),
    .axi4_mem_0_bits_aw_bits_lock(aw_lock),
    .axi4_mem_0_bits_aw_bits_cache(aw_cache),
    .axi4_mem_0_bits_aw_bits_prot(aw_prot),
    .axi4_mem_0_bits_aw_bits_qos(aw_qos),
    .axi4_mem_0_bits_aw_bits_size(aw_size), .axi4_mem_0_bits_aw_bits_burst(aw_burst),
    .axi4_mem_0_bits_w_valid(w_valid), .axi4_mem_0_bits_w_ready(w_ready),
    .axi4_mem_0_bits_w_bits_data(w_data), .axi4_mem_0_bits_w_bits_strb(w_strb),
    .axi4_mem_0_bits_w_bits_last(w_last), .axi4_mem_0_bits_b_valid(b_valid),
    .axi4_mem_0_bits_b_ready(b_ready), .axi4_mem_0_bits_b_bits_id(b_id),
    .axi4_mem_0_bits_b_bits_resp(2'b0));
  always @(posedge tap_clock) tap_ticks <= reset ? 0 : tap_ticks + 1'b1;
  logic [63:0] ram[0:511];
  logic [8:0] read_word, write_word;
  logic [7:0] remaining;
  assign ar_ready = !r_valid;
  assign aw_ready = !w_ready && !b_valid;
  assign r_data = ram[read_word];
  assign r_last = remaining == 0;
  always @(posedge mem_clock) begin
    if (reset) begin
      mem_ticks <= 0;
      landed <= 0;
      w_ready <= 0;
      b_valid <= 0;
      r_valid <= 0;
    end else begin
      mem_ticks <= mem_ticks+1'b1;
      if (ar_valid && ar_ready) begin
        assert(ar_addr[31:12] == 20'h80000 && ar_size == 3 && ar_burst == 1);
        r_valid <= 1; r_id <= ar_id; read_word <= ar_addr[11:3]; remaining <= ar_len;
        if (ar_addr >= 32'h80000400 && ar_addr < 32'h80000800)
          landed[ar_addr[9:6]] <= 1;
      end
      if (r_valid && r_ready) begin
        r_valid <= !r_last; read_word <= read_word+1'b1; remaining <= remaining-1'b1;
      end
      if (aw_valid && aw_ready) begin
        assert(aw_addr[31:12] == 20'h80000 && aw_size == 3 && aw_burst == 1);
        w_ready <= 1; b_id <= aw_id; write_word <= aw_addr[11:3];
      end
      if (w_ready && w_valid) begin
        for (int i=0; i<8; i++)
          if (w_strb[i]) ram[write_word][i*8+:8] <= w_data[i*8+:8];
        write_word <= write_word+1'b1;
        if (w_last) begin w_ready <= 0; b_valid <= 1; end
      end
      if (b_ready && b_valid) b_valid <= 0;
    end
  end
endmodule
