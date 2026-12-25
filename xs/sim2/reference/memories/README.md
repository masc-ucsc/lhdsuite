# DefaultConfig memory audit

## Per-instance tile comparison

Use the stock DefaultConfig emulator RTL from XiangShan
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`, with one source filename
per line in filelist.f. From `lhdsuite/xs`, use the LiveHD build pinned
in MODULE.bazel.

```bash
work=$(mktemp -d)
python3 -B sim2/reference/top_memory.py "$work" --rtl "$NOOP_HOME/build/rtl"
diff -u sim2/reference/memories/top-banks.csv "$work/top-banks.csv"
diff -u sim2/reference/memories/top-summary.csv "$work/top-summary.csv"
```

Use `--reuse` in place of `--rtl DIR` to repeat the reports on saved graphs.
Use a new directory after changing either design. The script elaborates
XSTile from the split RTL and WideSystem from Pyrope. Both include the
core and private L2. The system-level OpenLLC is outside this boundary.
WideSystem includes the default 512-word host, whereas the IPC monitor
uses a larger image RAM. Full memory paths and port lists are in
`stock/mem` and `top/mem` under the work directory.

The driver runs `lhd tool memory` on both graphs, then
`lhd tool diff --memory --keep-hierarchy --ref-top XSTile --impl-top WideSystem.WideSystem`
on the two lg directories. Keeping hierarchy avoids expanding unmatched
modules into a flat comparison. The [summary](top-summary.csv) reports
zero direct matches. There are 322 stock and 339 Pyrope records in
candidate groups, plus 201 stock-only and 438 Pyrope-only records.
Before banking and mask changes, 305 and 471 were one-sided. A group
can contain different numbers of instances on each side.

The [bank table](top-banks.csv) selects twelve functions by hierarchy
path independently of size. It includes all remaining inferred RAMs
under `other`. The named groups have 308 banks per side with matching
counts, depths, widths and mask lane counts. This includes L1I, L1D
and L2 data and tags, L2 replacement, ahead and main BTB, main BTB
counters and TAGE entries and useful bits.

* The reference banks register the read address. Pyrope addresses
  are combinational at the memory boundary. Both can have graph latency
  zero because the address register is outside the memory node.
* The ports count logical accesses. The registered address and write
  address can have separate IDs even on a single physical RW interface.
  TAGE entries, main BTB payloads and counters read both prediction
  and training rows in Pyrope. Ahead BTB has four reads at three
  addresses. Stock has one read per bank. These need scheduling and
  training metadata changes before the interfaces can match.
* Outstanding stock shapes include eight 512 by 128 L2 metadata arrays,
  sixteen 64 by 114 micro-TAGE arrays and eight 4 by 20 main BTB counter
  write buffers. The Pyrope path uses distributed state for some of these.
* Stock has 520 inferred RAMs (26,906,206 bits) plus three unclassified
  records. Eight DiffTest RAT buffers alone account for 3,973,120 bits.
  Pyrope has 768 inferred RAMs (22,928,770 bits) and 3,164 combinational
  arrays. The diff includes nine of those arrays. Neither total is a
  physical SRAM area estimate. The remaining bit counts cannot establish
  correspondence or timing equivalence.

## Earlier SimTop and generated Verilog inventory

The following commands and tables describe an earlier checkpoint. Its
Pyrope baseline predates the current banking changes.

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
