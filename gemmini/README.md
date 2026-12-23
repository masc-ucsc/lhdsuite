# Gemmini

The configurable RoCC accelerator starts at [Gemmini.prp](pyrope2/Gemmini.prp).
It targets Chipyard's Gemmini revision `b82d49cca798a59f010488a6f6de7243f0616536`.
The previous [standalone TPU](#standalone-tpu) remains a separate benchmark.
Its Verilog, generated Pyrope, hand translation, test vectors and equivalence
results cover the standalone design only.

## Build and configure

From the suite root, run `bazel test //gemmini:accelerator_test`. With a local
LiveHD build, run the same checks and build a custom instance as follows.

```sh
cd gemmini
export LHD=/path/to/livehd/bazel-bin/lhd/lhd
LHD="$LHD" sim2/check.sh
./configure.py tiny --lhd "$LHD" --out /tmp/gemmini4 \
  --set meshRows=4 --set meshColumns=4 --set spMatrices=32 --set accMatrices=16
```

The last command builds a standalone source tree with its two floating-point
imports and writes `gemmini_params.h` in the output directory. Use `--header`
to name the header and `--opcode` for the host's custom opcode index. The
header exposes geometry, features and scaling macros. Host code must supply
the RoCC instruction glue. The low-precision floating-point element type is
a 16-bit encoding. Software must convert it before host-side arithmetic.

[GemminiConfig.params](pyrope2/GemminiConfig.prp) is the source of the
defaults and named profiles. Pass a constant configuration to the top with
`Gemmini<C=cfg.lean>`. The default is a 16×16 signed integer array.
The other profiles are tiny, tiled, lean, chip, largeChip, shared, normalized,
fp16, bf16, bf16x8 and fp32. `PROFILES="tiny lean"` limits the compile sweep.

| Option group | Meaning |
|---|---|
| tileRows, tileColumns, meshRows, meshColumns | The products on the two axes must give the same power-of-two dimension. Weight-stationary integer tiles can reduce tileRows products per step. |
| dataflow | 0 selects output stationary, 1 weight stationary, 2 selects at run time. The two hardware loop instructions use WS. |
| inputBits, weightBits, outputBits, accBits, floatExp | Equal input and weight widths. Zero exponent bits select signed arithmetic. Floating-point profiles reuse Rocket's IEEE helpers. |
| spBanks, accBanks, accSubBanks, spCapacityKB, accCapacityKB | Explicit spMatrices and accMatrices override KiB sizes. Each bank holds complete tiles. |
| dmaBusWidth, dmaMaxBytes, maxInFlightMemReqs | Width in bits, read-ahead window in bytes and available source IDs. Aligned physical rows use a reorder buffer. Other transfers use natural subwords or individual bytes. |
| tlbSize, useSharedTLB, useTLBRegisterFilter | Direct-mapped entries, shared or per direction, with an optional last-translation register. |
| ldQueueLength, stQueueLength, exQueueLength, reservationLd, reservationSt, reservationEx | The queue and reservation counts together bound the buffered commands per class. |
| hasLoopConv, hasTrainingConvs, hasDwConvs, hasFirstLayerOptimizations, hasMaxPool | Convolution expansion, training layouts, depthwise operations, pixel repetition and pooling. |
| mvinScale, mvinScaleAcc, mvinScaleShared, accScale, hasNonlinearActivations, hasNormalizations | Input and accumulator scaling, ReLU, integer polynomial activation and two statistics contexts. |

## Host and memory contract

* Supply a decoded command with the 7-bit function, two 64-bit operands
  and destination register. Hold it until ready. Counter results stay
  valid until responseReady. Issue a gate command while idle to resume
  a gated accelerator. FLUSH bypasses queued commands for fault recovery.
* [GemminiISA](pyrope2/GemminiISA.prp) defines the primitive commands.
  Local addresses use the upper bits for accumulator selection, addition,
  full-width reads and normalization. The column count starts at bit 32
  and the row count at bit 48. Configure the execution, load and store
  strides and scale factors before the first transfer.
* [MemoryLink](pyrope2/MemoryLink.prp) carries TileLink-UL Get and
  PutFullData requests. Echo the source ID on the return channel. Assert
  valid independently of ready and keep response data stable until accepted.
  With virt enabled, hold the address context until idle. Supply a
  permission-checked page number or a fault in response to walk.valid.
  Flush before changing the address space. FLUSH bit 0 skips the fault
  when set and retries it when clear.
* In shared mode the integrator supplies a combinational row read and
  commits masked writes on the clock edge, including extAccumulate.
  useTLExtMem exposes byte addresses relative to tlExtMemBase. The dedicated
  port flag selects the intended host routing. The host provides the actual
  interconnect adapter. simulationEvents exposes the event vector for tracing.

## Coverage

The drivers exercise both dataflows, split and transposed products,
convolution, max pooling, accumulation, zero and repeated rows, local copies,
out-of-order read responses, counter snapshots, a page fault and retry,
integer rounding, layer normalization and floating-point MACs. The
integration test uses a byte-addressed memory model with backpressure.

This implementation issues commands in order and buffers the matrix operands.
It does not reproduce the overlapping Chisel issue policy, systolic cycle
schedule, precise event timing, Rocket PTW or Diplomacy network. Queue
partitioning, scale pipelines, SRAM port timing and convolution optimizations
differ. Integer scaling uses a widened product and one rounding step.
The statistics paths use integer division. HardFloat rounding at intermediate
steps, nonlinear functions, exceptions and all combinations of training
layouts remain unverified against Chipyard. Only the original standalone
benchmark has RTL equivalence results.

## Standalone TPU

ucb-bar Gemmini (Chisel DNN accelerator generator) as a standalone TPU-like
core: a 4x4 systolic mesh of PEs (8-bit inputs, 32-bit accumulators,
`Mesh` -> `Tile` -> `PE_16`/`MacUnit`), `MeshWithDelays` (input skew,
transposer, tag queue) and `AccumulatorMem` (64x128 two-port SRAM), without the
RoCC/rocket-chip front end. The non-RISC-V, loop-rich design of the suite.

The [gated DMA tracker comparison](controller/README.md) extracts the load controller’s command tracker and exercises its reset, backpressure and wake-up behavior independently of the mesh.

## Layout and status (2026-11-06, lhd c53e1728c)

| Dir | Contents | Status |
|---|---|---|
| `verilog/` | `GemminiTPU.sv` (15 modules, 4,425 lines) + `GemminiSimTop.sv` (flat-port sim wrapper) | Chisel 6.2.0 emit of the standalone extraction in `/mada/users/frabieik/gemmini_tpu` (`sbt "runMain gemmini.Top"`); rocket-chip/hardfloat/Diplomacy replaced by local stubs |
| `pyrope/` | 15 modules, `lhd compile verilog --top GemminiTPU` + `manifest.json` (3,865 lines) | PROVEN-full vs the Verilog with `mem_64x128` trusted (see LEC) |
| `pyrope2/` | 11 modules cleaned, 1,177 lines (-70%) | GemminiTPU top PROVEN-full vs the Verilog in 8 s (4.6 s on lhd 7ab162cd7 after Jose's array-port Mesh); each module PROVEN-full vs the previous step and vs the Verilog |
| `sim/` | `gemmini_tb.prp`, `GemminiSimTop.prp`, `gemmini_tb_verilator.cpp` | same checksum from lhd sim (pyrope, pyrope2, Verilog) and Verilator |
| `Mesh8/` | the same core regenerated with an 8x8 mesh | see `Mesh8/README.md` |

| Module | raw | pyrope2 | How |
|---|---|---|---|
| Queue1_AccumulatorReadResp | 1,692 | 31 | one-entry flow queue rewritten from its semantics |
| Mesh | 843 | 396 | 16 Tiles in one row/col loop; the rest is the scalar registers LEC pairs with the Verilog flops. Ports and per-tile families are arrays (`io_in_a:[4]U8`, one entry per row/column; Jose, 6e3136b), so the loop indexes entries instead of slicing packed vectors |
| MeshWithDelays | 371 | 305 | hand rewrite, no loop (skew-chain registers keep their emitted names) |
| AccumulatorMem | 146 | 79 | named the pipelined-write fields and hazards |
| PE_16 | 134 | 44 | one rounding shift inlined (a `comb` helper here cost 18% sim) |
| TagQueue | 118 | 38 | entry loop |
| AlwaysOutTransposer | 110 | 38 | PE instances declared bottom-right first, so no forward wires; no loop (loop and reg-array forms only reach PROVEN-bounded) |
| Queue6_TagWithIdAndTotalRows | 84 | 39 | named pointers and full/empty |
| TwoPortSyncMem | 56 | 16 | byte-mask lanes in one loop |
| GemminiTPU | 142 | 46 | direct port wiring instead of packing and unpacking through wide vectors |
| Tile | 40 | 16 | direct wiring |

Left raw: the memories (`mem_64x128`, `ram_6x7`), PE and MacUnit (already
small).

Simulation: the bench runs 25k cycles (`sum=6362616511205422611`); the
standalone check is 200k cycles (`sum=8485392126227624009`). On lhd c53e1728c
the `Mesh` loop made lhd sim of `pyrope2/` about 9-16x slower than `pyrope/`
(case20, a loop codegen issue reported to Jose; ~100x at 8x8, ~1000x at 16x16).

Jose's loop-sim fixes (livehd 7ab162cd7, 2026-11-07) plus the array-port Mesh
close most of it (standalone, kaffirlime, same checksums):

| Size | `pyrope/` | `pyrope2/` on c53e1728c | `pyrope2/` on 7ab162cd7 |
|---|---|---|---|
| 4x4, 200k cycles | 524k | 32.6k | 376k (array ports) |
| 8x8, 25k cycles | 115k | 1.1k | 13.2k packed ports, 27.6k array ports |
| 16x16, 5k cycles | 23k | 38 | 118 packed ports (array ports: 101, Mesh LEC timeout) |

## Bench results (2026-11-06, lhd c53e1728c, kaffirlime)

All 14 `gemmini_*` targets pass.

| Target | Result |
|---|---|
| `gemmini_sim_pyrope` / `_pyrope2` / `_verilog` / `_verilator` | 263k / 28.7k / 236k / 71.0k cycles/s |
| `gemmini_synth` | 358,088 gates, 2.89 mm2, 34.0 ns |
| `gemmini_synth_incremental` | PASSED in 360 s (edit: one `MacUnit` output inverted) |
| compile, compile_incremental, lec_incremental, sim_incremental | PASSED |

## LEC notes

The emitted 64x128 accumulator SRAM (`mem_64x128`) does not discharge in
30 min, and it takes `TwoPortSyncMem` and the top with it; everything else
(mesh, PEs, MACs, transposer, queues) proves. The bench trusts that one def
(`lec_trust`), which the verdict discloses ("PROVEN under 1 trusted def").

```bash
(cd gemmini/pyrope2 && lhd compile GemminiTPU.prp --top GemminiTPU --set compile.upass.inline=false --emit-dir lg:/tmp/impl)
(cd gemmini/verilog && lhd compile verilog --top GemminiTPU --emit-dir lg:/tmp/ref -- -F filelist.f -DSYNTHESIS)
lhd lec --impl lg:/tmp/impl --ref lg:/tmp/ref --top GemminiTPU --set formal.effort=proof --set formal.lec.trust=mem_64x128
```

## Sizes

The mesh size is a Chisel parameter in `gemmini_tpu`: `Top.scala` reads
`GEMMINI_MESH` (default 4). The 8x8 lives in `Mesh8/`; 16x16 is a
regeneration away, and the `gen_*.py` scripts in
`/mada/users/frabieik/pyro_scratch/gemmini8/gen/` produce its Mesh,
MeshWithDelays and transposer cleanups from the raw emit.
