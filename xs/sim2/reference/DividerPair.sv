module DividerPair;
  reg clock=0, reset=1, active=0, kill=0, word=0;
  reg [1:0] fn=0;
  reg [63:0] a=0, b=0;
  wire [63:0] x=word ? {{32{!fn[0] && a[31]}},a[31:0]} : a;
  wire [63:0] y=word ? {{32{!fn[0] && b[31]}},b[31:0]} : b;
  wire [63:0] expected, value;
  wire ready, done, ahead, r, d, h;
  SRT16DividerDataModule original(.clock,.reset,.io_src_0(x),.io_src_1(y),
    .io_valid(active),.io_kill_r(kill),.io_kill_w(kill),.io_isHi(fn[1]),
    .io_isW(word),.io_sign(!fn[0]),.io_in_ready(r),.io_out_valid(d),
    .io_outValidAhead3Cycle(h),.io_out_data(expected));
  SRT16 port(.clock,.reset,.a,.b,.fn,.word,.active,.kill,.ready,.done,.ahead,.value);
  integer i, t, seed=371, completed=0, cancelled=0;
  task tick;
    begin
      #4;
      if (!reset && ({ready,done,ahead} !== {r,d,h} || ^{r,d,h} === 1'bx ||
                     (d && (value !== expected || ^expected === 1'bx))))
        $fatal(1,"case %d t=%d %h/%h op=%d word=%b ref=%b %h port=%b %h",
          i,t,a,b,fn,word,{r,d,h},expected,{ready,done,ahead},value);
      #1 clock=1; #5 clock=0;
    end
  endtask
  initial begin
    repeat (2) tick;
    reset=0;
    for (i=0;i<2048;i=i+1) begin
      word=i[2]; fn=i[1:0];
      a={$random(seed),$random(seed)};
      b={$random(seed),$random(seed)} >> ($unsigned($random(seed))%64);
      case (i[8:3])
        0: b=0;
        1: b=1;
        2: begin a=word ? 64'h80000000 : 64'h8000000000000000; b=-1; end
        3: a=0;
        4: begin a=4080; b=17; end
        5: begin a=-1; b=2; end
        6: begin a=5; b=6; end
        7: b=a;
      endcase
      active=1;
      for (t=0;t<25;t=t+1) begin
        kill=(i%19==18 && t==3);
        tick;
        if (kill || ready) begin
          if (kill) cancelled=cancelled+1;
          else completed=completed+1;
          t=25;
        end
      end
      if (!ready) $fatal(1,"stalled");
      kill=0;
    end
    $display("PASS %0d SRT16 divisions and %0d cancellations",completed,cancelled);
    $finish;
  end
endmodule
