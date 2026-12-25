// Same inputs to the six stock DefaultConfig blocks and the Pyrope
// translation. "observed" comes from a separate LiveHD simulation.
module ExceptionPair;
  bit [63:0] control, counters, access;
  wire [26:0] votes, stock;
  ExceptionProbe port(.*);

  PrivilegePermitModule priv(
    .io_in_csrAccess_addr(control[11:0]),
    .io_in_privState_PRVM(control[13:12]),
    .io_in_privState_V(control[14]),
    .io_in_debugMode(control[15]),
    .io_out_privilege_EX_II(stock[0]),
    .io_out_privilege_EX_VI(stock[1])
  );
  VirtualLevelPermitModule virtual_level(
    .io_in_csrAccess_addr(control[11:0]),
    .io_in_privState_PRVM(control[13:12]),
    .io_in_privState_V(control[14]),
    .io_in_csrAccess_wen(control[22]),
    .io_in_status_vtvm(control[23]),
    .io_in_status_vgein(control[29:24]),
    .io_in_aia_hvictlVTI(control[30]),
    .io_in_xenvcfg_henvcfg({control[31],63'b0}),
    .io_in_xenvcfg_menvcfg({3'b0,control[32],60'b0}),
    .io_in_xstateen_hstateen0_C(control[33]),
    .io_in_xstateen_sstateen0_C(control[34]),
    .io_in_xstateen_hstateen0_SE0(control[35]),
    .io_in_xstateen_hstateen1_SE(control[36]),
    .io_in_xstateen_hstateen2_SE(control[37]),
    .io_in_xstateen_hstateen3_SE(control[38]),
    .io_in_xstateen_hstateen0_ENVCFG(control[39]),
    .io_in_xstateen_hstateen0_CSRIND(control[40]),
    .io_in_xstateen_hstateen0_AIA(control[41]),
    .io_in_xstateen_hstateen0_IMSIC(control[42]),
    .io_in_xstateen_hstateen0_CONTEXT(control[43]),
    .io_in_xcounteren_hcounteren(counters[31:0]),
    .io_in_xcounteren_scounteren(counters[63:32]),
    .io_out_virtualLevelPermit_EX_II(stock[2]),
    .io_out_virtualLevelPermit_EX_VI(stock[3])
  );
  XRetPermitModule returns_ref(
    .io_in_privState_PRVM(control[13:12]),
    .io_in_privState_V(control[14]),
    .io_in_debugMode(control[15]),
    .io_in_xRet_mnret(control[16]),
    .io_in_xRet_mret(control[17]),
    .io_in_xRet_sret(control[18]),
    .io_in_xRet_dret(control[19]),
    .io_in_status_tsr(control[20]),
    .io_in_status_vtsr(control[21]),
    .io_out_Xret_EX_II(stock[4]),
    .io_out_Xret_EX_VI(stock[5]),
    .io_out_hasLegalMNret(stock[6]),
    .io_out_hasLegalMret(stock[7]),
    .io_out_hasLegalSret(stock[8]),
    .io_out_hasLegalDret(stock[9])
  );
  SLevelPermitModule supervisor_level(
    .io_in_csrAccess_addr(control[11:0]),
    .io_in_privState_PRVM(control[13:12]),
    .io_in_privState_V(control[14]),
    .io_in_xcounteren_scounteren(counters[63:32]),
    .io_in_xstateen_sstateen0_C(control[34]),
    .io_out_sLevelPermit_EX_II(stock[24])
  );
  MLevelPermitModule machine_level(
    .io_in_csrAccess_addr(control[11:0]),
    .io_in_privState_PRVM(control[13:12]),
    .io_in_privState_V(control[14]),
    .io_in_csrAccess_wen(control[22]),
    .io_in_status_tvm(control[44]),
    .io_in_status_mstatusFSOff(control[45]),
    .io_in_status_vsstatusFSOff(control[46]),
    .io_in_status_mstatusVSOff(control[47]),
    .io_in_status_vsstatusVSOff(control[48]),
    .io_in_xenvcfg_menvcfg({control[49],2'b0,control[32],60'b0}),
    .io_in_xcounteren_mcounteren(access[63:32]),
    .io_in_aia_mvienSEIE(control[50]),
    .io_in_xstateen_mstateen0_SE0(control[51]),
    .io_in_xstateen_mstateen1_SE(control[52]),
    .io_in_xstateen_mstateen2_SE(control[53]),
    .io_in_xstateen_mstateen3_SE(control[54]),
    .io_in_xstateen_mstateen0_C(control[55]),
    .io_in_xstateen_mstateen0_ENVCFG(control[56]),
    .io_in_xstateen_mstateen0_CSRIND(control[57]),
    .io_in_xstateen_mstateen0_AIA(control[58]),
    .io_in_xstateen_mstateen0_IMSIC(control[59]),
    .io_in_xstateen_mstateen0_CONTEXT(control[60]),
    .io_out_mLevelPermit_EX_II(stock[23]),
    .io_out_hasLegalWriteFcsr(stock[25]),
    .io_out_hasLegalWriteVcsr(stock[26])
  );
  TlbAccessCheck tlb(
    .io_in_info_cmd(access[2:0]),
    .io_in_info_mode(access[4:3]),
    .io_in_info_sum(access[5]),
    .io_in_info_s1Mxr(access[6]),
    .io_in_info_s2Mxr(access[7]),
    .io_in_info_ifetch(access[8]),
    .io_in_info_hlvx(access[9]),
    .io_in_info_translateEnable(access[10]),
    .io_in_info_s2xlate(access[12:11]),
    .io_in_info_isHyper(access[13]),
    .io_in_perm_v(access[14]),
    .io_in_perm_u(access[15]),
    .io_in_perm_r(access[16]),
    .io_in_perm_w(access[17]),
    .io_in_perm_x(access[18]),
    .io_in_perm_a(access[19]),
    .io_in_perm_d(access[20]),
    .io_in_perm_af(access[21]),
    .io_in_perm_pf(access[22]),
    .io_in_gPerm_r(access[23]),
    .io_in_gPerm_w(access[24]),
    .io_in_gPerm_x(access[25]),
    .io_in_gPerm_a(access[26]),
    .io_in_gPerm_d(access[27]),
    .io_in_gPerm_af(access[28]),
    .io_in_gPerm_pf(access[29]),
    .io_in_pbmt(access[31:30]),
    .io_in_gPbmt(control[62:61]),
    .io_out_excp_af_ld(stock[10]),
    .io_out_excp_af_st(stock[11]),
    .io_out_excp_af_instr(stock[12]),
    .io_out_excp_pf_ld(stock[13]),
    .io_out_excp_pf_st(stock[14]),
    .io_out_excp_pf_instr(stock[15]),
    .io_out_excp_gpf_ld(stock[16]),
    .io_out_excp_gpf_st(stock[17]),
    .io_out_excp_gpf_instr(stock[18]),
    .io_out_pbmt(stock[20:19]),
    .io_out_isForVSnonLeafPTE(stock[21]),
    .io_out_excp_isHyper(stock[22])
  );

  string path;
  integer fd, n, count;
  bit [26:0] observed;
  initial begin
    if (!$value$plusargs("vectors=%s",path)) $fatal(1,"Missing +vectors");
    fd = $fopen(path,"r");
    if (fd == 0) $fatal(1,"Cannot read %s",path);
    count = 0;
    while (!$feof(fd)) begin
      n = $fscanf(fd,"%h %h %h %h\n",control,counters,access,observed);
      if (n != 4) $fatal(1,"Malformed case %0d",count);
      #1;
      if (stock !== votes || votes !== observed)
        $fatal(1,"case %0d ctrl=%h counters=%h access=%h XS=%h port=%h sim=%h",
               count,control,counters,access,stock,votes,observed);
      count++;
    end
    if (count == 0) $fatal(1,"No cases");
    $display("PASS ExceptionPair %0d",count);
    $finish;
  end
endmodule
