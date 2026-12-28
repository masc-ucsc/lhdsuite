"""Exercise all way lookup payloads, refill updates and rollback against stock RTL."""
import argparse
from pathlib import Path
import subprocess

XS = Path(__file__).resolve().parents[2]


def bench():
    ref, dut, decl, check, stim = [], [], [], [], []

    def port(name, pin, width=1, drive=None, when=None):
        var = name.replace('.', '_')
        pv = ('\\' + name + ' ') if '.' in name else name
        decl.append(f'logic [{width-1}:0] {var};')
        dut.append(f'.{pv}({var})')
        if when:
            decl.append(f'wire [{width-1}:0] gold_{var};')
            if pin:
                ref.append(f'.io_{pin}(gold_{var})')
            check.append(f'if (({when}) && {var} !== gold_{var}) $fatal(1,"t=%d {var}=%h gold=%h", t,{var},gold_{var});')
        else:
            if pin:
                ref.append(f'.io_{pin}({var})')
            stim.append(f'{var} = {drive or "{$urandom,$urandom}"};')

    for name, pin in [('valid', 'toMainPipe_valid'), ('dual', 'toMainPipe_bits_wayLookupInfo_1_valid'), ('ready', 'write_ready')]:
        port(name, pin, when="1'b1")
    port('flush','flush',drive='t%149==0 || $urandom_range(250)==0')
    port('redirect','flushFromBpu_s3_valid',drive='!flush && t%41==0 && valid')
    port('cut',None,7)
    ref += ['.io_flushFromBpu_s3_bits_value(cut[5:0])','.io_flushFromBpu_s3_bits_flag(cut[6])']
    port('offer','write_valid',drive='!redirect && !flush && $urandom_range(5)!=0')
    port('pair','write_bits_blocks_1_valid')
    port('take','toMainPipe_ready',drive='!redirect && $urandom_range(2)!=0')
    port('both','fromMainPipe_realTwoFetchValid',drive='dual && $urandom_range(2)!=0')
    for field, pin, size in [('block','blkPAddr',42),('index','vSetIdx',8),('ways','waymask',4),
                             ('mapping','maybeRvcMap',32),('corrupt','corrupt',1),('valid','valid',1)]:
        drive={'index':'$urandom_range(7)', 'block':'$urandom_range(255)', 'ways':'1 << $urandom_range(3)',
               'corrupt':'$urandom_range(15)==0'}.get(field)
        port('refill.'+field, 'update_valid' if field=='valid' else 'update_bits_'+pin, size, drive)
    fields = [('first','vSetIdx_0',8),('second','vSetIdx_1',8),('pc','debug_startVAddr_addr',49),
              ('mmio','isMmio',1),('pbmt','itlbPbmt',2),('tag','pTag',36)]
    for i in range(2):
        fields += [(f'lines.{i}.{a}',f'{b}_{i}',w) for a,b,w in [('ways','waymask',4),('mapping','maybeRvcMap',32),('parity','metaCodes',1)]]
    for i in range(2):
        src = f'write_bits_blocks_{i}_bits_'
        dst = f'toMainPipe_bits_wayLookupInfo_{i}_bits_'
        gate = 'valid' if not i else 'valid && dual'
        for f, pin, size in fields:
            drive = '$urandom_range(7)' if f in ('first','second') else '$urandom_range(3)' if f=='tag' else None
            port(f'entries.{i}.'+f, src+'entry_'+pin, size, drive)
            if i and f in ('tag', 'pbmt'):  # Pruned from the stock second output
                continue
            port(f'out.{i}.'+f, dst+'entry_'+pin, size, when=gate)
        port(f'entries.{i}.ptr',None,7)
        port(f'out.{i}.ptr',None,7,when=gate)
        for suffix, sl in [('flag','6'),('value','5:0')]:
            for part in ('ftqIdx_', 'entry_debug_ftqIdx_'):
                ref.append(f'.io_{src}{part}{suffix}(entries_{i}_ptr[{sl}])')
            ref.append(f'.io_{dst}entry_debug_ftqIdx_{suffix}(gold_out_{i}_ptr[{sl}])')
        for f, pin, size in [('fault','itlbException_value',3),('guest','gpAddr_addr',55),('nonLeaf','isForVSnonLeafPTE',1)]:
            if i==0:
                port('fault.'+f,'write_bits_exceptionEntry_'+pin,size,'$urandom_range(47)==0' if f=='fault' else None)
            port(f'errors.{i}.'+f,dst+'exceptionEntry_'+pin,size,when=gate)
    return f"""module WayTest;
bit clock,reset=1;
int pairs=0, stalls=0, faults=0, pops=0, full=0;
wire [5:0] occupancy;
{chr(10).join(decl)}
ICacheWayLookup gold(.clock,.reset,{','.join(ref)});
WayPort impl(.clock,.reset,.occupancy,{','.join(dut)});
initial begin
  #1;clock=1;#1;clock=0;reset=0;
  for (int t=0;t<32768;t++) begin
    {chr(10).join(stim)}
    #1;
    both &= dual;
    #1;
    {chr(10).join(check)}
    if (valid && take) pops++;
    if (valid && take && both) pairs++;
    if (!valid && !flush && occupancy!=0) stalls++;
    if (offer && ready && fault_fault!=0) faults++;
    if (occupancy==32) full++;
    clock=1;#1;clock=0;#1;
  end
  if (pairs==0 || stalls==0 || faults==0 || full==0) $fatal(1,"coverage");
  $display("PASS 32768 cycles, %d reads, %d pairs, %d stalls, %d exceptions, %d full",pops,pairs,stalls,faults,full);
  $finish;
end
endmodule
"""


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rtl',type=Path)
    p.add_argument('work',type=Path)
    p.add_argument('--lhd',default='lhd')
    a=p.parse_args()
    w=a.work.resolve()
    w.mkdir(parents=True,exist_ok=True)
    subprocess.run([a.lhd,'compile',XS/'cache/pyrope2/ICacheWayLookup.prp','--top','ICacheWayLookup.ICacheWayLookup',
                    '--workdir',w/'w','--emit-dir',f'verilog:{w}/v/'],check=True)
    sv=(w/'v/ICacheWayLookup.ICacheWayLookup.v').read_text()
    (w/'WayPort.v').write_text(sv.replace('module ICacheWayLookup(', 'module WayPort('))
    (w/'tb.sv').write_text(bench())
    subprocess.run(['verilator','--binary','--timing','-j','6','-DSYNTHESIS','-Wno-fatal','-Wno-WIDTH',
                    '--Mdir',w/'obj','--top-module','WayTest',w/'tb.sv',w/'WayPort.v',a.rtl/'ICacheWayLookup.sv',
                    *(w/'v').glob('ICacheWayLookup.Pointers*.v')],check=True)
    subprocess.run([w/'obj/VWayTest'],check=True)
