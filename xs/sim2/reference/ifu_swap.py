"""Build and replay the DefaultConfig frontend and cache interfaces, without changing the stock sources."""
import argparse
import random
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess

import ibuffer_swap
import ftq_swap
import icache_swap
import icache_arrays
import cache_pipe_swap
import cache_hierarchy
import lsu_swap
import serial_swap
import miss_entry_swap
import directory_swap
import l2_storage_swap
import prefetch_swap
import resolve_swap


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
        if key not in orig_in or (block in icache_arrays.ARRAYS and key == 'reset'):
            continue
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
    if block.startswith('DCacheEccDetect'):
        fields('', 'io_', {key: key for key in ('encoded', 'valid', 'correctable', 'uncorrectable', 'errorMask')})
    elif block == 'DCacheEccCorrect':
        bind('tagEnable', 'io_tagEnable')
        for key in ('tag', 'tagErrorMask', 'correctedTag', 'data', 'dataErrorMask', 'correctedData'):
            lanes = 4 if 'tag' in key.lower() else 32
            bind(key, join(*(f'io_{key}_{i}' for i in reversed(range(lanes)))))
    elif block == "Directory":
        directory_swap.connect(stock, bind, fields, join, wires, used, orig_in)
    elif block == "CMOUnit":
        fields("", "io_", dict(valid="req_valid", opcode="req_bits_opcode", address="req_bits_address", accept="req_chanA_ready",
                              grant="resp_chanD_valid", denied="resp_chanD_bits_denied", corrupt="resp_chanD_bits_corrupt",
                              ready="resp_to_lsq_ready", sleep="wfi_wfiReq", available="req_ready", send="req_chanA_valid",
                              command="req_chanA_bits_opcode", target="req_chanA_bits_address", receive="resp_chanD_ready",
                              response="resp_to_lsq_valid", reject="resp_to_lsq_bits_denied", poison="resp_to_lsq_bits_corrupt",
                              safe="wfi_wfiSafe"))
        if "io_channel_sel" in orig_out:
            bind("channel", "io_channel_sel")
        else:
            bind("channel", "")
    elif block == "MSHRSelector":
        bind('idle', join("1'b0", *(f'io_idle_{i}' for i in reversed(range(15)))))
        bind('chosen', 'io_out_bits')
    elif block == "SourceB":
        fields('', 'io_', dict(ready='sourceB_ready', issue='sourceB_valid', accept='task_ready', valid='task_valid'))
        fields('', 'io_sourceB_bits_', {k: k for k in ('opcode', 'param', 'address', 'data')})
        fields('req.', 'io_task_bits_', dict(opcode='opcode', param='param', alias='alias', index='set', tag='tag'))
        for i in range(16):
            fields(f'grant.{i}.', f'io_grantStatus_{i}_', dict(valid='valid', index='set', tag='tag'))
    elif block == "MissEntry":
        miss_entry_swap.connect(bind, fields, join, wires, used)
    elif block == "DataStorage":
        l2_storage_swap.connect(stock, bind, fields, wires, used)
    elif block in icache_arrays.ARRAYS:
        icache_arrays.connect(block, stock, bind, fields, join, wires, used)
    elif block in ("ICachePrefetchPipe", "ICacheMainPipe"):
        (cache_pipe_swap.prefetch if block == "ICachePrefetchPipe" else cache_pipe_swap.demand)(bind, fields, join, pair, wires, used)
        cache_pipe_swap.misses(bind, fields, block)
    elif block == "ICacheMissUnit":
        icache_swap.connect(bind, fields, join, wires, used)
    elif block == "Ftq":
        ftq_swap.connect(bind, fields, join, pair, wires, used, orig_out)
    elif block == "ResolveQueue":
        resolve_swap.connect(bind, fields, join, pair, wires)
    elif block == "PrefetchQueue":
        prefetch_swap.connect(bind, fields, join, wires)
    elif block == "IBuffer":
        ibuffer_swap.connect(bind, fields, join, pair, wires, used)
    elif block == "FrontendTrigger":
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
    if missing or new_in or new_out or used - orig_in.keys() - orig_out.keys():
        raise ValueError((missing, used - orig_in.keys() - orig_out.keys(), new_in.keys(), new_out.keys()))
    debug = probes() if block == "Ifu" else []
    return '\n'.join([header, *wires, f'  XsPrp{block}_{block} impl(', ',\n'.join(conns), '  );', *debug, 'endmodule', ''])


