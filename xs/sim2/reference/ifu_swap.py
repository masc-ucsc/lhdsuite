"""Build and replay the DefaultConfig IFU interface, without changing the stock sources."""
import argparse
import random
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess


@dataclass(frozen=True)
class Pin:
    width: int
    offset: int

    def get(self, word):
        return word >> self.offset & ((1 << self.width) - 1)


def interface(text, block="Ifu"):
    match = re.search(rf'^module {block}\(.*?^\);', text, re.M | re.S)
    if not match:
        raise ValueError(f'Missing module header for {block}')
    header = match[0]
    inputs, outputs = {}, {}
    for line in header.splitlines()[1:-1]:
        port = re.fullmatch(r'\s*,?(input|output)\s+(?:reg\s+)?(?:\[(\d+):0\]\s+)?\\?([\w.]+),?\s*', line)
        if not port:
            raise ValueError(f"Unsupported {block} port declaration {line!r}")
        direction, msb, name = port.groups()
        pins = inputs if direction == 'input' else outputs
        if name in pins:
            raise ValueError(name)
        pins[name] = Pin(int(msb or 0)+1, sum(p.width for p in pins.values()))
    return header, inputs, outputs


IC = 'io_fromICache_'
REQ = IC + 'req_bits_'
IB = 'io_toIBuffer_bits_'
WB = 'io_toFtq_wbRedirect_bits_'
FT = 'io_fromFtq_flushFromBpu_s3_'
TR = 'io_frontendTrigger_'
GP = 'io_toBackend_gpAddrMem_'
BUS = 'io_toUncache_req_'
RESP = 'io_fromUncache_resp_bits_'


def probes():
    """SimTop's LogPerfEndpoint observes the live instruction boundary checker."""
    lines = ["  if (1) begin : instrBoundary", "    wire data_0_probe = ~impl.carry;"]
    prev = "data_0_probe"
    for i in range(1, 32):
        lines.extend([
            f"    wire boundary_{i}_probe = impl.boundary.marks.ends[{i-1}];",
            f"    wire boundDiff_{i}_probe = ~{prev} | {REQ}maybeRvcMap[{i-1}];",
            f"    wire _GEN_{i-1} = {IC}req_valid & (boundary_{i}_probe != boundDiff_{i}_probe);",
        ])
        prev = f"boundDiff_{i}_probe"
    return lines + ["  end"]


