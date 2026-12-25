# Shared Chipyard hardware

Rocket, BOOM, Gemmini and XiangShan import these files directly.

- `RVCExpander` takes an ISA profile. BOOM uses the RV64 default. Rocket
  supplies its XLEN, compressed instruction and move expansion settings.
- `CSRMap` defines register addresses for the consumers. Each core checks which
  registers its configuration implements and applies its own write side effects.
- `AMOALU` provides the unmasked 32- or 64-bit result for Rocket.
  `masked` merges active bytes into the original 64-bit word for BOOM.
- `FloatMath` shares leading-bit selection and directed rounding.
  Rocket operates on IEEE operands. BOOM retains recoded operands,
  exception flags and its configurable pipeline stages.

The Bazel file group `//chipyard:pyrope2` stages these files for the consumers.

`Float` implements IEEE arithmetic for Rocket, Gemmini and XiangShan.
Rocket and XiangShan share scalar instruction decode, format selection
and NaN boxing in `FloatExec`. Each core controls register access, memory
ordering, exception flags and instruction retirement.
