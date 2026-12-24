// Sweep the two immediate forms then mix them with holds and recovery.
module VTypeGenPair;
  bit clock, reset, update, walk, setVl, commit, toArch;
  bit [8:0] committed, walked, fromVl;
  bit [255:0] inst;
  bit [7:0] valid;
  wire [71:0] after, prior, expectAfter, expectPrior;
  `include "vtype_pins.svh"

  bit [31:0] word;
  // A reserved SEW or LMUL has no VlmaxField entry in XiangShan.
  // Its arbitrary intermediate value can affect a subsequent keep-vl.
  // +reserved_chain exercises the minimized decode in the pinned netlist.
  bit reserved_chain;
  function automatic bit [8:0] savedType();
    bit [8:0] kind;
    kind=$urandom;
    return kind[8] || kind[5] || kind[2:0]==4 ? 9'h100 : kind;
  endfunction
  initial begin
    reserved_chain=$test$plusargs("reserved_chain");
    reset=1;
    #2; clock=1; #2; clock=0; #1;
    reset=0;
    for (int i=0; i<32768; i++) begin
      update=i<4096 || $urandom_range(1);
      valid=i<4096 ? 255 : $urandom;
      walk=i>=4096 && $urandom_range(7)==0;
      toArch=i>=4096 && $urandom_range(7)==0;
      setVl=i>=4096 && $urandom_range(15)==0;
      commit=i>=4096 && $urandom_range(1);
      committed=savedType();
      walked=savedType();
      fromVl=savedType();
      for (int j=0; j<8; j++) begin
        if (i<4096) begin
          word=32'h7057 | (((i+j)&2047)<<20);
          if (j[0] && (reserved_chain || !j[1])) word[31:30]=3;
          if (i[11]) word[7]=1;
          // Alternate a legal predecessor with a full immediate sweep.
          if (!reserved_chain && !j[0]) word=32'h000070d7 | ((i%4)<<20);
        end else begin
          word=$urandom;
          case ($urandom_range(4))
            0: word=32'h80007057; // vsetvl updates on commit
            1,2,3: begin
              word[14:12]=7;
              word[6:0]='h57;
              word[31:28]=$urandom_range(1) ? 12 : 0;
              if (word[25] || word[22:20]==4) word[25:20]=0;
              if ($urandom_range(1)) begin
                word[19:15]=0;
                word[11:7]=0;
              end
            end
          endcase
        end
        inst[j*32+:32]=word;
      end
      #2;
      for (int j=0; j<8; j++) begin
        if (prior[j*9+:9]!==expectPrior[j*9+:9] || after[j*9+:9]!==expectAfter[j*9+:9])
          $fatal(1,"cycle %d lane %d instruction %h valid %b prior %h/%h after %h/%h",i,j,
                 inst[j*32+:32],valid[j],expectPrior[j*9+:9],prior[j*9+:9],
                 expectAfter[j*9+:9],after[j*9+:9]);
      end
      clock=1; #2; clock=0; #1;
    end
    $display("PASS 262144 vector type slots across 32768 decode cycles");
    $finish;
  end
endmodule