def namespace(text, block="Ifu"):
    # Only definition and instance type tokens are renamed. Preserve signals,
    # instance names, technology primitives and the public Chisel module name.
    # LHD escapes SystemVerilog keywords such as "packed". Keep the
    # leading backslash and the whitespace that terminates the identifier.
    identifier = r'(?:\\\S+|[\w$]+)'
    # A namespaced primitive needs its own include guard across combined emit files.
    text = re.sub(r"\bLIVEHD_CGEN_MEMORY_\w+_DEFINED\b", lambda m: block + "_" + m[0], text)
    modules = set(re.findall(r'^module (' + identifier + ')', text, re.M))

    def rename(m):
        token = m[2]
        if token in modules:
            escape = '\\' if token.startswith('\\') else ''
            token = escape + f'XsPrp{block}_' + token[len(escape):]
        return m[1] + token

    return re.sub(r'^([ \t]*(?:module )?)(' + identifier + r')(?=[ \t]+(?:#|\w|\\|\()|\(|$)', rename, text, flags=re.M)


def word_count(pins):
    return (sum(p.width for p in pins.values()) + 31) // 32


def driver(inputs, outputs, block="Ifu"):
    ports = []
    for name, pin in inputs.items():
        value = 'clock' if name == 'clock' else f'stim[{pin.offset}+: {pin.width}]'
        ports.append(f'    .{name}({value})')
    taps = []
    for name, pin in outputs.items():
        if name.startswith(("banks_", "arrays_", "tagArray.", "metaArray.", "origin_bit_opt.", "replacer_sram_opt.")):
            taps.append(f"  assign result[{pin.offset}+: {pin.width}] = dut.{name};")
            continue
        if name.startswith(("instrBoundary.", "_perf_", "_GEN", "prefetchQueue.", "resolveQueue.")):
            path = ""
            if block == "FetchPath":
                path = "fetch." if name.startswith("instrBoundary.") else "queue."
            taps.append(f"  assign result[{pin.offset}] = dut.{path}{name};")
            continue
        ports.append(f'    .{name}(result[{pin.offset}+: {pin.width}])')
    # Python exchanges whole 32-bit words. Even a 16-bit selector must
    # produce four bytes per step to match sizeof(model.result) in C++.
    bits = sum(p.width for p in outputs.values())
    width = 32*word_count(outputs)
    if bits < width:
        taps.append(f"  assign result[{width-1}:{bits}] = '0;")
    return f'''module Replay(input logic clock, input logic [{32*word_count(inputs)-1}:0] stim,
              output logic [{width-1}:0] result);
  {block} dut(
''' + ',\n'.join(ports) + '\n  );\n' + '\n'.join(taps) + '\nendmodule\n'


def build(folder, source, rtl, jobs, livehd, extra=()):
    folder.mkdir(parents=True, exist_ok=True)
    work = folder.parent
    with (folder/'build.log').open('w') as log:
        subprocess.run(['verilator', '--cc', '--exe', '--build', '--top-module', 'Replay',
                        '--Mdir', str(folder), '-j', str(jobs), '-DSYNTHESIS',
                        '-Wno-fatal', '-I'+str(livehd/'tech/rtl'), '-y', str(rtl),
                        str(source), *map(str, extra), str(work/'Replay.sv'), str(Path(__file__).with_name('ifu_replay.cpp').resolve())],
                       check=True, stdout=log, stderr=subprocess.STDOUT)