def adapter(stock, generated, block="Ifu"):
    """Translate the Chisel flattened pins to Pyrope records and packed arrays."""
    header, orig_in, orig_out = interface(stock, block)
    _, new_in, new_out = interface(generated, block)
    used = set()
    wires = []
    conns = []

    def join(*pins):
        return '{' + ', '.join(pins) + '}'

    def bind(key, expr):
        names = re.findall(r'\b(?:io_\w+|clock|reset)\b', expr)
        used.update(names)
        pin = new_in.pop(key, None)
        original = orig_in
        if pin is None:
            pin = new_out.pop(key)
            original = orig_out
        if names and not all(name in original for name in names):
            raise ValueError((key, expr))
        if names and '[' not in expr:
            width = sum(original[name].width for name in names)
            width += sum(map(int, re.findall(r"(\d+)'b0", expr)))
            if pin.width != width:
                raise ValueError(f"{key} needs {pin.width} bits, {expr} has {width}")
        conns.append(f'    .\\{key} ({expr})')

    def pair(prefix):
        return join(prefix+'flag', prefix+'value')

    def fields(prefix, root, mapping):
        for key, suffix in mapping.items():
            bind(prefix+key, root+suffix)

    for key in ('clock', 'reset'):
        bind(key, key)
    if block in ("Ifu", "IfuUncacheUnit"):
        bind('beat.valid', 'io_fromUncache_resp_valid')
        fields('beat.', RESP, dict(bits='data', corrupt='corrupt', denied='denied', resend='needResend'))
    if block in ("Ifu", "FrontendTrigger"):
        fields('csr.', TR, dict(debugMode='debugMode', canRaise='triggerCanRaiseBpExp', update='tUpdate_valid',
                                index='tUpdate_bits_addr'))
        bind('csr.enable', join(*(TR+f'tEnableVec_{i}' for i in reversed(range(4)))))
        data = TR+'tUpdate_bits_tdata_'
        bind('csr.data.address', data+'tdata2[49:0]')
        bind('csr.data.mode', join("2'b0", data+'matchType'))
        bind('csr.data.timing', "1'b0")
        fields('csr.data.', data, dict(chain='chain', select='select', action='action'))
    if block == "FrontendTrigger":
        bind("pc", join(*(join(f"io_pc_{i}_addr", "1'b0") for i in reversed(range(36)))))
        bind("actions", join(*(f"io_triggered_{i}" for i in reversed(range(36)))))
    elif block == "IfuUncacheUnit":
        fields("", "io_", dict(first="isFirstInstr", stall="ifuStall", flush="flush", empty="pipelineEmpty",
                               valid="req_valid", ready="req_ready", accept="toUncache_req_ready"))
        fields("req.", "io_req_bits_", dict(address="paddr_addr", mmio="isMmio", pbmt="pbmt"))
        bind("response.valid", "io_resp_valid")
        fields("response.", "io_resp_bits_", dict(bits="uncacheData", exception="exception_value", resend="needResend"))
        fields("", BUS, dict(send="valid", address="bits_addr_addr", memory="bits_memBackTypeMM", nc="bits_memPageTypeNC"))
    else:
        bind('redirect', 'io_fromFtq_redirect_valid')
        bind('override', FT+'valid')
        bind('overrideTag', pair(FT+'bits_'))
        bind('valid', IC+'req_valid')
        bind('ready', IC+'req_ready')
        fields('', REQ, dict(firstRange='firstRange', totalRange='totalRange', maybe='maybeRvcMap',
                             firstSize='info_0_size', dual='info_1_valid'))
        for i in range(2):
            root = REQ + f'info_{i}_'
            key = f'blocks.{i}.'
            bind(key+'pc', join(root+'startVAddr_addr', "1'b0"))
            bind(key+'tag', pair(root+'ftqIdx_'))
            fields(key, root, dict(data='data', taken='takenCfiOffset_valid', end='takenCfiOffset_bits'))
            meta = root+'icacheMeta_'
            fields(key, meta, dict(exception='exception_value', guest='gpAddr_addr', nonLeaf='isForVSnonLeafPTE'))
            for member, suffix in dict(mmio='pmpMmio', physical='pAddr_addr', backend='isBackendException',
                                       satp='hasSatpFlush', pbmt='itlbPbmt').items():
                bind(key+member, meta+suffix if i == 0 else "'0")
        bind('corrupt', join(*(IC+f'corrupt_{i}_{j}' for i in (1, 0) for j in (1, 0))))
        fields('hits.', IC+'perf_', dict(first='hits_0', second='hits_1', both='isDoubleLine'))
        bind('accept', 'io_toIBuffer_ready')
        bind('empty', 'io_pipelineEmpty')
        bind('fsOff', 'io_csrFsIsOff')
        bind('busReady', BUS+'ready')
        bind('wb.valid', 'io_toFtq_wbRedirect_valid')
        bind('wb.tag', pair(WB+'ftqIdx_'))
        fields('wb.', WB, dict(train='canTrain', pc='pc', taken='taken', mispred='isMisPred',
                               offset='ftqOffset', rvc='isRVC', kind='attribute_branchType',
                               ras='attribute_rasAction', target='target'))
        fields('', BUS, dict(request='valid', address='bits_addr_addr', memory='bits_memBackTypeMM', nc='bits_memPageTypeNC'))
        fields('', GP, dict(gpWrite='wen', gpIndex='waddr', gpAddr='wdata_gpaddr', nonLeaf='wdata_isForVSnonLeafPTE'))
        bind('present', 'io_toIBuffer_valid')
        bind('ptr', pair(IB+'prevIBufEnqPtr_'))
        fields('', IB, dict(prior='prevInstrCount', mask='valid', enq='enqEnable', fault='exceptionType_value',
                            faultMask='exceptionMask', crossPage='exceptionCrossPage', satp='hasSatpFlush',
                            backend='isBackendException'))
        wires.append('  wire [12:0] eventsOut;')
        bind('perf', 'eventsOut')
        for j in range(13):
            name = f'io_perf_{j}_value'
            used.add(name)
            wires.append(f"  assign {name} = {{5'b0, eventsOut[{j}]}};")
        for i in range(36):
            key = f'entries.{i}.'
            fields(key, IB, dict(inst=f'instrs_{i}', rvc=f'isRvc_{i}', fold=f'foldpc_{i}',
                                 offset=f'instrEndOffset_{i}_offset', action=f'triggered_{i}', pc=f'pc_{i}_addr'))
            bind(key+'tag', pair(IB+f'ftqPtr_{i}_'))
            bind(key+'taken', IB+f'instrEndOffset_{i}_predTaken' if i < 35 else '')
    # The second size is retained solely by dontTouch. Slot 35 is padding.
    missing = (orig_in.keys() | orig_out.keys()) - used - {REQ+'info_1_size'}
    if missing or new_in or new_out:
        raise ValueError((missing, new_in.keys(), new_out.keys()))
    debug = probes() if block == "Ifu" else []
    return '\n'.join([header, *wires, f'  XsPrp{block}_{block} impl(', ',\n'.join(conns), '  );', *debug, 'endmodule', ''])


