"""Validate LEC evidence and match each result to the XS lint inventory."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

PROOFS = {"proven-bounded", "proven-full"}
TIMEOUTS = {"wall-timeout", "timeout-budget", "timeout-memory"}


def evidence(folder, key, timeout):
    suite, name, verdict, code, elapsed = json.loads((folder / "done").read_text())
    if (suite, name) != key:
        raise ValueError(f"Unexpected test identity in {folder}")
    if not (folder / "cmd").exists():
        return ["error", "", "", elapsed]
    cmd = json.loads((folder / "cmd").read_text())
    settings = dict(cmd[i + 1].split("=", 1) for i, arg in enumerate(cmd) if arg == "--set")
    requested = int(settings.get("formal.bound", 0))
    if settings.get("formal.effort") != "proof" or int(settings["formal.work_budget"]) != timeout:
        raise ValueError(f"Unexpected proof settings in {folder}")
    result = folder / "result.json"
    if verdict == "wall-timeout":
        # The deadline can arrive between a diagnostic and writing the JSON.
        # Keep an interrupted counterexample or an error visible for review.
        log = (folder / "log").read_text()
        if " REFUTED" in log or "  counterexample:" in log:
            return ["refuted-log", requested or "", "", elapsed]
        if '"severity":"error"' in log:
            return ["error", requested or "", "", elapsed]
    if not result.exists():
        if verdict != "wall-timeout" or elapsed < timeout or code != -9:
            verdict = "error"
        return [verdict, requested or "", "", elapsed]
    data = json.loads(result.read_text())
    lec = data.get("lec", {})
    reported = lec.get("verdict", "error")
    depth = lec.get("bound", 0)
    if verdict.startswith("refuted"):
        return [verdict, requested or "", "", elapsed]
    if reported.startswith("refuted"):
        verdict = reported
    elif verdict != reported or data.get("exit_code") != code:
        verdict = "error"
    elif verdict in PROOFS:
        if code != 0 or lec.get("trusted_definitions") != [] or lec.get("ignored_memories") != []:
            verdict = "unverified"
        elif verdict == "proven-bounded" and (not depth or depth < requested):
            verdict = "short-proof"
    return [verdict, requested or "", depth if verdict == "proven-bounded" else "", elapsed]


def collect(inventory, roots, timeout, rechecks=()):
    if inventory is None:
        from extension_lec import CASES

        cases = [("extension_lec", name) for name in CASES]
    else:
        with inventory.open() as src:
            cases = [(r["suite"], r["case"]) for r in csv.DictReader(src) if r["ports"] == "match"]
    if len(cases) != len(set(cases)) or not cases:
        raise ValueError("Expected distinct matched pairs")
    found = {}
    for root in roots:
        for done in root.glob("*/*/done"):
            key = (done.parent.parent.name, done.parent.name)
            if key not in cases or key in found:
                raise ValueError(f"Unexpected or duplicate case {key}")
            found[key] = evidence(done.parent, key, timeout)
    previous = {}
    for root in rechecks:
        for done in root.glob("*/*/done"):
            key = (done.parent.parent.name, done.parent.name)
            if key not in found or key in previous:
                raise ValueError(f"Unexpected recheck {key}")
            new = evidence(done.parent, key, timeout)
            if new[1] != found[key][1]:
                raise ValueError(f"Different proof depths for {key}")
            previous[key] = found[key][0]
            found[key] = new
    return [[*key, *found.get(key, ["missing", "", "", ""]), previous.get(key, "")] for key in cases]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--recheck", type=Path, action="append", default=[], help="Reruns following a correction")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--inventory", type=Path, default=Path(__file__).with_name("lint-pairs.csv"))
    scope.add_argument("--extensions", action="store_const", const=None, dest="inventory", help="Check the supplementary suite")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    rows = collect(args.inventory, args.roots, args.timeout, args.recheck)
    with args.output.open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            ["suite", "case", "verdict", "requested_cycles", "proven_cycles", "wall_seconds", "prior_verdict"]
        )
        writer.writerows(rows)
    counts = Counter(row[2] for row in rows)
    print(counts)
    return int(bool(counts.keys() - PROOFS - TIMEOUTS))


if __name__ == "__main__":
    raise SystemExit(main())
