# DefaultConfig memory audit

## Integrated core at dcb7f803

[Tile totals](integrated/top-summary.csv), [banks](integrated/top-banks.csv),
[block summaries](integrated/block-summary.csv) and [deltas](integrated/block-delta.csv)
use LiveHD ca408b3e6. Run the commands below with the integrated directory
as the comparison target. The XSTile graph was reused from the same
pinned DefaultConfig build.

The two roots cover different hardware. XSTile ends at the private L2.
WideSystem also contains the LLC and test host. The Pyrope graph reports
1,395 inferred RAMs with 311,098,064 bits. The 32 memories under the
four L2 slices' LlcDirectory instances account for 287,113,216 bits.
Removing just those leaves 23,984,848 bits. Stock has 520 inferred RAMs
with 26,906,206 bits, including DiffTest state. Neither figure measures
physical area.

The hierarchical diff counts 523 stock records and 1,404 Pyrope
records. It groups 364 and 409 respectively, with zero direct pairs.
The separate hierarchy-based audit finds 324 banks on each side of the
14 named groups with the same depths, widths and write lanes.
Matching signatures cover all 36 stock I-cache and 40 D-cache RAMs,
eight ahead BTB banks and 128 TAGE banks. Main BTB has 32 matching
signatures out of 48 stock banks. The L2 data and directory groups
match 72 shapes and 16 address signatures. None of the 72 match the
full signature, including registered addresses. The store buffer
includes three new arrays for outstanding store data, masks and keys.
Registers and inferred memories still differ substantially in the backend.

## Previous per-instance tile comparison

Use the stock DefaultConfig emulator RTL from XiangShan
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`, with one source filename
per line in filelist.f. From `lhdsuite/xs`, use the LiveHD build pinned
in MODULE.bazel.

```bash
work=$(mktemp -d)
python3 -B sim2/reference/top_memory.py "$work" --rtl "$NOOP_HOME/build/rtl"
python3 -B sim2/reference/block_memory.py "$work" --jobs 4
diff -u sim2/reference/memories/block-summary.csv "$work/blocks/summary.csv"
diff -u sim2/reference/memories/block-delta.csv "$work/blocks/delta.csv"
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
zero direct matches. There are 338 stock and 350 Pyrope records in
candidate groups, plus 185 stock-only and 357 Pyrope-only records.
The previous checkpoint had 185 and 359 one-sided records. These are
records outside shape groups. A group can contain different numbers
of instances on each side.

The [bank table](top-banks.csv) selects fourteen functions by hierarchy
path independently of size. It includes all remaining inferred RAMs
under `other`. The named groups have 324 banks per side with matching
counts, depths, widths and mask lane counts. The inventory includes
L1I, L1D and L2 data and tags, L2 replacement, metadata and origin,
ahead and main BTB, main BTB counters and TAGE entries and useful bits.

Stock has 520 inferred RAMs (26,906,206 bits) plus three unclassified
records. Eight DiffTest RAT buffers alone account for 3,973,120 bits.
Pyrope has 698 inferred RAMs (23,459,468 bits) and 7,915 combinational
arrays. The diff includes nine of those arrays. Neither total is a
physical SRAM area estimate.

## Block tops

The [block report](block-summary.csv) selects the elaborated module
at each path with `lhd tool tree`, then uses it as the root of a fresh
`lhd tool memory` inventory. The [remaining signatures](block-delta.csv)
show both sides of each difference. Restrict the script with e.g.
`--block AheadBtb --block Directory0` in a separate report directory
or rerun without filters to restore the complete report. Use
`--strict --block AheadBtb` to require a nonempty, complete RAM
signature match. With `--strict`, the full set currently exits with
status 1 and writes the deltas for diagnosis.

Each row independently counts inferred RAMs with multiplicity. Parent
and child scopes overlap. The frontend boundaries differ because
WideSystem has a separate instruction cache and instruction buffer.
The backend boundaries also differ in their inclusion of load and store
queues. A zero means the tool found no inferred RAM at that root.
Register implementations and unclassified cells are outside this count.

* Shape overlap counts depth, width and write lanes. RW overlap adds
  read and write counts. Address overlap adds distinct read, write and
  combined address counts. Signature overlap adds reported latency,
  number of registered read addresses and ordering. Unknown fields
  stay blank and cannot contribute to signature overlap.
* The final two columns are the separate LiveHD memory diff, which
  can also count other kinds of state. A blank means at least one
  inventory had no inferred RAM, so the script skips structural pairing.
  The raw inventories and diffs are in `$work/blocks/*.jsonl`.
* All eight ahead BTB banks have matching signatures. A register holds
  the predecessor read address. The prediction queue saves the original
  hit, attribute, position and target bits for later training. An
  outstanding write waits when a read owns the bank. The directed test
  is `sim2/ahead.prp`.
* Each of four L2 directories has ten RAMs, including two 512 by 128
  metadata banks and two 512 by 8 reuse banks, all four with eight write
  lanes. The coherence record carries dirty state, prefetch and data
  errors. Full protocol behavior, alias tracking and prefetch source
  propagation remain incomplete. See `sim2/tagTiming.prp` for masked
  writes and dirty eviction.
* The 128 TAGE banks and 40 main BTB payload and counter banks now
  agree on the full signature. The FTQ carries prediction-time rows
  through to training. Incorrect directions or mispredictions trigger
  TAGE rereads with bank arbitration. The remaining main BTB arrays
  differ, including replacement and repair state.
* All 36 stock I-cache and 40 stock D-cache bank signatures occur in
  Pyrope. I-cache uses the next fetch address and checks the range
  covered by each registered request. D-cache selects the oldest S1
  user per bank and checks the returned set at S2. The locked D grant
  supplies the victim read address before installation. Matching the
  stock PLRU registers removed a 256 by 3 array with six reads and
  five writes. The I-cache also no longer allocates an unused 256 by 8
  policy array in Directory. Its three remaining extra RAMs hold miss
  keys (14 by 58), victim ways (14 by 2) and pipeline state (1 by 64).
  D-cache has fifteen additional inferred RAMs.
* Including the ahead BTB, 252 of the 324 selected banks match these
  signatures. L2 still uses combinational addresses for the 72 selected
  directory and data banks. The remaining L2 arrays also differ. The
  register can sit outside the memory node even at graph latency zero.
* Backend inferred RAMs decreased from 192 to 190 when the snapshot
  rings switched to per-slot registers. The previous free-list and
  rename-table arrays had four rows of 9 and 256 bits. Each RAW and RAR
  cell now has local registers for parallel comparison. Neither side
  reports RAMs for those two blocks. The per-lane decode and dispatch
  registers also no longer infer arrays. The ROB, queues, register
  files and stock instrumentation still need separate reconciliation.

Matching RAM signatures alone does not prove corresponding contents,
cycle behavior, or physical port sharing.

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
addresses each and there are nine write ports. The current Pyrope
integer file at `cpu.back.dp.rf.rows` uses four 56 × 64 arrays. Each
has 12 registered read addresses and nine writes. Physical zero always
reads as zero and ignores writes. Stock maps the integer file to flops.

The Pyrope ROB has 24 arrays of instruction payloads and one 1,280 × 9
array at `cpu.back.ring.banks.owner` with 12 reads and eight writes.
It maps each result to a physical entry and half. Stock has no inferred
ROB RAMs. The eight banks of 20 control entries are registers.

Floating-point, vector and vector-length files still need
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
