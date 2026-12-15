# xiangshan/XSCore

The full XiangShan core (`XSCore`) of `MinimalRob16Config` (see `../Mini16`),
translated to Pyrope with `lhd compile verilog --top XSCore` and cleaned module by
module. Main sample for ASPLOS27.

## Verilog

`XiangShan/build/rtl_mini16_nocg_lhd2/` (1576 modules under XSCore):
clock gating off (`XS_NO_CLOCK_GATE=1`), the same hand patches as Mini16, and
clocks taken out of structs. The raw Pyrope compiles with lhd 6c863f39c after one
workaround: `MissQueue` reads `io_queryMQ[...].req.bits.cancel` through a 4-bit
vector (lhd false combinational loop, reported to Jose).

## pyrope2 (cleaned modules)

| Module | Raw lines | Clean lines | LEC vs Verilog |
|---|---:|---:|---|
| L1FlagMetaArray | 13,231 | 188 | PROVEN-full, 5 s |
| L1PrefetchSourceArray | 12,967 | 267 | PROVEN-full, 159 s |
| L1ErrorMetaArray | 8,631 | 179 | PROVEN-full, 1083 s |
| L1CohMetaArray | 6,007 | 181 | PROVEN-full, 2681 s |
| AheadBtb | 27,316 | 1,194 | PROVEN-full, 27 s |

The four DCache meta arrays (`AsynchronousMetaArray.scala`) share one template:
Sets x Ways entries, writes delayed one stage (later write port wins), reads
registered per port and way, with a read bypass that differs per array. They are
written by one generator (scratch: `pyro_scratch/xs_full/clean/gen_meta.py`) from
four settings: read ports, write ports, data bits, bypass kind.

AheadBtb: the takenCounter update (4 banks x 64 sets x 4 ways of 2-bit counters,
reset / decrease / increase per counter) is one loop instead of 1024 unrolled
copies; the rest is the raw emission minus the declarations that became dead.
Its children (AheadBtbBank, AheadBtbReplacer, SRAMs) are still the raw Pyrope.

Registers keep the firtool names (`s1_way_wen_<w>_<p>_REG`, `io_resp_<r>_<w>_r*`):
the LEC pairs a reg array with scalar flops only by name (array `foo` with
`foo_0..foo_N`), so turning these into arrays leaves them unpaired and the proof
only bounded.

Scratch: `pyro_scratch/xs_full/clean/<Module>/{pyroA,pyroC,ref_sv,work}`,
LEC script `pyro_scratch/xs_full/clean/lec_mod.sh <Module> pyroC sv`.
