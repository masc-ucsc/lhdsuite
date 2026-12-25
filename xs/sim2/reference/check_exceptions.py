"""Differential CSR and two-stage TLB exception tests for DefaultConfig."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MODULES = ['PrivilegePermitModule', 'VirtualLevelPermitModule', 'XRetPermitModule',
           'SLevelPermitModule', 'MLevelPermitModule', 'TlbAccessCheck']
VOTES = ['priv_ii', 'priv_vi', 'virtual_ii', 'virtual_vi', 'return_ii', 'return_vi',
         'mnret', 'mret', 'sret', 'dret', 'load_af', 'store_af', 'fetch_af',
         'load_pf', 'store_pf', 'fetch_pf', 'load_gpf', 'store_gpf', 'fetch_gpf',
         'pbmt_low', 'pbmt_high', 'implicit', 'hyper', 'machine_ii', 'supervisor_ii',
         'write_fcsr', 'write_vcsr']


def vectors(log, dest):
    counts = Counter()
    seen = set()
    modes = [0, 1, 3, 4, 5]
    if not all(f'PASS ExceptionProbe.{test}' in log for test in ('sweep', 'directed')):
        raise ValueError('Expected both the sweep and the directed tests')
    with dest.open('w') as stream:
        for line in log.splitlines():
            if 'puts:CASE ' not in line:
                continue
            ctrl, counters, access, result = map(int, line.split('puts:CASE ')[1].split())
            state = (ctrl >> 12) & 7
            key = (ctrl & 0xfff, state, (ctrl >> 15) & 1, (ctrl >> 22) & 1)
            if state not in modes or key in seen:
                raise ValueError(f'Invalid or duplicate CSR stimulus {key}')
            seen.add(key)
            if ((result >> 10) & 511).bit_count() > 1:
                raise ValueError(f'Concurrent translation faults on {access:#x}')
            for bit, name in enumerate(VOTES):
                counts[name] += (result >> bit) & 1
            print(f'{ctrl:x} {counters:x} {access:x} {result:x}', file=stream)
    if len(seen) != 4096 * len(modes) * 4:
        raise ValueError('Incomplete CSR address, mode, debug and write sweep')
    for name in VOTES:
        if not 0 < counts[name] < len(seen):
            raise ValueError(f'No toggle coverage for {name}')
    return len(seen), counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rtl', type=Path, help='stock generated RTL directory')
    p.add_argument('--work', type=Path, default=None)
    args = p.parse_args()
    work = (args.work or Path(tempfile.mkdtemp(prefix='xs-faults.'))).resolve()
    work.mkdir(parents=True, exist_ok=True)
    print(f'Exception replay in {work}', file=sys.stderr)
    tool = os.environ.get('LHD', 'lhd')
    executable = shutil.which(tool)
    if not executable:
        raise SystemExit(f'Cannot find {tool}')
    tool = Path(executable).resolve()
    src = HERE / 'ExceptionProbe.prp'
    sv = work / 'port.v'
    pair = work / 'obj' / 'VExceptionPair'

    def run(label, *cmd):
        output = work / (label + '.log')
        with output.open('w') as log:
            result = subprocess.run(cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        text = output.read_text()
        if result.returncode:
            raise SystemExit(text[-2500:] + f'\nSee {output}')
        return text

    run('compile', tool, 'compile', src, '--workdir', work / 'compile', '--emit', sv)
    log = run('sim', tool, 'sim', src, '--workdir', work / 'sim', '--diag-fmt', 'pretty',
              '--set', 'sim.vcd=false', '--set', 'sim.init_zero=true')
    count, stats = vectors(log, work / 'cases.hex')
    run('verilate', 'verilator', '--binary', '--timing', '--top-module', 'ExceptionPair',
        '--Mdir', pair.parent, '-j', '5', HERE / 'ExceptionPair.sv', sv,
        *(args.rtl.resolve() / (name + '.sv') for name in MODULES))
    result = run('replay', pair, f'+vectors={work / "cases.hex"}')
    if f'PASS ExceptionPair {count}\n' not in result:
        raise ValueError('Incomplete Verilator replay')
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow(['output', 'asserted', 'total'])
    for name in VOTES:
        out.writerow([name, stats[name], count])


if __name__ == '__main__':
    main()
