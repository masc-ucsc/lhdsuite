"""List the XS source files reachable from each system via Pyrope imports.

A reachable file can supply a single type, constant or function. This is an
upper bound on integration and cannot establish module instantiation or LEC.
"""

import csv
import re
import sys
from pathlib import Path

XS = Path(__file__).resolve().parents[2]
IMPORT = re.compile(r'^\s*(?:pub\s+)?const\s+\w+\s*=\s*import\("([^"]+)"\)', re.MULTILINE)


def closure(top):
    pending = [XS / "core/pyrope2" / f"{top}.prp"]
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        source = path.read_text()
        seen.add(path)
        for name in IMPORT.findall(source):
            symbol = Path(name)
            file = symbol.with_name(symbol.name.split(".")[0] + ".prp")
            pending.append((path.parent / file).resolve(strict=True))
    return seen


def main():
    wide = closure("WideSystem")
    simple = closure("XSSystem")
    files = set(XS.glob("*/pyrope2/*.prp")) | wide | simple
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["file", "wide_import", "single_import"])
    for path in sorted(files):
        writer.writerow([path.relative_to(XS.parent), int(path in wide), int(path in simple)])


if __name__ == "__main__":
    main()
