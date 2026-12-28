"""Differentially test both stock protocol-credit queues past wraparound."""
import argparse
from pathlib import Path
import subprocess

from transaction_lec import credit_stage

BENCH = """module Test;
bit clock, reset = 1, valid, take;
bit [14:0] payload;
wire present, ready, gpresent, gready;
wire [14:0] value, gvalue;
int pushed=0, popped=0, stalls=0;
Ref gold(.clock,.reset,.valid,.take,.payload,.ready(gready),.present(gpresent),.value(gvalue));
Dut impl(.clock,.reset,.valid,.take,.payload,.ready,.present,.value);
initial begin
  #1;clock=1;#1;clock=0;reset=0;
  for (int t=0;t<65536;t++) begin
    reset=(t%4096)==4095;
    valid=(t%512<96 || (t%512>=192 && $urandom_range(2)!=0));
    take=(t%512>=96 && (t%512<192 || $urandom_range(2)!=0));
    payload=$urandom;
    #1;
    if ({gready,gpresent,gvalue} !== {ready,present,value})
      $fatal(1,"cycle=%d expected=%h actual=%h",t,{gready,gpresent,gvalue},{ready,present,value});
    if (valid && ready) pushed++;
    if (take && present) popped++;
    if (valid && !ready) stalls++;
    #1;clock=1;#1;clock=0;#1;
  end
  if (popped<10000 || stalls<100) $fatal(1,"coverage");
  $display("PASS pushes=%d pops=%d stalls=%d",pushed,popped,stalls);
  $finish;
end
endmodule
"""


def compare(args, depth):
    sv, impl, top = credit_stage(depth)(args.rtl)
    work = args.work.resolve()/str(depth)
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([args.lhd, 'compile', impl, '--top', top, '--workdir', work/'build',
                    '--emit-dir', f'verilog:{work}/v/'], check=True)
    main = work/'v'/(top+'.v')
    name = top.split('.')[-1]
    text = main.read_text().replace(f'module {name}(', 'module Dut(')
    (work/'check.sv').write_text(sv+'\n'+text+'\n'+BENCH)
    deps = [f for f in (work/'v').glob('*.v') if f != main and not f.name.startswith('cgen_')]
    subprocess.run(['verilator', '--binary', '--timing', '-j', '4', '-DSYNTHESIS',
                    '-Wno-fatal', '-Wno-WIDTH', '-I'+str(args.tech.resolve()), '--Mdir', work/'obj', '--top-module',
                    'Test', work/'check.sv', *deps], check=True)
    subprocess.run([work/'obj/VTest'], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rtl', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('--lhd', default='lhd')
    parser.add_argument('--tech', type=Path, required=True, help='LiveHD tech/rtl directory')
    opts = parser.parse_args()
    for n in (78, 2):
        compare(opts, n)
