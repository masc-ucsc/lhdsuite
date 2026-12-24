// DefaultConfig mem/mdp/StoreSet.scala. Compare every enabled and held
// port across the first sweep, colliding violations and periodic flushes.
module SSITPair;
  bit clock, reset, update;
  bit [7:0] enable;
  bit [79:0] pc;
  bit [9:0] ld, st;
  bit [4:0] timeout;
  wire [7:0] valid, strict, v, s;
  wire [47:0] ids, id;
  PySSIT port(.*);
  SSIT upstream(.clock, .reset,
    .io_ren_0(enable[0]), .io_raddr_0(pc[0+:10]),
    .io_rdata_0_valid(v[0]), .io_rdata_0_strict(s[0]), .io_rdata_0_ssid(id[0+:6]),
    .io_ren_1(enable[1]), .io_raddr_1(pc[10+:10]),
    .io_rdata_1_valid(v[1]), .io_rdata_1_strict(s[1]), .io_rdata_1_ssid(id[6+:6]),
    .io_ren_2(enable[2]), .io_raddr_2(pc[20+:10]),
    .io_rdata_2_valid(v[2]), .io_rdata_2_strict(s[2]), .io_rdata_2_ssid(id[12+:6]),
    .io_ren_3(enable[3]), .io_raddr_3(pc[30+:10]),
    .io_rdata_3_valid(v[3]), .io_rdata_3_strict(s[3]), .io_rdata_3_ssid(id[18+:6]),
    .io_ren_4(enable[4]), .io_raddr_4(pc[40+:10]),
    .io_rdata_4_valid(v[4]), .io_rdata_4_strict(s[4]), .io_rdata_4_ssid(id[24+:6]),
    .io_ren_5(enable[5]), .io_raddr_5(pc[50+:10]),
    .io_rdata_5_valid(v[5]), .io_rdata_5_strict(s[5]), .io_rdata_5_ssid(id[30+:6]),
    .io_ren_6(enable[6]), .io_raddr_6(pc[60+:10]),
    .io_rdata_6_valid(v[6]), .io_rdata_6_strict(s[6]), .io_rdata_6_ssid(id[36+:6]),
    .io_ren_7(enable[7]), .io_raddr_7(pc[70+:10]),
    .io_rdata_7_valid(v[7]), .io_rdata_7_strict(s[7]), .io_rdata_7_ssid(id[42+:6]),
    .io_update_valid(update), .io_update_ldpc(ld), .io_update_stpc(st),
    .io_csrCtrl_lvpredTimeout(timeout));
  int reads, hits, waits;
  initial begin
    for (int t=0; t<40000; t++) begin
      reset = t<3;
      enable = $urandom;
      update = t>1050 && (t%9==0 || (t>1120 && $urandom%4==0));
      ld = t%9==0 ? 10'd239 : $urandom;
      st = t%9==0 ? 10'd516 : t%23==0 ? ld : $urandom;
      pc = {$urandom,$urandom,$urandom};
      pc[40+:10] = 239;
      #2; clock=1; #2; clock=0; #1;
      if (t>1027) begin
        for (int i=0;i<8;i++) begin
          reads++;
          if (v[i]) hits++;
          if (s[i]) waits++;
          if (valid[i]!==v[i] || strict[i]!==s[i] || (v[i] && ids[6*i+:6]!==id[6*i+:6]))
            $fatal(1, "cycle %0d port %d expected v%0d id%0d strict%0d got v%0d id%0d strict%0d",t,i,v[i],id[6*i+:6],s[i],valid[i],ids[6*i+:6],strict[i]);
        end
      end
    end
    if (!hits || !waits) $fatal(1, "missing SSIT coverage");
    $display("PASS %d reads %d hits %d strict",reads,hits,waits);
    $finish;
  end
endmodule
