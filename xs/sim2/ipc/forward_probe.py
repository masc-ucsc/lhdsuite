"""Relink a separate S2/S3 trace emulator from the pinned Verilator build."""
import argparse
from pathlib import Path
import shlex
import subprocess

PREFIX = 'SimTop__DOT__cpu__DOT__l_soc__DOT__core_with_l2__DOT__core__DOT__memBlock__DOT__'


def probe(header):
    # Sample once after each rising edge. At S2 the metadata is in the S1
    # output register. At S3 the replay causes are in the S2 output register.
    lines = ['static unsigned cycle = 0;', 'if (clock) {', '++cycle;']
    for i in range(3):
        def signal(name):
            field = PREFIX + name
            if field + ';' not in header:
                raise ValueError(f'Expected {field} in VSimTop___024root.h')
            return f'uint64_t(rootp->{field})'

        def pipe(stage, name):
            return signal(f'inner_LoadUnit_{i}__DOT__s{stage}__DOT__{name}')

        def mask(unit):
            port = '_inner_dcache_io_lsu_forward_mshr' if unit == 'mshr' else f'_inner_{unit}_io_forward'
            fields = [signal(f'{port}_{i}_s2Resp_bits_forwardMask_{k}')
                      for k in range(16)]
            return '(' + '|'.join(f'({field} << {k})' for k, field in enumerate(fields)) + ')'

        for stage in (1, 2):
            data = [pipe(stage, 'pipeOutBits_' + f) for f in ('paddr', 'mask')]
            if stage == 1:
                data += [mask('lsq'), mask('sbuffer'), mask('mshr'),
                          signal(f'inner_LoadUnit_{i}__DOT__tldForwardRespMerged_valid')]
                data += [pipe(2, f) for f in ('fullForward', 'needDCacheAccess', 'sqDataInvalid',
                                              'forwardInvalid', 'matchInvalid')]
            else:
                # LoadReplayCauses.C_DM, C_NK and the aggregate replay bit.
                data += [pipe(2, 'pipeOutBits_cause_6'), pipe(2, 'pipeOutBits_cause_11'),
                         pipe(2, 'pipeOutBits_causeOrR')]
            fmt = ' '.join('%llx' for _ in data)
            values = ', '.join(f'static_cast<unsigned long long>({field})' for field in data)
            lines.append(f'if ({pipe(stage, "pipeOutValid")}) fprintf(stderr, '
                         f'"FORWARD{stage+1} %u {i} {fmt}\\n", cycle, {values});')
    return '\n'.join(lines + ['}'])


def build(directory, out, instrument=probe):
    out.mkdir(parents=True, exist_ok=False)
    source = (directory / 'VSimTop.cpp').read_text()
    anchor = '// Evaluate cleanup'
    if source.count(anchor) != 1:
        raise ValueError('Unexpected Verilator evaluation loop')
    text = instrument((directory / 'VSimTop___024root.h').read_text())
    cpp = out / 'forward.cpp'
    cpp.write_text(source.replace(anchor, text + '\n' + anchor))
    # Reuse the exact flags and objects of this build. Never overwrite emu.
    commands = subprocess.check_output(
        ['make', '-n', '-f', 'VSimTop.mk', '-W', 'VSimTop.cpp', 'default'],
        cwd=directory, text=True).splitlines()
    cc = shlex.split(next(s for s in commands if ' -o VSimTop.o ' in s))
    ld = shlex.split(next(s for s in commands if 'VSimTop__ALL.a' in s and 'chisel_db.o' in s and ' -o ' in s))
    obj = str(out / 'forward.o')
    cc = [s.removesuffix('.fast') if s == 'VSimTop__pch.h.fast' else s for s in cc[:cc.index('-o')]]
    subprocess.run(cc + ['-o', obj, str(cpp)], cwd=directory, check=True)
    ld = ld[:ld.index('-o')]
    ld.insert(ld.index('VSimTop__ALL.a'), obj)
    # Some single-hart builds add the disassembler object at link time.
    if (directory/'spikedasm.o').is_file() and not any(Path(arg).name == 'spikedasm.o' for arg in ld):
        ld.insert(ld.index('VSimTop__ALL.a'), 'spikedasm.o')
    subprocess.run(ld + ['-o', str(out / 'emu')], cwd=directory, check=True)


def main(instrument, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('directory', type=Path, help='build/verilator-compile')
    parser.add_argument('out', type=Path, help='new output directory')
    args = parser.parse_args()
    build(args.directory.resolve(), args.out.resolve(), instrument)


if __name__ == '__main__':
    main(probe, __doc__)
