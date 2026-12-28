"""Emit an independent SystemVerilog testbench for either bare-metal system."""
import argparse
from pathlib import Path

from ipc.prepare import BRANCH, FORWARD, REGULAR, TIMING, source

ROOT = Path(__file__).resolve().parents[1] / 'programs'

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--wide', action='store_true', help='run the standard WideSystem')
parser.add_argument('--trace', action='store_true', help='include one TRACE row per cycle')
parser.add_argument('--program', action='append', help='limit the testbench to one or more named images')
parser.add_argument('--no-stalls', action='store_true', help='keep external instruction and data enables high')
parser.add_argument('--pyrope', action='store_true', help='emit the WideSystem edge monitor for lhd sim')
parser.add_argument('--wide-top', action='store_true', help='emit the WideSystem source with the host SRAM sized for the selected programs')
args = parser.parse_args()
images = [*sorted(ROOT.glob('*.hex')), *(source(name) for name in (*FORWARD, *BRANCH, *REGULAR))]
images = [path for path in images if path.stem != 'machineBase']
if args.program:
    if len(set(args.program)) != len(args.program):
        parser.error("each program may be selected only once")
    available = {path.stem: path for path in images}
    available.update((name, source(name)) for name in (*TIMING, 'dualGroup', 'groupForward', 'vexpand', 'vaddWide') if name in args.program)
    for name in args.program:
        if name not in available:
            parser.error(f'unknown image {name}')
    images = [available[name] for name in args.program]
# The conflict chain touches 0x80014400. Match the 128 KiB IPC
# monitor in both simulators instead of faulting at the 4 KiB limit.
large = any(p.stem in ('hot', 'conflict') for p in images)
words = 16384 if large else 512
if large and not args.wide:
    parser.error("hot and conflict require --wide and the matching --wide-top")
if args.wide_top:
    if not args.wide or args.pyrope:
        parser.error("--wide-top requires --wide and emits the DUT alone")
    top = (ROOT.parent / "core/pyrope2/WideSystem.prp").read_text()
    key = "words=512"
    if top.count(key) != 1:
        raise ValueError("Unexpected WideSystem parameter declaration")
    print(top.replace(key, key.replace("512", str(words))), end="")
    raise SystemExit
if args.pyrope:
    import edge_trace
    if not (args.wide and args.trace):
        parser.error("--pyrope requires --wide --trace")
    edge_trace.emit(images, args.no_stalls, words)
    raise SystemExit
enables = 'fetchEnable=1; dataEnable=1;' if args.no_stalls else 'fetchEnable=(i%4)!=0; dataEnable=(i%8)>=3;'
module = 'WideSystem' if args.wide else 'XSSystem'
present = 'dut.occupancy!=0' if args.wide else "1'b1"
trace = ''
if args.trace:
    count = 'dut.retired' if args.wide else 'dut.commit'
    lane_pc = 'dut.pcs[lane*64+:64]' if args.wide else 'pc'
    mask = 'dut.issued' if args.wide else 'dut.commit'
    trace = f'''
        if (^( {count} ) === 1'bx || trap===1'bx) $fatal(1,"unknown retirement status");
        $write("TRACE,%s,%0d,%0d,",name,i,{count});
        for (lane=0;lane<{count};lane=lane+1) begin
          if (lane>0) $write("|");
          $write("%h",{lane_pc});
        end
        $display(",%0h,%0d,%0h",{mask},trap,trap ? cause : 64'b0);'''

print('''module Bench;
  reg clock=0, reset=1, run=0, load=0, fetchEnable=0, dataEnable=0;
  reg FAULTWIDTH injectFault=0;
  reg [HOST_MSB:0] slot=0;
  reg [63:0] word=0;
  wire [63:0] pc, cause, tval, readback;
  wire [7:0] vstart;
  wire request, store, trap;
  reg served, finished;
  integer i, lane;
  MODULE dut(.clock, .reset, .run, .load, .fetchEnable, .dataEnable, .injectFault,PROBE
               .slot, .word, .pc, .cause, .tval, .readback, .vstart, .request, .store, .trap);
  task step;
    begin #3 clock=1; #2 clock=0; #1; end
  endtask
  task execute(input string name, input recover, input integer skip);
    begin
      load=0; run=1; served=0; finished=0;
      // Include the 8192-cycle LLC directory sweep.
      for (i=0; i<11264 && !finished; i=i+1) begin
        ENABLES
        #1;
        if (PRESENT && pc=='h80000100) served=1;
        injectFault=recover && !served && request && !store ? FAULTMASK : 0;
        #1;
TRACE
        if (trap) begin
          if (cause==5 && tval!==64'h80000408) $fatal(1,"wrong fault byte %h",tval);
          if (cause==3) begin
            if (skip == 0) finished=1;
            else skip=skip-1;
          end
          else if (!recover || (cause!=2 && cause!=5))
            $fatal(1,"unexpected trap pc=%h cause=%h tval=%h",pc,cause,tval);
        end
        step;
      end
      if (!finished) $fatal(1,"timeout pc=%h",pc);
      run=0; injectFault=0;
    end
  endtask
  initial begin'''.replace('MODULE', module)
    .replace('HOST_MSB', str(words.bit_length() - 2))
    .replace('FAULTWIDTH', '[15:0]' if args.wide else '')
    .replace('FAULTMASK', "(16'h0100 >> (4*vstart))" if args.wide else "(vstart==2)").replace('PROBE', ".probe(1'b0),.probeKey(58'b0)," if args.wide else '').replace('PRESENT', present).replace('TRACE', trace).replace('ENABLES', enables))
for path in images:
    name = path.stem
    print(f'    $display("Starting {name}");')
    print('    reset=1; step; reset=0; load=1; word=0;')
    # Speculative fetch may read past the image. Clear the entire SRAM per boot.
    print(f'    for (i=0;i<{words};i=i+1) begin slot=i; step; end')
    data = bytes.fromhex(path.read_text())
    if name == 'partial':
        print('    slot=136; word=0; step; slot=137; step;')
    for i in range(0, len(data), 8):
        value = int.from_bytes(data[i:i+8], 'little')
        print(f"    slot={i//8}; word=64'h{value:x}; step;")
    print(f"    execute(\"{name}\",{int(name in ('machine', 'machineFirst'))}, {4 if name == 'machineTriggers' else 0});")
    for i, word in enumerate(path.with_suffix('.sig').read_text().split()):
        expected = 16 if word == 'VLENB' else int(word, 16)
        print(f"    slot={128+i}; #2; if (readback !== 64'h{expected:x})")
        print(f'      $fatal(1,"{name} signature word {i}, expected {expected:x}, got %h",readback);')
    print(f'    $display("PASS {name}");')
print('''    $finish;
  end
endmodule''')