def namespace(text, block="Ifu"):
    # Only definition and instance type tokens are renamed. Preserve signals,
    # instance names, technology primitives and the public Chisel module name.
    modules = set(re.findall(r'^module (\w+)', text, re.M))

    def rename(m):
        return m[1] + (f'XsPrp{block}_' if m[2] in modules else '') + m[2]

    return re.sub(r'^([ \t]*(?:module )?)(\w+)(?=[ \t]+(?:#|\w)|\(|$)', rename, text, flags=re.M)


def word_count(pins):
    return (sum(p.width for p in pins.values()) + 31) // 32


def driver(inputs, outputs, block="Ifu"):
    ports = []
    for name, pin in inputs.items():
        value = 'clock' if name == 'clock' else f'stim[{pin.offset}+: {pin.width}]'
        ports.append(f'    .{name}({value})')
    taps = []
    for name, pin in outputs.items():
        if name.startswith("instrBoundary."):
            taps.append(f"  assign result[{pin.offset}] = dut.{name};")
            continue
        ports.append(f'    .{name}(result[{pin.offset}+: {pin.width}])')
    return f'''module Replay(input logic clock, input logic [{32*word_count(inputs)-1}:0] stim,
              output logic [{sum(p.width for p in outputs.values())-1}:0] result);
  {block} dut(
''' + ',\n'.join(ports) + '\n  );\n' + '\n'.join(taps) + '\nendmodule\n'


def build(folder, source, rtl, jobs, livehd):
    folder.mkdir(parents=True, exist_ok=True)
    work = folder.parent
    with (folder/'build.log').open('w') as log:
        subprocess.run(['verilator', '--cc', '--exe', '--build', '--top-module', 'Replay',
                        '--Mdir', str(folder), '-j', str(jobs), '-DSYNTHESIS',
                        '-Wno-fatal', '-I'+str(livehd/'tech/rtl'), '-y', str(rtl),
                        str(source), str(work/'Replay.sv'), str(Path(__file__).with_name('ifu_replay.cpp').resolve())],
                       check=True, stdout=log, stderr=subprocess.STDOUT)


