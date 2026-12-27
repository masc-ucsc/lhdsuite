#!/usr/bin/env python3
"""Compare CoupledL2 grantStatus on accepted D tasks and E acknowledgements."""
import argparse
from pathlib import Path
import subprocess

XS = Path(__file__).resolve().parents[2]


def testbench():
    ports = [[], []]
    for i in range(16):
        for name, field in [('valid', 'valid'), ('set', 'index'), ('tag', 'tag')]:
            ports[0].append(f'.io_grantStatus_{i}_{name}(gold_{name}[{i}])')
            ports[1].append(f'.\\grants.{i}.{field} (dut_{name}[{i}])')
    return r"""
module GrantCheck;
  bit clock, reset = 1, send, last;
  bit [1:0] clients, ack;
  bit [57:0] key;
  wire accept, eValid;
  wire [3:0] eSink;
  wire [15:0] gold_valid, dut_valid;
  wire [9:0] gold_set[16], dut_set[16];
  wire [29:0] gold_tag[16], dut_tag[16];
  int tasks = 0, returns = 0, gets = 0, highwater = 0;
  wire push = accept && send;
  wire start = push && !last;
  GrantBuffer stock(.clock, .reset, .io_d_ready(1'b1),
    .io_d_task_valid(start), .io_d_task_bits_task_mergeA(1'b0),
    .io_d_task_bits_task_opcode(clients[0] ? 4'h5 : 4'h1),
    .io_d_task_bits_task_set(key[11:2]), .io_d_task_bits_task_tag(key[41:12]),
    .io_e_valid(eValid), .io_e_bits_sink({4'b0,eSink}), GOLD);
  PortGrantBuffer dut(.clock, .reset, .ack, .first(!last), .last, .clients, .send,
    .key, .id(key[3:0]), .eSink, .eValid, .accept, PORT);
  initial begin
    for (int t = 0; t < 32784; ++t) begin
      reset = t < 2;
      ack = t < 32768 ? 2'($urandom) : 3;
      if (!reset && !send && t < 32768) begin
        clients = 2'($urandom_range(3,1));
        key = {16'h0,10'($urandom),32'($urandom)};
        send = 1;
      end
      #1;
      if (start && clients[0]) tasks++;
      if (start && !clients[0]) gets++;
      if (eValid) returns++;
      begin
        bit fire;
        fire = push;
        clock = 1;
        #1;
        if (fire) begin
          send = !last;
          last = !last;
        end
      end
      clock = 0;
      if (gold_valid !== dut_valid)
        $fatal(1, "cycle %0d masks %h %h", t, gold_valid, dut_valid);
      if ($countones(gold_valid) > highwater) highwater = $countones(gold_valid);
      for (int i = 0; i < 16; ++i)
        if (gold_valid[i] && (gold_set[i] !== dut_set[i] || gold_tag[i] !== dut_tag[i]))
          $fatal(1, "cycle %0d sink %0d address", t, i);
    end
    if (tasks < 1000 || gets < 1000 || highwater < 2 || tasks != returns || gold_valid != 0)
      $fatal(1, "coverage or drain failure");
    $display("PASS grantStatus grants=%0d gets=%0d returns=%0d peak=%0d", tasks,gets,returns,highwater);
    $finish;
  end
endmodule
""".replace('GOLD', ',\n    '.join(ports[0])).replace('PORT', ',\n    '.join(ports[1]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rtl', type=Path)
    p.add_argument('work', type=Path)
    p.add_argument('--livehd', type=Path, required=True)
    p.add_argument('--lhd', default='lhd')
    a = p.parse_args()
    work = a.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([a.lhd, 'compile', XS/'cache/pyrope2/GrantBuffer.prp', '--top',
                    'GrantBuffer.GrantBuffer', '--emit-dir', f'verilog:{work}/v/',
                    '--workdir', work/'w'], check=True)
    src = (work/'v/GrantBuffer.GrantBuffer.v').read_text()
    (work/'PortGrantBuffer.v').write_text(src.replace('module GrantBuffer(', 'module PortGrantBuffer('))
    (work/'GrantCheck.sv').write_text(testbench())
    subprocess.run(['verilator', '--binary', '--timing', '-j', '4', '-DSYNTHESIS',
                    '-Wno-fatal', '-Wno-PINMISSING', f'-I{a.rtl}', f'-I{a.livehd}/tech/rtl',
                    '--top-module', 'GrantCheck', '--Mdir', work/'obj',
                    work/'GrantCheck.sv', a.rtl/'GrantBuffer.sv', work/'PortGrantBuffer.v'], check=True)
    subprocess.run([work/'obj/VGrantCheck'], check=True)


if __name__ == '__main__':
    main()
