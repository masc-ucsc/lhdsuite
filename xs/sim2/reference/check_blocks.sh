#!/usr/bin/env bash
# Compare time-aligned ports with the complete DefaultConfig elaboration.
set -euo pipefail
cd "$(dirname "$0")/../.."
export NOOP_HOME=$(realpath "${NOOP_HOME:?Set NOOP_HOME to the pinned XiangShan checkout}")
export RTL=$(realpath "${RTL:-$NOOP_HOME/build/rtl}")
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
work=$(realpath "$work")
echo "Block comparisons in $work"
WORK="$work/refill" sim2/reference/check_refill.sh
python3 sim2/reference/rename_pair.py >"$work/rename_pins.svh"
python3 sim2/reference/lfst_pair.py >"$work/lfst_pins.svh"
for src in backend/pyrope2/RenameTable.prp mem/pyrope2/SSIT.prp mem/pyrope2/LFST.prp backend/pyrope2/VectorDivide.prp; do
  top=$(basename "$src" .prp)
  unit=${top%Table}
  pair=${unit}Pair
  "${LHD:-lhd}" compile "$src" --workdir "$work/build_$unit" --emit "$work/generated_$top.v" --diag-fmt pretty
  # Give the two elaborations distinct module names in the same simulation.
  sed "s/^module $top(/module Py$unit(/" "$work/generated_$top.v" >"$work/Py$unit.v"
  verilator --binary --timing --top-module "$pair" -j "${JOBS:-8}" -Wno-fatal \
    -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" -I"$work" \
    -y "$RTL" --Mdir "$work/obj_$unit" "$work/Py$unit.v" \
    "sim2/reference/$pair.sv" >"$work/$unit.log" 2>&1 || {
      tail -40 "$work/$unit.log" >&2
      exit 1
    }
  "$work/obj_$unit/V$pair" | tee "$work/$unit.results"
  grep -q '^PASS ' "$work/$unit.results"
done
