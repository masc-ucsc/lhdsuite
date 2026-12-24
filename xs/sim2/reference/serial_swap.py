"""Swap the CSR request and response control and the vector configuration FU."""
from pathlib import Path
import re
import subprocess

from lsu_swap import pull_wire, replace

BLOCKS = ('CSR', 'NewCSR', 'VSetUnit', 'VSetFuncUnit')


def access(text):
    text = replace(text, r"^  reg +\[1:0\] +state;", "")
    text = replace(text, r"^      state <= 2'h0;", "")
    text = replace(text, r"^      if \(io_in_ready_0\) begin.*?^        state <= 2'h0;", "")
    text = re.sub(r"^        state = [^;]+;", "", text, flags=re.M)
    text = pull_wire(pull_wire(text, "io_in_ready_0"), "waitIMSICValid")
    text = replace(text, r"^  assign io_out_valid = [^;]*;", "")
    if re.search(r"\bstate\b", text):
        raise ValueError("unexpected reference to CSR state")
    return text, dict(clock="clock", reset="reset", valid="io_in_valid", ready="io_out_ready",
                      killed="io_in_bits_redirectFlush", external="asyncAccess", arrived="fromAIA_rdata_valid",
                      accept="io_in_ready_0", reply="io_out_valid", bypass="waitIMSICValid")


def writeback(text):
    text = replace(text, r"^  wire +outDelayValid_0 =.*?^  wire +io_out_valid_0 =[^;]+;", "  wire io_out_valid_0;")
    text = replace(text, r"^  wire +_outDelayValid_1_sameEntry_T =.*?(?=^  always @)", "")
    text = replace(text, r"^      outDelayValid_1_REG <=\s+outDelayValid_0.*?(?=^    end)", "")
    text = replace(text, r"^    if \(outDelayValid_0\) begin.*?^    if \(outDelayValid_1_REG\) begin.*?^    end", "")
    text = re.sub(r"^ +outDelay(?:RobIdx|Valid)_\w+ <?= [^;]+;", "", text, flags=re.M)
    if "outDelay" in text:
        raise ValueError("unexpected CSR response register")
    pins = dict(clock="clock", reset="reset", valid="_csrMod_io_out_valid", xret="isXRetReg",
                flush="io_flush_valid", inclusive="io_flush_bits_level", done="io_out_valid_0")
    for name, root in [('position', 'robIdxReg_'), ('boundary', 'io_flush_bits_robIdx_')]:
        for key, field in [('flag','flag'), ('row','value'), ('former','isFormer')]:
            pins[name+'.'+key] = root+field
    return text, pins


def vector(text, interface):
    ports, _, _ = interface(text, "VSetFuncUnit")
    pins = dict(oldSew="in_oldVType_bits_vsew", oldLmul="in_oldVType_bits_vlmul", oldValid="in_oldVType_valid",
                rdZero="in_rdIsZero", rsZero="in_rs1IsZero", vill="in_vill", capacity="out_vlmax", length="out_vl",
                kind="{out_vtype_illegal, out_vtype_vma, out_vtype_vta, out_vtype_vsew, out_vtype_vlmul}")
    for prefix, valid, bits in [('vsetvlVType', 'regValid', 'regType'), ('vsetvliVType', 'immValid', 'immType'),
                                ('vsetivliVType', 'shortValid', 'shortType'), ('readVl', 'readVl', 'saved'),
                                ('vlFromGp', 'gpValid', 'gp'), ('vlFromImm', 'immediateValid', 'immediate'),
                                ('vlFromVl', 'retain', 'prior')]:
        pins[valid] = f'in_{prefix}_valid'
        pins[bits] = f'in_{prefix}_bits'
    return ports+'\nendmodule\n', pins


def emit(block, work, rtl, lhd, interface, write_swap):
    stock = (rtl/f'{block}.sv').read_text()
    if block == 'VSetUnit':
        body = emit('VSetFuncUnit', work, rtl, lhd, interface, write_swap).read_text()
        return write_swap(work/'VSetUnitLinked.sv', rtl, body+'\n'+stock)
    if block == 'VSetFuncUnit':
        name = block
        text, pins = vector(stock, interface)
    elif block == 'CSR':
        name = 'CsrWriteback'
        text, pins = writeback(stock)
    else:
        name = 'CsrAccess'
        text, pins = access(stock)
    src = Path(__file__).resolve().parents[2]/'backend'/'pyrope2'/f'{name}.prp'
    path = work/f'{block}.v'
    subprocess.run([lhd, 'compile', src, '--workdir', work/f'compile_{block}', '--emit', path, '--diag-fmt', 'pretty'], check=True)
    body = path.read_text()
    _, inputs, outputs = interface(body, name)
    if pins.keys() != inputs.keys() | outputs.keys():
        raise ValueError(pins.keys() ^ (inputs.keys() | outputs.keys()))
    target = 'XsPrp'+name
    body = body.replace(f'module {name}(', f'module {target}(', 1)
    conn = ',\n'.join(f'    .\\{k} ({v})' for k, v in pins.items())
    text = text.replace("endmodule", f"  {target} control(\n{conn}\n  );\nendmodule", 1)
    if block == 'CSR':
        body += '\n'+emit('NewCSR', work, rtl, lhd, interface, write_swap).read_text()
    output = "CSRLinked" if block == "CSR" else block
    return write_swap(work/f'{output}.sv', rtl, body+'\n'+text)
