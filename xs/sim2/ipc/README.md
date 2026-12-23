# Whole-core retirement diagnostics

These tests locate disagreements. The two systems still differ in hardware and timing. Do not use these numbers as evidence of language compactness, design equivalence or relative performance.

## Reproduce

Use a clean XiangShan checkout at `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2` with its pinned submodules. Use the standard single-hart DefaultConfig, OpenLLC and the bundled NEMU library. Keep the default unbatched, uncompressed DiffTest trace and the generated headers from that exact build. The run below used Verilator 5.032, Mill 0.12.17, Java 17 and GCC 14. Use the LiveHD revision from the suite's MODULE.bazel and its simulation runtime.

```sh
export NOOP_HOME=/path/to/XiangShan
make -C "$NOOP_HOME" -j48 emu CONFIG=DefaultConfig DISABLE_PERF=1 DISABLE_ALWAYSDB=1 \
  OPT_FAST=-O0 EMU_OPTIMIZE="-O3 -Wno-fatal" MILL_BUILD_ARGS="-j 12"
# In lhdsuite/xs
python3 programs/assemble.py --qemu
sim2/ipc/check.sh dependent hot conflict throughput integer replay vmove
sim2/ipc/check.sh vindex vector divide
```

The second command group exercises the outstanding vector issue. With no names the script runs all ten and returns failure if any are incomplete. Each emulator run starts from reset. The cycle caps end the seven completed runs just after the first breakpoint, before unhandled traps enter the empty machine trap vector. Set CYCLES to investigate changes to those bounds. A timeout, a missing signature byte or an unexpected trap fails the test. The script prints the work directory with binaries, raw DiffTest streams, text events and per-instruction CSVs. The independent QEMU runs use a user-mode exit wrapper and check the same signature at both VLEN settings.

## Measurement

* Boot the identical machine image at 0x80000000. XiangShan uses 128 MiB of simulated RAM. The Pyrope standard wide system has 128 KiB of backing SRAM with both external interfaces enabled. The images, signatures and data sets fit in both. The different memory systems remain a major timing difference.
* Keep all 16 upstream DiffTest slots in order. For a compressed ROB group, expand `1 + nFused` sequential PCs at that cycle, stepping by each instruction's encoded length. The Chisel trace reports expanded opcodes for compressed heads. Check the width flag, uncompressed heads, total count, ordered PCs, first breakpoint and masked signature stores. Pyrope checks the breakpoint and memory signature in simulation. NEMU checks XiangShan. This does not compare every register or all intermediate memory effects between cores.
* Measure cycles from the first guest retirement through the last inclusive. Exclude boot, initial cache clearing and the final trap on both systems. This differs from the reset-to-breakpoint window used in the two-Pyrope-system regression. Never divide a partial instruction count by elapsed cycles for a failed program.
* [Results](results.csv) record absolute gaps between consecutive retirements in each design. For example, `9@0x80000020(58/34)` means instruction nine retired 58 cycles after instruction eight in XiangShan and 34 cycles later in Pyrope. A retirement gap can reflect an earlier instruction or resource conflict.

## Open issues from December 23, 2026

1. **Vector retirement.** In `vindex`, `vector` and `divide`, both systems reach the configuration instruction at 0x80000010. XiangShan's ROB head remains at 0x80000014 (`vid.v`) until the 15,000-cycle stuck check at cycle 23,285. Its diagnostic advances NEMU one instruction after the timeout. The printed register differences therefore do not establish an arithmetic fault. The otherwise identical `vmove` control writes and stores the expected vector. Initializing v0 or v2 with a move before the index instruction also left it unretired through cycle 8,700. Investigate vector issue, completion and the simulator before assigning a cause. Pyrope serializes vector instructions at the ROB head.
2. **Memory traffic.** The hot and conflict programs have the same 262 dynamic instructions and 40 dependent loads. Cycling through five lines in one four-way set instead of one line adds 719 cycles upstream and 455 in Pyrope. Pyrope records 2 versus 40 demand D-cache allocations including the signature store. Its L1 writes through to L2. The port retries when every replacement way is reserved. XSCache has additional ownership state, MSHR dependencies, grant and release traffic, prefetchers and a 32 MiB outer cache in this system. The miss path into host SRAM cannot reproduce those interactions. Trace request acceptance, grant beats and replay before changing latencies.
3. **Retirement and scheduling.** Instruction two retires with instruction one upstream and a cycle later in Pyrope on all seven completed images. The Pyrope ROB lacks XiangShan's compression and paired slots. Track readiness, dispatch, bypass and commit separately. The dependent chain has similar total IPC but a gap of 18 versus one cycle at retirement 205.
4. **Division and replay.** At retirement 15 in `throughput` the Pyrope gap fell from 65 to nine cycles with the SRT16 unit. The upstream group has zero gap there. The refill pipeline lengthened the full window from 180 to 192 cycles versus 143 upstream. On `replay` a divide by one now takes the special path, so an additional long dependency chain exercises speculative load recovery under stalls. Keep the original program for cross-core measurements.

### Isolating warm-loop and retirement differences

In the per-instruction CSVs for `hot` and `conflict`, the five setup
instructions precede eight 32-instruction laps. Sum the gaps at
retirements 102 through 261 to isolate the last five laps, excluding
the signature store. Run in the output directory of a successful check.

```sh
for image in hot conflict; do
  awk -F, '$1>=102 && $1<=261 {xs+=$5; port+=$6; n++}
    END {if (n!=160) exit 1; print FILENAME, xs, port}' "$image.csv"
done
```

The final five hot laps took 153 and 155 cycles respectively. The
conflict laps took 524 and 400. Thus 126 cycles of the discrepancy in
the conflict penalty remain late in the loop. Instrument L1 misses and
L2 hits through grant completion before attributing this to any one
stage.

For `dependent`, counting distinct values in the two cycle columns
gives 51 upstream cycles with a retirement and 260 in the port. After
expanding compressed groups, the largest batches contain 14 and four
guest instructions respectively. Similar total spans hide a very
different retirement distribution. The expanded count is distinct
from the number of physical commit slots.