def compare(outputs, reference, actual, block="Ifu"):
    """Apply only validity gates supplied by the reference. Always compare handshakes."""
    from collections import Counter
    import struct

    fmt = struct.Struct(f'<{4*word_count(outputs)}s')
    if not reference or len(reference) != len(actual) or len(reference) % fmt.size:
        raise ValueError(f'Incomplete capture: {len(reference)} and {len(actual)} bytes')

    metrics = Counter()
    unconditional = 0
    groups = Counter()
    lanes = Counter()
    lane_re = re.compile(IB+r'(?:instrs|isRvc|foldpc|instrEndOffset|triggered|pc|ftqPtr)_(\d+)')
    for name, pin in outputs.items():
        bits = ((1 << pin.width)-1) << pin.offset
        if block == "Ifu":
            if name.startswith(IB) and name != IB+'prevInstrCount':
                lane = lane_re.match(name)
                if lane:
                    lanes[int(lane[1])] |= bits
                else:
                    groups['io_toIBuffer_valid'] |= bits
                continue
            if name.startswith(WB):
                groups['io_toFtq_wbRedirect_valid'] |= bits
                continue
            if name.startswith(GP+'w') and name != GP+'wen':
                groups[GP+'wen'] |= bits
                continue
            if name.startswith(BUS+'bits_'):
                groups[BUS+'valid'] |= bits
                continue
        unconditional |= bits

    for cycle, ((a,), (b,)) in enumerate(zip(fmt.iter_unpack(reference), fmt.iter_unpack(actual))):
        if cycle < 4:
            continue
        expected, got = int.from_bytes(a, 'little'), int.from_bytes(b, 'little')
        metrics['cycles'] += 1
        mask = unconditional
        if block == "Ifu":
            for valid, fields in groups.items():
                if outputs[valid].get(expected):
                    mask |= fields
            metrics['redirects'] += outputs['io_toFtq_wbRedirect_valid'].get(expected)
            metrics['requests'] += outputs[BUS+'valid'].get(expected)
            if outputs['io_toIBuffer_valid'].get(expected):
                metrics['valid'] += 1
                metrics['exceptions'] += bool(outputs[IB+'exceptionType_value'].get(expected))
                active = outputs[IB+'valid'].get(expected) | outputs[IB+'enqEnable'].get(expected)
                while active:
                    mask |= lanes[active.bit_length()-1]
                    active &= ~(1 << (active.bit_length()-1))
        diff = (expected ^ got) & mask
        if diff:
            mismatch = [f'{name} {p.get(expected):#x} vs {p.get(got):#x}' for name, p in outputs.items() if p.get(diff)]
            raise ValueError(f'cycle {cycle}, stock vs Pyrope\n'+'\n'.join(mismatch[:15]))
    return dict(metrics)



def pack(pins, values):
    word = 0
    for name, value in values.items():
        p = pins[name]
        if not 0 <= value < (1 << p.width):
            raise ValueError((name, value))
        word |= value << p.offset
    return word.to_bytes(4 * word_count(pins), 'little')


def fetch(rng, tag, cycle):
    # Offset and size count halfwords. Data are read modulo one cache line.
    first = rng.randint(1, 32)
    second = rng.randint(0, 32-first) if rng.randrange(2) else 0
    io = rng.randrange(20) == 0
    if io:
        first, second = 1, 0
    values = {IC+'req_valid': 1, REQ+'firstRange': (1 << first)-1,
              REQ+'totalRange': (1 << (first+second))-1, REQ+'info_1_valid': int(second > 0),
              IC+'perf_hits_0': rng.randrange(2), IC+'perf_hits_1': rng.randrange(2),
              IC+'perf_isDoubleLine': rng.randrange(2)}
    mode = cycle % 8
    short = 0
    for j, size in enumerate((first, second)):
        root = REQ+f'info_{j}_'
        start = (0x80000000 >> 1) + rng.randrange(128)
        if cycle % 31 == 0:
            start = rng.getrandbits(50)
        if j and rng.randrange(2):
            start = (values[REQ+'info_0_startVAddr_addr'] + first) % (1 << 50)
        values[root+'startVAddr_addr'] = start
        values[root+'ftqIdx_value'] = (tag+j) % 64
        values[root+'ftqIdx_flag'] = (tag+j) // 64 % 2
        values[root+'takenCfiOffset_valid'] = int(bool(size and rng.randrange(4) == 0))
        values[root+'takenCfiOffset_bits'] = max(0, size-1)
        values[root+'size'] = size
        meta = root+'icacheMeta_'
        values[meta+'exception_value'] = rng.randint(1, 3) if size and rng.randrange(28) == 0 else 0
        values[meta+'gpAddr_addr'] = rng.getrandbits(55)
        values[meta+'isForVSnonLeafPTE'] = rng.randrange(2)
        if j == 0:
            values[meta+'isBackendException'] = int(rng.randrange(40) == 0)
            values[meta+'hasSatpFlush'] = int(rng.randrange(40) == 0)
            values[meta+'pmpMmio'] = int(io and rng.randrange(2))
            values[meta+'itlbPbmt'] = rng.randint(1, 2) if io else 0
            values[meta+'pAddr_addr'] = rng.getrandbits(47)
        data = 0
        for k in range(32):
            x = rng.getrandbits(16)
            if mode < 2:
                x = 1 if mode == 0 else (0x13 if k % 2 == 0 else 0)
            elif mode == 2:
                x = rng.choice((1, 0xa001, 0x8067, 0x8082, 0x8082, 0x6f, 0x63, 0x67))
            data |= x << (16*((start+k) % 32))
            if k < size and x & 3 != 3:
                short |= 1 << (k + (first if j else 0))
        values[root+'data'] = data
    values[REQ+'maybeRvcMap'] = short
    return values


