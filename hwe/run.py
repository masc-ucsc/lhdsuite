#!/usr/bin/env python3
"""HWE-bench bug-fix pairs as a formal reuse benchmark, for any design.

Each HWE-bench case is a real bug-fix pull request: the buggy commit (base.sha)
and the fix (fix_patch). For every case we build two flattened designs, buggy
and fixed, and check the design's own assertions with lhd:
  cold    each version from scratch, in a fresh workdir (the reference)
  hash    buggy then fixed in one workdir, formal.reuse=hash
  lpr     buggy then fixed in one workdir, formal.reuse=all
Everything design-specific is in designs/<name>.toml; this file names no design.

  run.py cases  DESIGN --data lowRISC__ibex.jsonl   # HWE-bench jsonl -> designs/<name>.cases.jsonl.gz
  run.py prep   DESIGN --src /path/to/clone          # -> out/<name>/<case>/{buggy,fixed}.sv
  run.py verify DESIGN [--methods cold,lpr] [--cases 104,1135]
  run.py judge  DESIGN                               # exit 1 if reuse changed a verdict
"""
import argparse, gzip, hashlib, json, os, pathlib, re, shutil, signal, subprocess, sys, time, tomllib

HERE = pathlib.Path(__file__).resolve().parent
SUITE = HERE.parent
REUSE = {"cold": "none", "hash": "hash", "lpr": "all"}
PROVEN = ("proven-full", "proven-bounded")


def load(design):
    cfg = tomllib.loads((HERE / "designs" / f"{design}.toml").read_text())
    cfg.setdefault("name", design)
    return cfg


def out_dir(cfg, a):
    return pathlib.Path(a.out or HERE / "out") / cfg["name"]


def read_cases(cfg):
    with gzip.open(HERE / "designs" / cfg["cases"], "rt") as f:
        return [json.loads(l) for l in f]


# ---- cases: keep only what the pairs need from the HWE-bench jsonl

def cmd_cases(cfg, a):
    rows = []
    for c in map(json.loads, open(a.data)):
        rows.append({"case": c["number"], "sha": c["base"]["sha"], "date": c["created_at"][:10],
                     "title": c["title"], "url": c["html_url"], "f2p_tests": sorted(c.get("f2p_tests") or {}),
                     "fix_patch": c["fix_patch"]})
    rows.sort(key=lambda r: r["case"])
    dst = HERE / "designs" / cfg["cases"]
    with gzip.GzipFile(dst, "wb", mtime=0) as f:  # mtime 0: same input, same bytes
        f.write("".join(json.dumps(r) + "\n" for r in rows).encode())
    print(f"{len(rows)} cases -> {dst}")


# ---- prep: buggy and fixed trees, flattened

def blank_asserts(text, macros, names):
    """Blank each `MACRO(Name, ...) for the listed names, keeping newlines (line numbers stay)."""
    gone = 0
    for mac in macros:
        for name in names:
            for m in list(re.finditer(r"`" + mac + r"\(\s*" + re.escape(name) + r"\s*,", text))[::-1]:
                i, depth = m.end(), 1
                while depth:
                    depth += {"(": 1, ")": -1}.get(text[i], 0)
                    i += 1
                text = text[:m.start()] + re.sub(r"[^\n]", " ", text[m.start():i]) + text[i:]
                gone += 1
    return text, gone


def submodules(cfg, src, sha, dest):
    """Export each cfg.submodules path at the commit its parent points to (nested ones after their parent)."""
    at = {}
    for sub in cfg.get("submodules", []):
        par = max((p for p in at if sub.startswith(p + "/")), key=len, default="")
        repo, psha, rel = (src / par, at[par], sub[len(par) + 1:]) if par else (src, sha, sub)
        ls = subprocess.run(["git", "-C", str(repo), "ls-tree", psha, rel], capture_output=True, text=True).stdout.split()
        if len(ls) < 3 or ls[1] != "commit":
            continue  # not a submodule at this commit
        at[sub] = ls[2]
        git = ["git", "-C", str(src / sub)]
        if subprocess.run([*git, "cat-file", "-e", ls[2] + "^{commit}"], capture_output=True).returncode:
            subprocess.run([*git, "fetch", "-q", "origin", ls[2]], capture_output=True)
        arc = subprocess.run([*git, "archive", ls[2]], capture_output=True)
        if arc.returncode:
            return f"submodule {sub} at {ls[2][:10]}: " + arc.stderr.decode()[-150:]
        (dest / sub).mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-x", "-C", str(dest / sub)], input=arc.stdout, check=True)
    return None


