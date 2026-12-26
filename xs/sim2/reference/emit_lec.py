"""Elaborate the reduced LEC references in a populated XiangShan checkout."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from check_lec import HERE, REV


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reduced", action="store_true", help="Generate the 2-wide, 8-entry ROB reference suite")
    parser.add_argument("--noop-home", type=Path, default=os.getenv("NOOP_HOME"))
    args = parser.parse_args()
    home = args.noop_home
    design = "ReducedReference" if args.reduced else "LecReference"
    if not home or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=home, text=True).strip() != REV:
        parser.error(f"Set NOOP_HOME to the pinned XiangShan checkout at {REV}")
    subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "src/main", "build.mill"], cwd=home, check=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    # Mill discovers the temporary main in the existing test source tree.
    with tempfile.NamedTemporaryFile(dir=home / "src/test/scala", prefix="Lec", suffix=".scala") as src:
        src.write((HERE / (design + ".scala")).read_bytes())
        src.flush()
        subprocess.run(["bash", "-c", '"$@"', "emit", os.getenv("MILL", "mill"), "-i", "-j", "6", "xiangshan[].test.runMain",
                        "Emit" + design, out], cwd=home, check=True)


if __name__ == "__main__":
    main()
