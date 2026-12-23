#!/usr/bin/env python3
"""Exercise the BOOM v4 pyrope2 tree in isolation with the shared drivers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ('--set', 'compile.unknown_zero=true', '--set', 'sim.init_zero=true', '--set', 'sim.vcd=false')
WALK = ('+cycles=10000', '+checkWalk=1')
FLOAT = ('+cycles=3000', '+checkFloat=1')


def profiles():
    yield 'small', 'configs.small', (WALK, FLOAT)
    for name in ('medium', 'large', 'mega', 'megaTapeout', 'giga'):
        yield name, 'presets.' + name, (WALK, FLOAT)
    for latency, divider in [(3, 'false'), (6, 'true')]:
        fpu = f'configs.floatingPoint(sfmaLatency={latency}, dfmaLatency={latency}, divSqrt={divider})'
        yield f'fma{latency}', f'configs.params(fpu={fpu})', (FLOAT,)
    for isa in (0, 1, 40, 41):
        atomics = str(bool(isa & 1)).lower()
        floating = str(bool(isa & 40)).lower()
        cfg = f'configs.params(useAtomics={atomics}, usingFPU={floating})'
        yield f'isa{isa}', cfg, (('+cycles=3000', '+checkISA=1', f'+isaBits={isa}'),)


def stage(work):
    # No BOOM pyrope directory in the sandbox. A stale import must fail.
    root = work / 'boom4'
    for package in ROOT.rglob('pyrope2'):
        shutil.copytree(package, root / package.relative_to(ROOT))
    shutil.copytree(ROOT.parent / 'chipyard/pyrope2', work / 'chipyard/pyrope2')
    shared = Path('chipyard/pyrope/Fibonacci16.prp')
    (work / shared).parent.mkdir(parents=True)
    shutil.copy(ROOT.parent / shared, work / shared)
    for driver in ROOT.glob('*/sim/**/*.prp'):
        target = root / driver.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        source = driver.read_text().replace('/pyrope/', '/pyrope2/')
        # The generated memory queue has a numeric suffix in the shared drivers.
        target.write_text(source.replace('IssueUnitCollapsing_1.IssueUnitCollapsing_1', 'MemoryIssueQueue.MemoryIssueQueue'))
    # Native record drivers can replace a flat driver or add coverage.
    for driver in ROOT.glob('*/sim2/*.prp'):
        target = root / driver.parent.parent.name / 'sim' / driver.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(driver, target)
    return root


def check(lhd, jobs, work):
    root = stage(work)
    template = (root / 'pyrope2/BoomTile.prp').read_text()
    default = 'comptime const small = configs.small'
    if template.count(default) != 1:
        raise RuntimeError('Expected a single default tile configuration')
    drivers = sorted(root.glob('*/sim/*.prp'))
    if not drivers:
        raise RuntimeError('No BOOM subsystem simulations found')

    def unit(driver):
        with tempfile.TemporaryDirectory(dir=work) as build:
            subprocess.run([lhd, 'sim', driver, *SETTINGS, '--workdir', build, '--diag-fmt', 'pretty'], check=True)
        print(f'PASS {driver.relative_to(root)}', flush=True)

    def tile(case):
        name, config, programs = case
        source = root / name / 'BoomTile.prp'
        source.parent.mkdir()
        binding = 'comptime const small = ' + config
        if config.startswith('presets.'):
            binding = 'const presets = import("../common/pyrope2/BoomPresets")\n' + binding
        source.write_text(template.replace(default, binding))
        with tempfile.TemporaryDirectory(dir=work) as build:
            subprocess.run([lhd, 'sim', source, ROOT / 'sim/boom_tb.prp', '--setup-only',
                            *SETTINGS, '--workdir', build, '--diag-fmt', 'pretty'], check=True)
            for args in programs:
                subprocess.run([lhd.with_name('lhd_simrt'), Path(build) / 'sim', '--init-zero', *args], check=True)
        print(f'PASS tile {name}', flush=True)

    cases = list(profiles())
    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(unit, drivers))
        list(pool.map(tile, cases))
    print(f'Passed {len(drivers)} subsystem drivers and {len(cases)} tile configurations')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lhd', type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=1)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='boom4-pyrope2-') as temp:
        check(args.lhd.resolve(), args.jobs, Path(temp))