def tree(cfg, src, sha, dest, patch=None):
    """Export cfg.paths at sha into dest; apply the fix to those paths only. Returns an error or None."""
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    git = ["git", "-C", str(src)]
    have = [p for p in cfg["paths"]
            if subprocess.run([*git, "ls-tree", "-d", sha, p], capture_output=True, text=True).stdout.strip()]
    if not have:
        return "no rtl paths at " + sha[:10]
    arc = subprocess.run([*git, "archive", sha, *have], capture_output=True)
    if arc.returncode:
        return "git archive failed: " + arc.stderr.decode()[-200:]
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arc.stdout, check=True)
    err = submodules(cfg, src, sha, dest)
    if err:
        return err
    if patch:
        inc = [f"--include={p}/*" for p in cfg["paths"]]  # docs and dv files in the PR are dropped
        env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(dest.parent))  # dest may sit inside a repo
        for ctx in ([], ["-C1"]):  # -C1: some fixes need less context (lines moved)
            r = subprocess.run(["git", "apply", "-p1", *ctx, *inc, "-"], input=patch, cwd=dest, env=env,
                               capture_output=True, text=True)
            if not r.returncode:
                break
        else:
            return "patch failed: " + r.stderr[-200:]
    return None


def flatten(cfg, t, sv):
    for d in cfg.get("drop_file", []):  # e.g. two files declare one module in old trees
        w = t / d["if_file"]
        if w.exists() and d.get("if_contains", "") in w.read_text():
            (t / d["file"]).unlink(missing_ok=True)
    for e in cfg.get("edit", []):  # same edit on buggy and fixed, e.g. a config switch
        f = t / e["file"]
        if f.exists():
            f.write_text(re.sub(e["find"], e["replace"], f.read_text(), flags=re.M))
    cmd = [x.format(suite=SUITE, tree=t, out=sv, python=sys.executable) for x in cfg["flatten"]]
    f = subprocess.run(cmd, capture_output=True, text=True)
    if f.returncode:
        return "flatten failed: " + (f.stderr or f.stdout)[-200:]
    txt, _ = blank_asserts(sv.read_text(), cfg.get("blank_macros", []), cfg.get("blank_asserts", []))
    sv.write_text(txt)
    return None


def cmd_prep(cfg, a):
    src = pathlib.Path(a.src).resolve()
    od = out_dir(cfg, a)
    want = set(a.cases.split(",")) if a.cases else None
    rows = []
    for c in read_cases(cfg):
        if want and str(c["case"]) not in want:
            continue
        d = od / str(c["case"])
        d.mkdir(parents=True, exist_ok=True)
        err = None
        for name, patch in (("buggy", None), ("fixed", c["fix_patch"])):
            err = tree(cfg, src, c["sha"], d / "tree", patch) or flatten(cfg, d / "tree", d / f"{name}.sv")
            if err:
                break
        shutil.rmtree(d / "tree", ignore_errors=True)
        if not err:
            h = [hashlib.sha256((d / f"{n}.sv").read_bytes()).hexdigest() for n in ("buggy", "fixed")]
            err = "same design" if h[0] == h[1] else None  # the fix touched nothing the top reaches
        row = {"case": c["case"], "sha": c["sha"][:10], "date": c["date"], "title": c["title"][:70],
               "status": err or "ok"}
        rows.append(row)
        print(row["case"], row["date"], row["status"][:90], flush=True)
    old = {r["case"]: r for r in json.loads((od / "cases.json").read_text())} if (od / "cases.json").exists() else {}
    old.update({r["case"]: r for r in rows})
    (od / "cases.json").write_text(json.dumps(sorted(old.values(), key=lambda r: r["case"]), indent=1))
    print(sum(r["status"] == "ok" for r in rows), "of", len(rows), "pairs ok")


