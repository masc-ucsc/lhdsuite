#!/usr/bin/env bash
# Run from any directory. Leave the work directory intact for diagnostics.
set -euo pipefail
if [[ $# == 2 ]]; then
  export LHD="$TEST_SRCDIR/$1" LHD_SIMRT="$TEST_SRCDIR/$2"
  WORK="$TEST_TMPDIR"
  cd "$TEST_SRCDIR/_main/gemmini"
else
  cd "$(dirname "$0")/.."
fi
tool=$(command -v "${LHD:-lhd}")
work=${WORK:-$(mktemp -d)}
echo "Gemmini logs in $work"
sources=(Arithmetic CounterFile DMA ExecuteController FloatingPoint Gemmini GemminiConfig GemminiISA LoopConv LoopMatmul MemoryLink Normalizer ReadAhead ReservationStation Scratchpad SpatialArray)
mkdir -p "$work/gemmini/pyrope2"
for lib in rocket chipyard; do
  ln -sfn "$PWD/../$lib" "$work/$lib"
done
for file in "${sources[@]}"; do
  cp "pyrope2/$file.prp" "$work/gemmini/pyrope2/"
done
check() {
  local name=$1
  shift
  echo "$name"
  "$tool" "$@" --workdir "$work/$name" --diag-fmt pretty > "$work/$name.log" 2>&1 || {
    cat "$work/$name.log"
    exit 1
  }
}
for profile in ${PROFILES:-standard tiny tiled shared lean chip largeChip normalized fp16 bf16 fp32 bf16x8}; do
  # Specialize just the top-level default, preserving the relative import tree.
  sed "s/C=cfg.standard/C=cfg.$profile/" pyrope2/Gemmini.prp > "$work/gemmini/pyrope2/Gemmini.prp"
  check "$profile" compile "$work/gemmini/pyrope2/Gemmini.prp"
done
for test in sim2/*.prp; do
  check "$(basename "$test" .prp)" sim "$test" --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true
done
for file in "${sources[@]}"; do
  "$tool" pyrope style "pyrope2/$file.prp" --diag-fmt pretty
done
