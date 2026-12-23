# Shared Rocket and BOOM hardware

Both tiles import these files directly. They have no dependency on either tile.

- `RVCExpander` takes an ISA profile. BOOM uses the RV64 default. Rocket
  supplies its XLEN, compressed instruction and move expansion settings.
- `CSRMap` defines register addresses for both cores. Each core checks which
  registers its configuration implements and applies its own write side effects.
- `AMOALU` provides the unmasked 32- or 64-bit result for Rocket.
  `masked` merges active bytes into the original 64-bit word for BOOM.
- `FloatMath` shares leading-bit selection and directed rounding.
  Rocket operates on IEEE operands. BOOM retains recoded operands,
  exception flags and its configurable pipeline stages.

The Bazel file group `//chipyard:pyrope2` stages these files for both cores.