# ---- verify: lhd on each pair, one run at a time

def source_key(lines, o):
    """An unnamed assertion's text, from its line to the first ';': stable when a fix moves lines."""
    i = o.get("line", 0) - 1
    if not 0 <= i < len(lines):
        return f"line{o.get('line')}"
    txt = ""
    for ln in lines[i:i + 12]:
        txt += " " + ln.split("//")[0]
        if ";" in ln:
            break
    return f"{o.get('instance', '')}: " + " ".join(txt.split(";")[0].split())


def verdicts(report, sv=None):
    """{name: {v, by}} over assert obligations; unnamed ones keyed by source text; repeats get @instance#line."""
    lines = sv.read_text().splitlines() if sv else []
    out = {}
    for o in json.load(open(report))["obligations"]:
        if o["kind"] != "assert":
            continue
        name = (o.get("msg") or "").strip("'") or source_key(lines, o)
        if name in out:
            name = f"{name}@{o.get('instance', '')}#{o.get('line')}"
        out[name] = {"v": o["verdict"], "by": o.get("reuse_by", "")}
    return out


def lhd_run(cfg, a, sv, wd, reuse, log):
    cmd = [a.lhd, "formal", "verify", str(sv), "--top", cfg["top"], "--workdir", str(wd), "--diag-fmt", "pretty",
           "--set", f"formal.reuse={reuse}", "--set", "formal.pdr=true", "--set", "formal.abc=true",
           "--set", "formal.simfail_run=false", "--set", "compile.formal.on_refute=warn", *(a.sets.split() if a.sets is not None else cfg.get("lhd_sets", []))]
    (wd / "formal_report.json").unlink(missing_ok=True)  # a failed load must not read the last report
    t = time.time()
    with open(log, "w") as f:
        f.write("CMD " + " ".join(cmd) + "\n")
        f.flush()
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            rc = p.wait(timeout=a.timeout)
        except subprocess.TimeoutExpired:
            rc = "timeout"
        finally:
            for sig in (signal.SIGTERM, signal.SIGKILL):  # lhd's solver children too
                try:
                    os.killpg(p.pid, sig)
                except ProcessLookupError:
                    break
    secs = round(time.time() - t, 2)
    props = verdicts(wd / "formal_report.json", sv) if rc in (0, 10) and (wd / "formal_report.json").exists() else None
    return rc, secs, props


def cmd_verify(cfg, a):
    od = out_dir(cfg, a)
    res = od / "results.jsonl"
    done = {(r["case"], r["method"], r["version"]) for r in map(json.loads, open(res))} if res.exists() else set()
    want = set(a.cases.split(",")) if a.cases else None
    for c in json.loads((od / "cases.json").read_text()):
        if c["status"] != "ok" or (want and str(c["case"]) not in want):
            continue
        d = od / str(c["case"])
        for m in a.methods.split(","):
            if all((c["case"], m, v) in done for v in ("buggy", "fixed")):
                continue
            shared = d / f"wd_{m}"
            shutil.rmtree(shared, ignore_errors=True)  # a reuse chain always starts from an empty cache
            for v in ("buggy", "fixed"):
                wd = d / f"wd_{m}_{v}" if m == "cold" else shared
                if m == "cold":
                    shutil.rmtree(wd, ignore_errors=True)
                wd.mkdir(parents=True, exist_ok=True)
                rc, secs, props = lhd_run(cfg, a, d / f"{v}.sv", wd, REUSE[m], d / f"{m}_{v}.log")
                row = {"case": c["case"], "method": m, "version": v, "rc": rc, "s": secs, "props": props}
                with open(res, "a") as f:
                    f.write(json.dumps(row) + "\n")
                by = {}
                for p in (props or {}).values():
                    by[p["by"] or "solved"] = by.get(p["by"] or "solved", 0) + 1
                print(f"{c['case']:>5} {m:4s} {v:5s} rc={rc} {secs:8.1f}s {by}", flush=True)
                if m == "cold":
                    shutil.rmtree(wd, ignore_errors=True)
            shutil.rmtree(shared, ignore_errors=True)


