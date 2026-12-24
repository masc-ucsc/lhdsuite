# DefaultConfig memory audit

Run from `lhdsuite/xs` with a clean XiangShan build at
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`. Use the split SystemVerilog
for the stock emulator. The LiveHD revision is pinned in the suite's MODULE.bazel.

```bash
work=$(mktemp -d)
tool=${LHD:-lhd}
"$tool" compile core/pyrope2/WideSystem.prp --workdir "$work/design" --emit "$work/WideSystem.v"
python3 -B sim2/reference/memory_inventory.py "$NOOP_HOME/build/rtl" "$work/report" \
  --mbist "$NOOP_HOME/build" --wide "$work/WideSystem.v" --lhd "$tool" --check sim2/reference/memories/groups.csv
```

The check detects changes from this checkpoint, including changes to
unpaired groups. Omit `--check` to collect a new baseline. Inspect
[comparison.csv](comparison.csv) for functional groupings and
[groups.csv](groups.csv) for the distribution of interfaces. The two
instance lists are [stock.csv](stock.csv) and [pyrope.csv](pyrope.csv).

## Scope and interpretation

[Coverage](coverage.csv) starts at SimTop. The enumerator expands
instances, compiles each of 106 distinct FIRRTL Memory leaves through
LiveHD and checks the lowered depth and width. A repeated definition
counts once per instance. Each exclusive count excludes the listed
subtrees below that scope.

| Scope | Exclusive RAMs | RAMs including children |
|---|---:|---:|
| XSCore | 346 | 346 |
| XSTile | 174 | 520 |
| OpenLLC | 29 | 29 |
| XSTop | 371 | 920 |
| SimTop | 19 | 939 |

The 522 WideSystem wrappers include the test host RAM and some arrays
represented by registers in the reference. The stock rows include
interconnect queues, DiffTest and the full OpenLLC. Every unpaired
group is marked unmapped. A missing RAM row alone cannot establish
whether the function is missing, packed into another memory or held in
registers. Black boxes and external models are outside this count.

[MBIST](mbist.csv) independently checks the 397 tile SRAMs by block,
depth, width and RW count against the three generated manifests.
The 402 test nodes cover 246 frontend, 62 memory-block and 89 L2 arrays.
Six nodes select different lanes of the same 4 × 786 PTW array.
Mask granularity and latency in this file come from the macro name.

[Physical register files](registers.csv) lists five separately emitted
register banks outside the RAM count. The stock integer file stores
223 words with x0 omitted. Twelve logical readers have four bank
addresses each and there are nine write ports. Pyrope's
`WideSystem.cpu.back.dp.bank` has 224 × 64 bits, 27 read ports and 13
write ports. Floating-point, vector and vector-length files still need
individual mappings. This supplemental list covers named physical
register files only.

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
* All four instruction and eight data tag arrays now have one
  shared address each. A waiting instruction miss releases the bank
  for prefetch. L1D consumes a snoop on the next tag cycle and blocks
  the stale key. L1 tags still preserve unchanged ways by reading the
  row, while stock uses two masked lanes per row.
* The ahead BTB and TAGE use different packing and access patterns. The
  other queues and predictor structures remain unpaired. In particular
  the expanded ROB payload uses 1,280 rows with up to 64 retirement reads
  per field. Its storage cost cannot be inferred from 160 logical entries.
