// Compare every cycle including the held target when the prediction is unusable.
module MicroRasPair;
  bit clock, reset, fire1, fire2, fire3, redirect, override2, override3;
  bit [49:0] pc1, pc2, pc3, top;
  bit [4:0] pos1, pos2, pos3;
  bit [1:0] action1, action2, action3;
  wire usable, refValid;
  wire [49:0] target, refTarget;
  PyMicroRas port(.*,
    .\first.start (pc1), .\first.position (pos1), .\first.action (action1),
    .\second.start (pc2), .\second.position (pos2), .\second.action (action2),
    .\third.start (pc3), .\third.position (pos3), .\third.action (action3));
  MicroRas reference(.clock, .reset,
    .io_stageCtrl_s1_fire(fire1), .io_stageCtrl_s2_fire(fire2), .io_stageCtrl_s3_fire(fire3),
    .io_hasRedirect(redirect), .io_fullRetAddr_addr(top),
    .io_specIn_startPc_addr(pc1), .io_specIn_cfiPosition(pos1), .io_specIn_attribute_rasAction(action1),
    .io_s2OverrideData_valid(override2), .io_s2OverrideData_bits_startPc_addr(pc2),
    .io_s2OverrideData_bits_cfiPosition(pos2), .io_s2OverrideData_bits_attribute_rasAction(action2),
    .io_s3OverrideData_valid(override3), .io_s3OverrideData_bits_startPc_addr(pc3),
    .io_s3OverrideData_bits_cfiPosition(pos3), .io_s3OverrideData_bits_attribute_rasAction(action3),
    .io_specOut_retTarget_addr(refTarget), .io_specOut_isCanUse(refValid));
  int hits, redirects;
  initial begin
    for (int t=0; t<32768; t++) begin
      reset = t<2;
      {fire1, fire2, fire3, action1, action2, action3, pos1, pos2, pos3} = 24'($urandom);
      redirect = ($urandom%23)==0;
      override2 = ($urandom%9)==0;
      override3 = ($urandom%11)==0;
      {pc1, pc2, pc3, top} = 200'({$urandom,$urandom,$urandom,$urandom,$urandom,$urandom,$urandom});
      #1; clock=1; #1; clock=0; #1;
      if ({usable,target} !== {refValid,refTarget})
        $fatal(1, "edge %0d: Pyrope %b %h reference %b %h",t,usable,target,refValid,refTarget);
      hits += int'(usable);
      redirects += int'(redirect);
    end
    $display("PASS MicroRas 32768 edges, %0d usable, %0d redirects", hits, redirects);
    $finish;
  end
endmodule
