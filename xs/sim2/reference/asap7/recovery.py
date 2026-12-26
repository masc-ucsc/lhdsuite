"""Recount a default WideSystem sweep alongside the saved XSTile mapping."""

import csv
import sys
from pathlib import Path

import report
import sweep


def comparison(work):
    tree, names = report.collect(work / "pyrope", work / "mem", "WideSystem.WideSystem")
    paths = {name: expr for name, _, expr in report.groups(sweep.PAIRS)}
    probes = sorted(path for path, module in names.items() if module.startswith("SourceB__"))
    if len(probes) != 4:
        raise ValueError("Expected four DefaultConfig probe queues")
    paths.update(FPRegion="cpu.back.flt", CoupledL2=" ".join(["cache.l2", *probes]))
    paths.update(
        ProbeQueues=" ".join(probes),
        Recovery="cpu.back.recovery",
        ResolveTrain="cpu.front.queue.events",
        Translation="page cpu.unit.pt",
        CommitUnit="cpu.unit",
    )
    with Path(__file__).with_name("blocks.csv").open() as source:
        stock = {row["block"]: row for row in csv.DictReader(source)}
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["block", "stock_cells", "stock_flops", *report.Counts._fields, "pyrope_path"])
    for name in (
        "Tile",
        "Fetch",
        "Ftq",
        "ResolveTrain",
        "Recovery",
        "IntRegion",
        "Rob",
        "Rename",
        "LSQ",
        "LoadQueueReplay",
        "Sbuffer",
        "ICache",
        "DCache",
        "CoupledL2",
        "ProbeQueues",
        "Vector",
        "FPRegion",
        "Translation",
        "CommitUnit",
    ):
        row = stock.get(name, {})
        path = paths[name]
        writer.writerow([name, row.get("stock_cells"), row.get("stock_flops"), *report.measure(tree, path), path])


if __name__ == "__main__":
    comparison(Path(sys.argv[1]))
