# DefaultConfig memory audit

Run from `lhdsuite/xs` with a clean XiangShan build at
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`. Use the split SystemVerilog
for the stock emulator. The LiveHD revision is pinned in the suite's MODULE.bazel.

```bash
work=$(mktemp -d)
tool=${LHD:-lhd}
"$tool" compile core/pyrope2/WideSystem.prp --workdir "$work/design" --emit "$work/WideSystem.v"
python3 -B sim2/reference/memory_inventory.py "$NOOP_HOME/build/rtl" "$work/report" \
  --wide "$work/WideSystem.v" --lhd "$tool" --check sim2/reference/memories/groups.csv
```

The check detects changes from this checkpoint, including changes to
unpaired groups. Omit `--check` to collect a new baseline. Inspect
[comparison.csv](comparison.csv) for functional groupings and
[groups.csv](groups.csv) for the distribution of interfaces. The two
instance lists are [stock.csv](stock.csv) and [pyrope.csv](pyrope.csv).

## Scope and interpretation

The script walks the split RTL from XSTile. It compiles each of 59 distinct
FIRRTL memory leaf modules with LiveHD, verifies its depth and width against
the source and expands the hierarchy to 520 instances. It separately walks
the compiled WideSystem hierarchy and finds 522 LiveHD memory wrappers.
The reference includes fabric queues and DiffTest storage. Pyrope includes
host memory and arrays that the reference implements in registers. Packed
registers, black boxes and external memory macros are outside the scan.
A row absent from one side may be represented by registers there.

Each dimension string gives instances × rows × bits. R, W and RW count
source address ports on stock modules. Blank Pyrope entries indicate no
explicit macro interface. The other fields describe the emitted LiveHD
wrapper, including WENSIZE and LATENCY_0. Registered addresses outside a
wrapper matter for latency. For example, one masked D-cache RW port becomes
88 write lanes on the same address. Those lanes are not 88 independent
writers. The address budget compares distinct Pyrope address net names to
the count of stock source ports. It can flag different expressions for the
same index. A shared address can still feed a combinational read and write
in one cycle. Neither column certifies physical single-port operation.

## Remaining differences

* The data banks in L1I, L1D and L2 now have one read address shared with
  the write address. L1D and L2 tags merge preserved ways with a read of
  the old row. Stock has masked writes. L2 replacement uses the same local
  set index in source, with distinct read and write expressions in RTL.
* The primary L1 tag copies still read the old row and inspect a snoop or
  prefetch alongside demand. Four instruction banks and two data banks
  have three read paths each. Six other data copies have one each.
* The ahead BTB and TAGE use different packing and access patterns. The
  other queues and predictor structures remain unpaired. In particular
  the expanded ROB payload uses 1,280 rows with up to 64 retirement reads
  per field. Its storage cost cannot be inferred from 160 logical entries.