def triggers(rng, cycle, values):
    for i in range(4):
        values[TR+f'tEnableVec_{i}'] = rng.randrange(2)
    values[TR+'debugMode'] = int(rng.randrange(9) == 0)
    values[TR+'triggerCanRaiseBpExp'] = rng.randrange(2)
    if cycle % 13 == 0:
        t = TR+'tUpdate_bits_tdata_'
        values[TR+'tUpdate_valid'] = 1
        values[TR+'tUpdate_bits_addr'] = rng.randrange(4)
        values[t+'matchType'] = rng.choice((0, 2, 3))
        values[t+'select'] = rng.randrange(2)
        values[t+'action'] = rng.randrange(2)
        values[t+'chain'] = int(values[TR+'tUpdate_bits_addr'] % 2 == 0 and rng.randrange(2))
        values[t+'tdata2'] = 0x80000000 + 2*rng.randrange(128)


def run(ref, inputs, outputs, cycles, seed, stimulus, golden, block="Ifu"):
    rng = random.Random(seed)
    held = None
    due = None
    tag = 0
    corruption = {}
    for cycle in range(cycles):
        values = {}
        if cycle < 4:
            values['reset'] = 1
        elif block == "Ifu":
            if held is None and rng.randrange(6):
                held = fetch(rng, tag, cycle)
            values.update(held or {})
            values.update(corruption)
            values['io_toIBuffer_ready'] = int(rng.randrange(5) != 0)
            values['io_fromFtq_redirect_valid'] = int(rng.randrange(33) == 0)
            values[FT+'valid'] = int(rng.randrange(19) == 0)
            values[FT+'bits_value'] = rng.randrange(64)
            values[FT+'bits_flag'] = rng.randrange(2)
            values['io_csrFsIsOff'] = rng.randrange(2)
            values['io_pipelineEmpty'] = rng.randrange(2)
            values[BUS+'ready'] = rng.randrange(2)
            if due == cycle:
                values['io_fromUncache_resp_valid'] = 1
                values[RESP+'data'] = rng.getrandbits(32)
                status = rng.randrange(8)
                for i, key in enumerate(('corrupt', 'denied', 'needResend')):
                    values[RESP+key] = int(i == status)
                values[RESP+'corrupt'] |= values[RESP+'denied']
                if status == 2:
                    values[RESP+'data'] |= 3
                due = None
            triggers(rng, cycle, values)
        elif block == "FrontendTrigger":
            triggers(rng, cycle, values)
            base = rng.choice((0x40000000 + rng.randrange(128), rng.getrandbits(49), (1 << 49)-8))
            for i in range(36):
                values[f"io_pc_{i}_addr"] = (base+i) % (1 << 49)
        else:
            values = {name: rng.getrandbits(p.width) for name,p in inputs.items() if name not in ("clock", "reset")}
            values["io_flush"] = int(rng.randrange(21) == 0)
            values[RESP+"corrupt"] |= values[RESP+"denied"]
        data = pack(inputs, values)
        ref.stdin.write(data)
        ref.stdin.flush()
        size = 4*word_count(outputs)
        reply = ref.stdout.read(size)
        if len(reply) != size:
            raise RuntimeError(f'stock IFU stopped at {cycle}')
        result = int.from_bytes(reply, 'little')
        stimulus.write(data)
        golden.write(reply)
        if block != "Ifu":
            continue
        if held and outputs[IC+'req_ready'].get(result):
            tag += 1 + held[REQ+'info_1_valid']
            held = None
            corruption = {IC+f'corrupt_{i}_{j}': int(rng.randrange(80) == 0) for i in range(2) for j in range(2)}
        if values.get('io_fromFtq_redirect_valid'):
            due = None
        elif outputs[BUS+'valid'].get(result) and values[BUS+'ready']:
            due = cycle+rng.randint(1, 7)


