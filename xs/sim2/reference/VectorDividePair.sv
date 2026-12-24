// Directly compare the pinned Yunsuan divider, including predicted
// latency, data-dependent completion and cancellation during iteration.
module VectorDividePair;
  bit clock, reset, flush, active, sign;
  bit [1:0] sew;
  bit [127:0] a, b;
  wire ready, done, report, upstreamReady, upstreamDone, upstreamReport;
  wire [4:0] latency, upstreamLatency;
  wire [127:0] quotient, remainder, q, r;
  PyVectorDivide port(.*);
  VectorIdiv upstream(.clock, .reset, .in_ex0_ready(upstreamReady), .in_ex0_valid(active),
    .in_ex0_bits_ctrl_sign(sign), .in_ex0_bits_ctrl_flush(flush),
    .in_ex0_bits_ctrl_sel8(sew==0), .in_ex0_bits_ctrl_sel16(sew==1),
    .in_ex0_bits_ctrl_sel32(sew==2), .in_ex0_bits_ctrl_sel64(sew==3),
    .in_ex0_bits_data_dividend_v(a), .in_ex0_bits_data_divisor_v(b),
    .out_ex0_valid(upstreamDone), .out_ex0_bits_q_v(q), .out_ex0_bits_rem_v(r),
    .out_ex0_bits_div_latency_valid(upstreamReport),
    .out_ex0_bits_div_latency_bits(upstreamLatency));
  int accepted, cancelled, retired, pulses, due, age;
  bit [127:0] x, y;
  bit [2:0] mode;
  initial begin
    for (int t=0; t<100000; t++) begin
      reset=t<4;
      {sign,sew}=accepted[2:0];
      active=!reset && accepted<4096;
      flush=active && !ready && !done && $urandom%71==0;
      a={$urandom,$urandom,$urandom,$urandom};
      b={$urandom,$urandom,$urandom,$urandom};
      case (accepted[6:3])
        0: b=0;
        1: b='1;
        2: a=0;
        3: begin a={16{8'h80}}; b='1; end
        4: b={16{8'h01}};
        5: b={2{64'h2}};
        6: b=a;
        7: b={4{32'h3}};
      endcase
      #2;
      if (!reset) begin
        if ({ready,done,report} !== {upstreamReady,upstreamDone,upstreamReport} ||
          (report && latency!==upstreamLatency) || (done && {q,r}!=={quotient,remainder}))
          $fatal(1,"t=%0d case=%0d age=%0d mode=%b x=%h y=%h ready/done/report=%b/%b lat=%d/%d q=%h/%h r=%h/%h",
                 t,accepted,age,mode,x,y,{ready,done,report},{upstreamReady,upstreamDone,upstreamReport},
                 latency,upstreamLatency,quotient,q,remainder,r);
        if (ready && active) begin
          x=a; y=b; mode={sign,sew}; age=0; accepted++; due=-1;
        end
        if (report) begin
          pulses++;
          due=t+latency;
        end
        if (flush) cancelled++;
        if (done) begin
          if (due!=t) $fatal(1,"completion at %d announced for %d",t,due);
          retired++;
        end
        if (!active && accepted==4096 && ready) begin
          if (retired+cancelled!=accepted || !cancelled) $fatal(1,"lost transaction");
          $display("PASS %0d vector divisions, %0d latency reports, %0d cancellations",retired,pulses,cancelled);
          $finish;
        end
        age++;
      end
      clock=1; #2; clock=0; #1;
    end
    $fatal(1,"vector divider timeout");
  end
endmodule
