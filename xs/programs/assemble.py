"""Reassemble the checked-in RV64 program images and optionally verify signatures."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BASE = 0x80000000


def tool(name):
    for candidate in (name, f'{name}-19'):
        if shutil.which(candidate):
            return candidate
    raise SystemExit(f'Cannot find {name}')


def build(src, work, vlen=None, train=False):
    obj, elf = work / 'program.o', work / 'program.elf'
    size = 8 * len(src.with_suffix('.sig').read_text().split()) if vlen else 0
    define = f'.set USER, 1\n.set BYTES, {size}\n' if vlen else ''
    if train:
        define += f'.set {train}, 1\n'
    source = define + (ROOT / 'host.inc').read_text() + '\n' + src.read_text()
    if vlen:
        source += f'\n.org {131072 if src.parent.name == "ipc" else 2048}\n.byte 0\n'
    subprocess.run([tool('clang'), '--target=riscv64', '-march=rv64imacv_zicsr',
                    '-mno-relax', '-x', 'assembler', '-c', '-', '-o', obj],
                   input=source, text=True, check=True, cwd=ROOT)
    objects = [obj]
    kernel = src.with_suffix('.c')
    if kernel.exists():
        objects.append(work / 'kernel.o')
        subprocess.run([tool('clang'), '--target=riscv64', '-march=rv64imacv_zicsr',
                        '-mno-relax', '-O3', '-ffreestanding', '-c', kernel,
                        '-o', objects[-1]], check=True)
    script = work / 'sram.ld'
    script.write_text('PHDRS { ram PT_LOAD FLAGS(7); } SECTIONS { . = 0x80000000; .text : { *(.text*) } :ram }')
    subprocess.run([tool('ld.lld'), '-m', 'elf64lriscv', '--no-relax', '-T', script,
                    '-e', hex(BASE), '-o', elf, *objects], check=True)
    if vlen:
        extensions = {'vbitmanip': ',zvbb=true',
                      'subword': ',zabha=true,zacas=true',
                      'profile': ',zfh=true,zfa=true,zicond=true,zimop=true'}.get(src.stem, '')
        return subprocess.check_output([tool('qemu-riscv64'), '-cpu',
                                        f'rv64,v=true,vlen={vlen},elen=64,vext_spec=v1.0{extensions}', elf], timeout=10)
    raw = work / 'program.bin'
    subprocess.run([tool('llvm-objcopy'), '-O', 'binary', '-j', '.text', elf, raw], check=True)
    return raw.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='refresh program hex files')
    parser.add_argument('--qemu', action='store_true', help='cross-check user-mode programs')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        cases = [(src, False) for src in sorted(ROOT.glob('*.S'))]
        cases.extend((src, False) for src in sorted((ROOT / 'ipc').glob('*.S')))
        cases.extend((src, False) for src in sorted((ROOT / 'exceptions').glob('*.S')))
        cases.extend((ROOT / 'replay.S', mode) for mode in ('TRAIN', 'LONG'))
        for src, train in cases:
            dest = src.with_suffix('.hex')
            if train:
                dest = ROOT / 'training' / ('long.hex' if train == 'LONG' else dest.name)
            data = build(src, Path(directory), train=train)
            if args.write:
                dest.parent.mkdir(exist_ok=True)
                dest.write_text(''.join(data[i:i+16].hex(' ') + '\n' for i in range(0, len(data), 16)))
            if data != bytes.fromhex(dest.read_text()):
                raise SystemExit(f'Stale image {dest}')
            if args.qemu and src.parent.name != 'exceptions' and not src.stem.startswith('machine'):
                for vlen in (128, 256):
                    actual = build(src, Path(directory), vlen, train=train)
                    expected = b''.join((vlen // 8 if word == 'VLENB' else int(word, 16)).to_bytes(8, 'little')
                                        for word in src.with_suffix('.sig').read_text().split())
                    if actual != expected:
                        raise SystemExit(f'{src.name} QEMU gave {actual.hex()} instead of {expected.hex()}')
                    print(f'{dest.relative_to(ROOT)} QEMU VLEN={vlen} matched {len(actual)} signature bytes')
            print(f'{dest.relative_to(ROOT)} checked {len(data)} program bytes')


if __name__ == '__main__':
    main()