def compare(outputs, reference, actual, block="Ifu"):
    """Apply only validity gates supplied by the reference. Always compare handshakes."""
    from collections import Counter
    import struct

    fmt = struct.Struct(f'<{4*word_count(outputs)}s')
    if not reference or len(reference) != len(actual) or len(reference) % fmt.size:
        raise ValueError(f'Incomplete capture: {len(reference)} and {len(actual)} bytes')

    metrics = Counter()
    activity = {n: p for n, p in outputs.items() if n.endswith('_valid') and 'bits_' not in n
                and not re.search(r'_(?:msInfo|msStatus|pCrd)_[1-9]', n)} if block in (
                    "Directory", "CMOUnit", "MissEntry", "SourceB", "ICacheMainPipe", "ICachePrefetchPipe",
                    *serial_swap.BLOCKS, *lsu_swap.STAGES, *cache_hierarchy.ROOTS) else {}
    unconditional = 0
    groups = Counter()
    lanes = Counter()
    lane_re = re.compile(IB+r'(?:instrs|isRvc|foldpc|instrEndOffset|triggered|pc|ftqPtr)_(\d+)')
    for name, pin in outputs.items():
        bits = ((1 << pin.width)-1) << pin.offset
        if block in ("Ifu", "FetchPath"):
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
        if block in ("IBuffer", "FetchPath"):
            lane = re.match(r'io_out_([0-9]+)_bits_', name)
            if lane:
                groups[f'io_out_{lane[1]}_valid'] |= bits
                continue
        unconditional |= bits

    for cycle, ((a,), (b,)) in enumerate(zip(fmt.iter_unpack(reference), fmt.iter_unpack(actual))):
        if cycle < 4:
            continue
        expected, got = int.from_bytes(a, 'little'), int.from_bytes(b, 'little')
        metrics['cycles'] += 1
        for name, pin in activity.items():
            metrics[name] += pin.get(expected)
        mask = unconditional
        for valid, fields in groups.items():
            if outputs[valid].get(expected):
                mask |= fields
                if valid.startswith("io_out_"):
                    metrics['valid_lane_cycles'] += 1
        if block in ("Ifu", "FetchPath"):
            metrics['redirects'] += outputs['io_toFtq_wbRedirect_valid'].get(expected)
            metrics['requests'] += outputs[BUS+'valid'].get(expected)
            if outputs['io_toIBuffer_valid'].get(expected):
                metrics['valid'] += 1
                metrics['exceptions'] += bool(outputs[IB+'exceptionType_value'].get(expected))
                active = outputs[IB+'valid'].get(expected) | outputs[IB+'enqEnable'].get(expected)
                while active:
                    mask |= lanes[active.bit_length()-1]
                    active &= ~(1 << (active.bit_length()-1))
        if block == "PrefetchQueue" and outputs['io_deq_valid'].get(expected):
            count = outputs['io_deq_bits_numFdip'].get(expected)
            paired = outputs['io_deq_bits_twoPrefetchCase_value'].get(expected)
            key = 'software' if count == 0 else 'mixed' if paired and count == 1 else 'predicted'
            metrics[key] += 1
            metrics['pairs'] += bool(paired)
        if block == "ResolveQueue" and outputs['io_bpuTrain_valid'].get(expected):
            metrics['valid'] += 1
            metrics['branches'] += sum(outputs[resolve_swap.TRAIN+f'branches_{i}_valid'].get(expected) for i in range(8))
        if block == 'Ftq':
            metrics['training'] += outputs['io_toBpu_train_valid'].get(expected)
            metrics['prefetch'] += outputs['io_toICache_toPrefetch_valid'].get(expected)
        if block == "ICacheMissUnit":
            for name in ("resp_valid", "victim_req_valid", "metaWrite_req_valid", "resp_bits_corrupt"):
                metrics[name] += outputs["io_"+name].get(expected)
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
    if block == "ICache":
        traffic = cache_pipe_swap.FetchTraffic(rng)
    if block == "IBuffer":
        traffic = ibuffer_swap.Traffic(rng, inputs)
    if block == "ICacheMissUnit":
        traffic = icache_swap.Traffic(rng)
    if block == "DataStorage":
        traffic = l2_storage_swap.Traffic(rng)
    for cycle in range(cycles):
        values = {}
        if cycle < 4:
            if 'reset' in inputs:
                values['reset'] = 1
        elif block == "ICache":
            values = traffic.drive(cycle)
        elif block in serial_swap.BLOCKS:
            values = {n: rng.getrandbits(p.width) for n, p in inputs.items() if n not in ("clock", "reset")}
            if block == "CSR" and cycle % 3:
                values["io_flush_valid"] = 0
        elif block in ("LoadQueueReplay", "NewLoadUnit", "LoadUnitS2", "LoadUnitS3"):
            values = {n: rng.getrandbits(p.width) for n,p in inputs.items() if n not in ("clock", "reset")}
            values["io_redirect_valid"] = int(rng.randrange(29) == 0)
            if block == "LoadQueueReplay":
                for i in range(3):
                    req = f"io_enq_{i}_bits_"
                    values[req+"schedIndex"] %= 36
                    cause = rng.randrange(13)
                    for j in range(13):
                        values[req+f"rep_info_cause_{j}"] = int(j == cause)
            elif cycle % 3:
                for name in values:
                    if "exceptionVec" in name or "trigger" in name or name.endswith("kill"):
                        values[name] = 0
        elif block == "MSHRSelector":
            # The final idle bit drops out of the elaborated priority mux.
            values = {f'io_idle_{i}': ((cycle-4) >> i) & 1 for i in range(15)}
        elif block == "SourceB":
            values = {n: rng.getrandbits(p.width) for n, p in inputs.items() if n not in ("clock", "reset")}
            if cycle % 3:
                slot = f'io_grantStatus_{rng.randrange(16)}_'
                values[slot+'valid'] = 1
                for name in ('tag', 'set'):
                    values[slot+name] = values['io_task_bits_'+name]
        elif block in ("MissEntry", "CMOUnit", "Directory", *cache_hierarchy.ROOTS):
            values = {n: rng.getrandbits(p.width) for n,p in inputs.items() if n not in ("clock","reset")}
            for name in values:
                if name.startswith(("sigFromSrams", "boreChildrenBd_", "mbist", "dft_", "io_dft", "io_mbist")):
                    values[name] = 0
        elif block.startswith('DCacheEcc'):
            values = {n: rng.getrandbits(p.width) for n, p in inputs.items() if n not in ('clock', 'reset')}
            if block.startswith('DCacheEccDetect') and cycle % 2:
                # All single-bit positions plus pairs spanning parity and payload.
                width = inputs['io_encoded'].width
                bit = (cycle//2) % width
                values['io_valid'] = 1
                values['io_encoded'] = 1 << bit
                if (cycle//(2*width)) % 2:
                    values['io_encoded'] ^= 1 << rng.randrange(width)
        elif block in ("Ifu", "FetchPath"):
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
            if block == "FetchPath":
                values.pop('io_toIBuffer_ready')
                values['backendEmpty'] = values.pop('io_pipelineEmpty')
                ibuffer_swap.backend(rng, values, inputs)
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
        elif block == "DataStorage":
            values = traffic.drive()
        elif block in icache_arrays.ARRAYS:
            values = icache_arrays.traffic(rng, inputs, block)
        elif block in ("ICachePrefetchPipe", "ICacheMainPipe"):
            values = cache_pipe_swap.traffic(rng, inputs)
        elif block == "ICacheMissUnit":
            values = traffic.drive(cycle)
        elif block == "Ftq":
            # Independent port stress, including speculative overrides,
            # rather than a model of the surrounding CPU.
            values = {n: rng.getrandbits(p.width) for n, p in inputs.items() if n not in ('clock', 'reset')}
            for n, period in [('io_fromIfu_wbRedirect_valid', 29), ('io_fromBackend_redirect_valid', 17),
                              ('io_fromBpu_prediction_bits_s2Override', 13), ('io_fromBpu_prediction_bits_s3Override', 19)]:
                values[n] = int(not rng.randrange(period))
        elif block == "ResolveQueue":
            values = resolve_swap.traffic(rng, cycle, inputs)
        elif block == "PrefetchQueue":
            values = prefetch_swap.traffic(rng, cycle)
        elif block == "IBuffer":
            values = traffic.drive()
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
            raise RuntimeError(f'stock {block} stopped at {cycle}')
        result = int.from_bytes(reply, 'little')
        stimulus.write(data)
        golden.write(reply)
        if cycle >= 4 and block == "ICache":
            traffic.advance(cycle, values, outputs, result)
        if block == "ICacheMissUnit":
            traffic.advance(values, outputs, result)
        if block == "IBuffer":
            traffic.advance(values, outputs["io_in_ready"].get(result))
        if block not in ("Ifu", "FetchPath"):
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


def fetch_path(rtl):
    """Close the IFU/IBuffer handshake in hardware, observing both interfaces."""
    _, fi, fo = interface((rtl/'Ifu.sv').read_text())
    _, bi, bo = interface((rtl/'IBuffer.sv').read_text(), 'IBuffer')
    ports, nets, instances = [], [], []
    inputs, outputs = {}, {}

    def expose(name, pin, direction):
        table = inputs if direction == 'input' else outputs
        assert name not in inputs and name not in outputs
        table[name] = Pin(pin.width, sum(p.width for p in table.values()))
        width = f'[{pin.width-1}:0] ' if pin.width > 1 else ''
        ports.append(f'  {direction} {width}{name}')
        return name

    def add(block, name, conns):
        instances.append(f'  {block} {name}(\n    ' + ',\n    '.join(
            f'.{port}({expr})' for port, expr in conns.items()) + '\n  );')

    fetch_pins = {}
    for name, pin in fi.items():
        if name == 'io_toIBuffer_ready':
            fetch_pins[name] = 'io_in_ready'
        elif name == 'io_pipelineEmpty':
            expose('backendEmpty', pin, 'input')
            fetch_pins[name] = 'io_empty & priorEmpty & backendEmpty'
        else:
            fetch_pins[name] = expose(name, pin, 'input')
    for name, pin in fo.items():
        fetch_pins[name] = expose(name, pin, 'output')
    add('Ifu', 'fetch', fetch_pins)
    buffer_pins = {}
    for name, pin in bi.items():
        if name in ('clock', 'reset'):
            buffer_pins[name] = name
        elif name == 'io_flush':
            buffer_pins[name] = 'io_fromFtq_redirect_valid'
        elif name.startswith('io_in_'):
            wire = name.replace('io_in_', 'io_toIBuffer_', 1)
            if fo[wire].width != pin.width:
                raise ValueError(f'Incompatible IFU and IBuffer port {wire}')
            buffer_pins[name] = wire
        else:
            buffer_pins[name] = expose(name, pin, 'input')
    for name, pin in bo.items():
        alias = 'buffer_'+name if name in fo else name
        buffer_pins[name] = expose(alias, pin, 'output')
    add('IBuffer', 'queue', buffer_pins)
    nets.extend(['  reg priorEmpty;', '  always @(posedge clock) priorEmpty <= io_empty;'])
    wrapper = 'module FetchPath(\n' + ',\n'.join(ports) + '\n);\n'
    return wrapper + '\n'.join(nets+instances) + '\nendmodule\n', inputs, outputs


def write_swap(swap, rtl, content):
    if swap.is_symlink() or (swap.exists() and (rtl/swap.name).exists() and swap.samefile(rtl/swap.name)):
        raise ValueError("the output must be separate from stock RTL")
    swap.write_text(content)
    return swap


def emit_paths(work, rtl, livehd, lhd):
    """Generate the simultaneous SimTop substitutions for the four-bank configuration."""
    for block in ("ICacheMainPipe", "ICachePrefetchPipe", "ICacheMissUnit", "MissEntry",
                  "CMOUnit", "Directory", "DataStorage"):
        emit(block, work, rtl, livehd, lhd)
        if block not in ("Directory", "DataStorage"):
            continue
        # Share the bank-zero implementation. Each physical L2 bank has
        # its own MBIST widths and distinct names for the SRAM modules.
        module = "L2DirectoryPipe" if block == "Directory" else "L2DataPipe"
        body = (work/f"{block}.v").read_text().replace(f"module {module}(", f"module {block}(", 1)
        for bank in range(1, 4):
            variant = f"{block}_{bank}"
            stock = (rtl/f"{variant}.sv").read_text().replace(f"module {variant}(", f"module {block}(", 1)
            wrapper = adapter(stock, body, block).replace(f"module {block}(", f"module {variant}(", 1)
            write_swap(work/f"{variant}.sv", rtl, wrapper)


def emit(block, work, rtl, livehd, lhd, source_path=None):
    if block in serial_swap.BLOCKS:
        return serial_swap.emit(block, work, rtl, lhd, interface, write_swap)
    if block in lsu_swap.STAGES:
        return lsu_swap.emit(block, work, rtl, lhd, interface, write_swap, namespace)
    if block in cache_hierarchy.ROOTS:
        source, wrapper = cache_hierarchy.translate(block, rtl, work, lhd, interface)
        path = work / f"{block}Linked.sv"
        path.write_text(cache_hierarchy.link(block, source.read_text(), wrapper, work, rtl, livehd, lhd, interface, emit, namespace))
        return path
    area = "cache" if block.startswith(("ICache", "DCache")) or block in ("DataStorage", "MissEntry", "Directory", "CMOUnit", "SourceB", "MSHRSelector") else "frontend"
    source = {"Directory": "L2DirectoryPipe", "DataStorage": "L2DataPipe", "DCacheEccDetect_160": "DCacheTagDetect"}.get(block, block)
    src = source_path or Path(__file__).resolve().parents[2] / f"{area}/pyrope2/{source}.prp"
    verilog = work / f"{block}.v"
    top = ["--top", "SourceB.SourceB"] if block == "SourceB" else []
    subprocess.run([lhd, "compile", src, *top, "--workdir", work/f"compile_{block}", "--emit", verilog, "--diag-fmt", "pretty"], check=True)
    stock = (rtl/f"{block}.sv").read_text()
    generated = verilog.read_text()
    if source != block:
        generated = generated.replace(f"module {source}(", f"module {block}(", 1)
    return write_swap(work/f"{block}.sv", rtl, standalone(generated, block, livehd) + "\n" + adapter(stock, generated, block))


BLOCKS = (*serial_swap.BLOCKS, *lsu_swap.STAGES, "CachePaths", "SourceB", "MSHRSelector", "Ifu", "IfuUncacheUnit", "FrontendTrigger", "IBuffer", "FetchPath", "PrefetchQueue", "ResolveQueue", "FtqQueues", "Ftq", "CMOUnit", "Directory", "MissEntry", "ICacheMainPipe", "ICachePrefetchPipe", "ICacheMissUnit", "DataStorage", "DCacheEccCorrect", "DCacheEccDetect", "DCacheEccDetect_160", *icache_arrays.ARRAYS, *cache_hierarchy.ROOTS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rtl", type=Path, help="directory containing DefaultConfig Ifu.sv and its dependencies")
    parser.add_argument("work", type=Path, help="separate output directory for the replacement and both simulations")
    parser.add_argument("--livehd", type=Path, required=True)
    parser.add_argument("--lhd", type=Path)
    parser.add_argument("--cycles", type=int, default=16384)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--extra-seeds", type=int, nargs="+", default=[],
                        help="reuse the simulators for additional seeds, each with --cycles post-reset cycles")
    parser.add_argument("-j", type=int, default=8)
    parser.add_argument("--emit-only", action="store_true")
    parser.add_argument("--block", choices=BLOCKS, default="Ifu")
    args = parser.parse_args()
    block = args.block
    rtl, work, livehd = (p.resolve() for p in (args.rtl, args.work, args.livehd))
    if rtl == work or args.cycles < 5 or args.j < 1:
        parser.error("use a separate work directory and at least five cycles and one job")
    work.mkdir(parents=True, exist_ok=True)
    lhd = args.lhd or livehd / "bazel-bin/lhd/lhd"
    if block == "CachePaths":
        if not args.emit_only:
            parser.error("CachePaths builds a set of SimTop replacements and requires --emit-only")
        emit_paths(work, rtl, livehd, lhd)
        return
    extra = []
    if block == "FtqQueues":
        # Keep the entire stock FTQ parent. Explicit files take precedence
        # over the generated children found by Verilator's library search.
        block = "Ftq"
        extra = [emit(name, work, rtl, livehd, lhd) for name in ("ResolveQueue", "PrefetchQueue")]
        stock = swap = rtl/"Ftq.sv"
        _, inputs, outputs = interface(stock.read_text(), block)
        for name in ("prefetchQueue._GEN_8", "resolveQueue._GEN_0", "resolveQueue._GEN_64"):
            outputs[name] = Pin(1, sum(pin.width for pin in outputs.values()))
    elif block == "FetchPath":
        # Use the same wiring for both simulations. Each candidate has
        # its own complete modules, with no stock IFU or buffer children.
        extra = [emit(name, work, rtl, livehd, lhd) for name in ("Ifu", "IBuffer")]
        path, inputs, outputs = fetch_path(rtl)
        swap = stock = work/"FetchPath.sv"
        swap.write_text(path)
    else:
        swap = emit(block, work, rtl, livehd, lhd)
        stock = rtl/f"{block}.sv"
        _, inputs, outputs = interface(stock.read_text(), block)
    if args.emit_only:
        return
    if block in ("Ifu", "FetchPath"):
        # Compare every hierarchical signal used by SimTop's boundary logger.
        offset = sum(pin.width for pin in outputs.values())
        for line in probes():
            if line.strip().startswith("wire "):
                outputs["instrBoundary." + line.split()[1]] = Pin(1, offset)
                offset += 1
    if block in ("IBuffer", "FetchPath"):
        offset = sum(pin.width for pin in outputs.values())
        for index, name in enumerate(ibuffer_swap.CHECKS):
            outputs[name] = Pin(1, offset+index)
    if block == "PrefetchQueue":
        outputs['_GEN_8'] = Pin(1, sum(pin.width for pin in outputs.values()))
    if block == "ResolveQueue":
        for name in ("_GEN_0", "_GEN_64"):
            outputs[name] = Pin(1, sum(pin.width for pin in outputs.values()))
    if block == "DataStorage":
        for name, width in l2_storage_swap.controls():
            outputs[name] = Pin(width, sum(pin.width for pin in outputs.values()))
    if block in icache_arrays.ARRAYS:
        for name, width in icache_arrays.controls(block):
            outputs[name] = Pin(width, sum(pin.width for pin in outputs.values()))
    if block == "Directory":
        for name, width in directory_swap.controls():
            outputs[name] = Pin(width, sum(pin.width for pin in outputs.values()))
    if args.block == "Ftq":
        for name in ftq_swap.CHECKS:
            outputs[name] = Pin(1, sum(pin.width for pin in outputs.values()))
    (work/"Replay.sv").write_text(driver(inputs, outputs, block))
    build(work/"reference", stock, rtl, args.j, livehd)
    stock_children = args.block in ("CSR", "NewCSR", "FtqQueues", "DataStorage", "Directory", "Slice", "ICache", *icache_arrays.ARRAYS)
    build(work/"candidate", swap, rtl if stock_children else livehd/"tech/rtl", args.j, livehd, extra)
    if block == "Slice":
        cache_hierarchy.probe_sequence(inputs, outputs, pack, word_count, compare, work)
    replay(work, inputs, outputs, block, args.cycles, args.seed)
    for seed in args.extra_seeds:
        replay(work, inputs, outputs, block, args.cycles + 4, seed)


def replay(work, inputs, outputs, block, cycles, seed):
    print(f"{block} seed={seed}", flush=True)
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