def standalone(generated, block, livehd):
    """Include only the memory primitives referenced by the generated RTL."""
    def include(match):
        return (livehd/"tech/rtl"/match[1]).read_text()
    pattern = r'^`include "(cgen_memory_\w+\.v)"[ \t]*$'
    return re.sub(pattern, include, namespace(generated, block), flags=re.M)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rtl", type=Path, help="directory containing DefaultConfig Ifu.sv and its dependencies")
    parser.add_argument("work", type=Path, help="separate output directory for the replacement and both simulations")
    parser.add_argument("--livehd", type=Path, required=True)
    parser.add_argument("--lhd", type=Path)
    parser.add_argument("--cycles", type=int, default=16384)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("-j", type=int, default=8)
    parser.add_argument("--emit-only", action="store_true")
    parser.add_argument("--block", choices=("Ifu", "IfuUncacheUnit", "FrontendTrigger"), default="Ifu")
    args = parser.parse_args()
    block = args.block
    rtl, work, livehd = (p.resolve() for p in (args.rtl, args.work, args.livehd))
    if rtl == work or args.cycles < 5 or args.j < 1:
        parser.error("use a separate work directory and at least five cycles and one job")
    work.mkdir(parents=True, exist_ok=True)
    lhd = args.lhd or livehd / "bazel-bin/lhd/lhd"
    src = Path(__file__).resolve().parents[2] / f"frontend/pyrope2/{block}.prp"
    verilog = work / f"{block}.v"
    subprocess.run([lhd, "compile", src, "--workdir", work/"compile", "--emit", verilog, "--diag-fmt", "pretty"], check=True)
    stock = (rtl/f"{block}.sv").read_text()
    generated = verilog.read_text()
    swap = work / f"{block}.sv"
    if swap.is_symlink() or (swap.exists() and swap.samefile(rtl/swap.name)):
        parser.error("the output must be separate from stock RTL")
    swap.write_text(standalone(generated, block, livehd) + "\n" + adapter(stock, generated, block))
    if args.emit_only:
        return
    _, inputs, outputs = interface(stock, block)
    if block == "Ifu":
        # Compare every hierarchical signal used by SimTop's boundary logger.
        offset = sum(pin.width for pin in outputs.values())
        for line in probes():
            if line.strip().startswith("wire "):
                outputs["instrBoundary." + line.split()[1]] = Pin(1, offset)
                offset += 1
    (work/"Replay.sv").write_text(driver(inputs, outputs, block))
    build(work/"reference", rtl/f"{block}.sv", rtl, args.j, livehd)
    build(work/"candidate", swap, livehd/"tech/rtl", args.j, livehd)
    replay(work, inputs, outputs, block, args.cycles, args.seed)


def replay(work, inputs, outputs, block, cycles, seed):
    with (work/"inputs").open("wb") as stim, (work/"golden").open("wb") as golden:
        with subprocess.Popen([work/"reference/VReplay"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as ref:
            run(ref, inputs, outputs, cycles, seed, stim, golden, block)
            ref.stdin.close()
            if ref.wait():
                raise RuntimeError("stock replay failed")
    with (work/"inputs").open("rb") as stim, (work/"observed").open("wb") as observed:
        subprocess.run([work/"candidate/VReplay"], stdin=stim, stdout=observed, check=True)
    print(compare(outputs, (work/"golden").read_bytes(), (work/"observed").read_bytes(), block))


if __name__ == "__main__":
    main()
