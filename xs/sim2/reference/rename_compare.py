"""Replay all ports on pairs produced by hierarchy_lec.py --full-rename."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import subprocess

import ifu_swap
import rename_swap


def test(args, name):
    work = args.work.resolve() / name
    stock = (work / "ref.sv").read_text()
    _, inputs, outputs = ifu_swap.interface(stock, name)
    (work / "Replay.sv").write_text(ifu_swap.driver(inputs, outputs, name))
    rng = random.Random(args.seed)
    stimuli = bytearray()
    for t in range(args.cycles + 8):
        value = 0
        for key, pin in inputs.items():
            if t < 8:
                item = int(key == "reset")
            elif key in ("clock", "reset"):
                item = 0
            elif key == "io_redirect":
                item = int(t % 31 == 0)
            elif key.startswith("io_snpt_flushVec_"):
                item = int(t % 31 == 0 and int(key[-1]) >= 2)
            elif key == "io_snpt_snptEnq":
                item = int(t % 8 == 1)
            elif key == "io_snpt_snptDeq":
                item = int(t % 8 == 6)
            else:
                item = rng.getrandbits(pin.width)
            value |= item << pin.offset
        stimuli.extend(value.to_bytes(4 * ifu_swap.word_count(inputs), "little"))

    def simulate(side):
        folder = work / ("v_" + side)
        if not (folder / "VReplay").exists():
            ifu_swap.build(folder, work / (side + ".sv"), args.rtl.resolve(), args.jobs, args.livehd.resolve())
        return subprocess.check_output([folder / "VReplay"], input=stimuli)

    ref, impl = simulate("ref"), simulate("impl")
    size = 4 * ifu_swap.word_count(outputs)
    assert len(ref) == len(impl) == size * (args.cycles + 8)
    for t in range(8, args.cycles + 8):
        a, b = (int.from_bytes(v[t*size:(t+1)*size], "little") for v in (ref, impl))
        if a != b:
            bad = [(k, p.get(a), p.get(b)) for k, p in outputs.items() if p.get(a) != p.get(b)]
            print(name, "diverged at", t, bad[:6], flush=True)
            return False
    print(name, "PASS", args.cycles, "cycles", len(outputs), "outputs", flush=True)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--rtl", required=True, type=Path)
    parser.add_argument("--livehd", required=True, type=Path)
    parser.add_argument("--parents", action="store_true", help="Also compare RenameTableWrapper and Rename with exposed child pins")
    parser.add_argument("--cycles", default=4096, type=int)
    parser.add_argument("--seed", default=42, type=int)
    parser.add_argument("--jobs", default=4, type=int)
    opts = parser.parse_args()
    names = rename_swap.TABLES + rename_swap.LISTS
    if opts.parents:
        names += ("RenameTableWrapper", "Rename")
    if opts.cycles <= 0:
        parser.error("--cycles must be positive")
    with ThreadPoolExecutor(opts.jobs) as pool:
        results = list(pool.map(lambda n: test(opts, n), names))
    raise SystemExit(0 if all(results) else 1)