# ---- judge: reuse against cold, speed on the fixed version

def judge(rows):
    """Returns (lines, wrong). Last row per (case, method, version) wins."""
    t = {(r["case"], r["method"], r["version"]): r for r in rows}
    cases = sorted({k[0] for k in t if k[1] == "cold"})
    methods = sorted({k[1] for k in t} - {"cold"}, key=list(REUSE).index)
    lines, wrong, flips, f2p = [], 0, 0, 0
    tot = {m: [0.0, 0.0] for m in ["cold", *methods]}  # [fixed only, both versions]
    for cs in cases:
        cb, cf = t.get((cs, "cold", "buggy")), t.get((cs, "cold", "fixed"))
        if cb and cf and cb["props"] and cf["props"]:  # refuted before the fix, proven after
            f2p += sum(1 for n, p in cf["props"].items()
                       if p["v"] in PROVEN and cb["props"].get(n, {}).get("v", "").startswith("refuted"))
        for m in ["cold", *methods]:
            rs = [t.get((cs, m, v)) for v in ("buggy", "fixed")]
            if None in rs or any(r["props"] is None for r in rs) or not (cb and cf and cb["props"] and cf["props"]):
                continue
            tot[m][0] += rs[1]["s"]
            tot[m][1] += rs[0]["s"] + rs[1]["s"]
            if m == "cold":
                continue
            for r, base in zip(rs, (cb, cf)):
                for n, p in r["props"].items():
                    q = base["props"].get(n)
                    if q is None or q["v"] == p["v"] or "unknown" in (q["v"], p["v"]) or "timeout" in q["v"] + p["v"]:
                        continue
                    if q["v"] in PROVEN and p["v"] in PROVEN:
                        flips += 1  # PDR finished in one run only (wall-clock limit)
                    else:
                        wrong += 1
                        lines.append(f"WRONG {cs} {m} {r['version']}: {n} is {p['v']}, cold says {q['v']}")
    bad = [cs for cs in cases if not all(t.get((cs, "cold", v)) and t[(cs, "cold", v)]["props"] is not None
                                         for v in ("buggy", "fixed"))]
    lines.append(f"pairs {len(cases)}  not loaded {len(bad)} {bad}  assertions refuted->proven by the fix {f2p}")
    for m in ["cold", *methods]:
        sp = f"  fixed {tot['cold'][0] / tot[m][0]:.2f}x" if m != "cold" and tot[m][0] else ""
        lines.append(f"{m:5s} fixed {tot[m][0]:9.1f} s  both {tot[m][1]:9.1f} s{sp}")
    lines.append(f"full/bounded flips {flips}  wrong answers {wrong}")
    return lines, wrong


def cmd_judge(cfg, a):
    lines, wrong = judge(list(map(json.loads, open(out_dir(cfg, a) / "results.jsonl"))))
    print("\n".join(lines))
    sys.exit(1 if wrong else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["cases", "prep", "verify", "judge"])
    ap.add_argument("design", help="designs/<design>.toml")
    ap.add_argument("--data", help="cases: the HWE-bench jsonl")
    ap.add_argument("--src", help="prep: a git clone of the design's repo")
    ap.add_argument("--out", help="output root (default hwe/out)")
    ap.add_argument("--cases", help="comma list of case numbers (default all)")
    ap.add_argument("--methods", default="cold,lpr", help="any of cold,hash,lpr; cold is the reference")
    ap.add_argument("--lhd", default=os.environ.get("LHD", "lhd"))
    ap.add_argument("--sets", help="replace the toml lhd_sets (e.g. for an older lhd)")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds per lhd run")
    a = ap.parse_args()
    cfg = load(a.design)
    {"cases": cmd_cases, "prep": cmd_prep, "verify": cmd_verify, "judge": cmd_judge}[a.step](cfg, a)


if __name__ == "__main__":
    main()
