module RasStackPair;
  typedef struct packed {
    bit [3:0] sp;
    bit [2:0] count;
    bit [5:0] wr, rd, link;
  } snapshot;
  bit clock, reset, fire, commit, redirect;
  bit [1:0] spec, action, repair;
  bit [49:0] pc, corrected;
  bit [3:0] commitSp;
  bit [5:0] commitPtr;
  snapshot restore, saved[0:63];
  bit [1:0] ops[0:63];
  wire snapshot meta, expected;
  wire nearFull, refFull;
  wire [49:0] top, refTop;
  PyRasStack port(.*,
    .\spec.action (spec), .\spec.addr (pc), .\repair.action (repair), .\repair.addr (corrected),
    .\restore.ssp (restore.sp), .\restore.sctr (restore.count), .\restore.tosw (restore.wr),
    .\restore.tosr (restore.rd), .\restore.nos (restore.link),
    .\meta.ssp (meta.sp), .\meta.sctr (meta.count), .\meta.tosw (meta.wr),
    .\meta.tosr (meta.rd), .\meta.nos (meta.link));
  RasStack reference(.clock, .reset, .io_spec_fire(fire),
    .io_spec_pushValid(spec==2), .io_spec_popValid(spec==1),
    .io_spec_pushAddr_addr(pc), .io_spec_popAddr_addr(refTop), .io_specNearOverflow(refFull),
    .io_commit_valid(commit), .io_commit_pushValid(action==2), .io_commit_popValid(action==1),
    .io_commit_metaSsp(commitSp), .io_commit_metaTosw_flag(commitPtr[5]), .io_commit_metaTosw_value(commitPtr[4:0]),
    .io_redirect_valid(redirect), .io_redirect_isCall(repair==2), .io_redirect_isRet(repair==1),
    .io_redirect_callAddr_addr(corrected), .io_redirect_meta_ssp(restore.sp), .io_redirect_meta_sctr(restore.count),
    .io_redirect_meta_tosw_flag(restore.wr[5]), .io_redirect_meta_tosw_value(restore.wr[4:0]),
    .io_redirect_meta_tosr_flag(restore.rd[5]), .io_redirect_meta_tosr_value(restore.rd[4:0]),
    .io_redirect_meta_nos_flag(restore.link[5]), .io_redirect_meta_nos_value(restore.link[4:0]),
    .io_meta_ssp(expected.sp), .io_meta_sctr(expected.count),
    .io_meta_tosw_flag(expected.wr[5]), .io_meta_tosw_value(expected.wr[4:0]),
    .io_meta_tosr_flag(expected.rd[5]), .io_meta_tosr_value(expected.rd[4:0]),
    .io_meta_nos_flag(expected.link[5]), .io_meta_nos_value(expected.link[4:0]));
  int head, tail, recoveries, overflow, saturated;
  initial begin
    for (int t=0; t<32768; t++) begin
      reset = t<2;
      commit = tail-head>3 && (t>50 && ($urandom%3!=0 || tail-head>55));
      action = commit ? ops[head%64] : 0;
      commitSp = saved[head%64].sp;
      commitPtr = saved[head%64].wr;
      if (commit) head++;
      redirect = tail>head && t>60 && ($urandom%19==0);
      fire = !reset && !redirect && tail-head<60 && (t<50 || $urandom%5!=0);
      pc = t<24 ? 50'h123 : 50'({$urandom,$urandom});
      spec = fire && !refFull ? (t<50 ? 2 : 2'($urandom%3)) : 0;
      repair = redirect ? 2'($urandom%3) : 0;
      corrected = 50'({$urandom,$urandom});
      if (redirect) begin
        tail = head + int'($urandom%(tail-head));
        restore = saved[tail%64];
        ops[tail%64] = repair;
        tail++;
        recoveries++;
      end else if (fire) begin
        saved[tail%64] = expected;
        ops[tail%64] = spec;
        tail++;
      end
      #1; clock=1; #1; clock=0; #1;
      if ({meta,nearFull,top} !== {expected,refFull,refTop})
        $fatal(1, "edge %0d: Pyrope %h %b %h reference %h %b %h", t,meta,nearFull,top,expected,refFull,refTop);
      overflow += int'(nearFull);
      saturated += int'(meta.count==7);
    end
    if (!overflow || !saturated || !recoveries) $fatal(1, "missing stack coverage");
    $display("PASS RasStack 32768 edges, %0d recoveries, %0d near full, %0d saturated", recoveries, overflow, saturated);
    $finish;
  end
endmodule
