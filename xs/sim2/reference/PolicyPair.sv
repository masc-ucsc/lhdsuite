module PolicyPair;
  reg [29:0] tag;
  reg [36:0] fault;
  wire [36:0] c1,c2;
  wire b1,b2;
  reg [15:0] state;
  reg [9:0] row, selector;
  reg [2:0] way;
  reg [3:0] kind;
  reg hit, invalid;
  wire [15:0] n1, n2;
  wire [2:0] w1, w2;
  wire [9:0] s1, s2;
  PolicyReference original(.clock(1'b0),.reset(1'b0),.state,.row,.selector,.way,
                            .kind,.hit,.invalid,.tag,.fault,.code(c1),.bad(b1),.next(n1),.pick(w1),.psel(s1));
  Policy port(.state,.row,.selector,.way,.kind,.hit,.invalid,.tag,.fault,.code(c2),.bad(b2),.next(n2),.pick(w2),.psel(s2));
  integer i;
  initial begin
    // Enumerate all eight-way age vectors. Vary the operation, way and
    // policy independently of the state bits by permuting the other inputs.
    for (i=0;i<65536;i=i+1) begin
      tag=i*1300031;
      fault=i%3==0 ? 0 : 37'b1 << (i%37);
      if (i%3==2) fault=fault | (37'b1 << ((i+1)%37));
      state=i;
      row=i*1877;
      {way,kind,hit,invalid}=i*113+17;
      selector=i[15:14]==0 ? 0 : i[15:14]==1 ? 1023 : i*199;
      #1;
      if (c1 !== c2 || b1 !== b2 || b1 !== (|fault))
        $fatal(1,"tag ECC mismatch %h fault %h",tag,fault);
      if ({n1,w1,s1} !== {n2,w2,s2} || ^{n1,w1,s1} === 1'bx)
        $fatal(1,"DRRIP state %h type %d set %d ref %h %d %d port %h %d %d",
               state,kind,row,n1,w1,s1,n2,w2,s2);
    end
    $display("PASS 65536 DRRIP transitions, victims and tag ECC cases");
    $finish;
  end
endmodule
