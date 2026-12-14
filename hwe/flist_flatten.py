#!/usr/bin/env python3
"""Flatten a design described by a file list (-F/-f, +incdir+, ${VAR} paths) into one .sv.

Files are concatenated in list order with `include files inlined, after the
given `defines. Listed files that are missing are skipped and counted (for
example parts of a submodule the design does not build).
With --keep-sva, translate_off regions keep only their concurrent assertions and
|=> / |-> ##1 are lowered (see sva_lower.py).
With --top, files whose modules the top never names (directly or through other
modules) are dropped; packages and module-free files are always kept.
Usage: flist_flatten.py FLIST -o OUT [--top NAME] [--var NAME=VALUE ...] [--define NAME[=VALUE] ...]
"""
import argparse, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import sva_lower  # noqa: E402

MODULE = re.compile(r"^\s*(?:module|interface)\s+(?:automatic\s+|static\s+)?(\w+)", re.M)
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
WORD = re.compile(r"\b\w+\b")
INCLUDE = re.compile(r'^\s*`include\s+"([^"]+)"[^\n]*$', re.M)
VAR = re.compile(r"\$\{(\w+)\}|\$(\w+)")


def subst(s, env):
    def one(m):
        k = m.group(1) or m.group(2)
        if k not in env:
            sys.exit(f"file list uses ${{{k}}}: pass --var {k}=...")
        return env[k]
    return VAR.sub(one, s)


def read_list(flist, env, files, incs):
    base = flist.parent
    for raw in flist.read_text().splitlines():
        line = raw.split("//")[0].strip()
        if not line or line.startswith("#"):
            continue
        line = subst(line, env)
        if line.startswith("+incdir+"):
            incs += [pathlib.Path(d) for d in line[len("+incdir+"):].split("+") if d]
        elif line.startswith(("-F ", "-f ")):
            sub = pathlib.Path(line[3:].strip())
            read_list(sub if sub.is_absolute() else base / sub, env, files, incs)
        elif line.startswith(("+", "-")):
            continue  # +define+, tool options: the caller passes defines
        else:
            p = pathlib.Path(line)
            files.append(p if p.is_absolute() else base / p)


def inline(path, incs, depth=0):
    if depth > 20:
        sys.exit(f"include loop at {path}")
    text = path.read_text(errors="replace")

    def one(m):
        for d in (path.parent, *incs):
            f = d / m.group(1)
            if f.is_file():
                return f"// ---- include {m.group(1)}\n" + inline(f, incs, depth + 1)
        return m.group(0)  # leave it for the reader to report
    return INCLUDE.sub(one, text)


def reachable(texts, top):
    """Indexes of the texts to keep: those declaring a module the top reaches, or no module at all."""
    owner, decl = {}, []
    for i, t in enumerate(texts):
        mods = MODULE.findall(COMMENT.sub("", t))
        decl.append(mods)
        for m in mods:
            owner.setdefault(m, i)
    if top not in owner:
        sys.exit(f"top {top} not found")
    keep, todo = set(), [owner[top]]
    while todo:
        i = todo.pop()
        if i in keep:
            continue
        keep.add(i)
        todo += [owner[w] for w in set(WORD.findall(COMMENT.sub("", texts[i]))) if w in owner]
    return {i for i in range(len(texts)) if i in keep or not decl[i]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("flist", type=pathlib.Path)
    ap.add_argument("-o", "--out", type=pathlib.Path, required=True)
    ap.add_argument("--var", action="append", default=[], help="NAME=VALUE for ${NAME} in the list")
    ap.add_argument("--top", help="keep only what this module reaches")
    ap.add_argument("--keep-sva", action="store_true", help="assertions out of translate_off regions, |=> lowered")
    ap.add_argument("--define", action="append", default=[], help="NAME or NAME=VALUE")
    a = ap.parse_args()
    env = dict(v.split("=", 1) for v in a.var)
    files, incs = [], []
    read_list(a.flist, env, files, incs)
    out, missing, seen = [], [], set()
    for d in a.define:
        k, _, v = d.partition("=")
        out.append(f"`define {k} {v}".rstrip())
    names, texts = [], []
    for f in files:
        if f in seen:
            continue
        seen.add(f)
        if not f.is_file():
            missing.append(f)
            continue
        names.append(f.name)
        t = inline(f, incs)
        texts.append(sva_lower.keep_sva(t) if a.keep_sva else t)  # before --top: sim-only instances go
    keep = reachable(texts, a.top) if a.top else set(range(len(texts)))
    low = drop = 0
    for i, (n, t) in enumerate(zip(names, texts)):
        if i in keep:
            if a.keep_sva:
                t, lo, dr = sva_lower.lower(t)
                low, drop = low + lo, drop + dr
            out += [f"// ---- file {n}", t]
    if a.keep_sva:
        print(f"sva: {low} lowered, {drop} sequences dropped", file=sys.stderr)
    a.out.write_text("\n".join(out) + "\n")
    print(f"{len(keep)} files kept, {len(texts) - len(keep)} not reached, {len(missing)} missing", file=sys.stderr)


if __name__ == "__main__":
    main()
