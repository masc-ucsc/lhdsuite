#!/usr/bin/env bash
# Run after building the pinned DefaultConfig documented in ../ipc/README.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
rtl=${RTL:-${NOOP_HOME:?Set NOOP_HOME to the XiangShan checkout}/build/rtl}
[[ $(git -C "$NOOP_HOME" rev-parse HEAD) == d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2 ]]
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
work=$(realpath "$work")
echo "Refill comparison in $work"
python3 sim2/reference/refill_pair.py "$rtl/Directory.sv" >"$work/directory_pins.svh"
for src in cache/pyrope2/Refill.prp sim2/reference/FreeWay.prp; do
  top=$(basename "$src" .prp)
  "${LHD:-lhd}" compile "$src" --workdir "$work/build_$top" --emit "$work/$top.v" --diag-fmt pretty
done
verilator --binary --timing --top-module RefillPair -j 8 -Wno-fatal \
  -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" -I"$work" \
  -y "$rtl" --Mdir "$work/obj" "$work/FreeWay.v" "$work/Refill.v" \
  sim2/reference/RefillPair.sv >"$work/build.log" 2>&1 || {
    tail -40 "$work/build.log" >&2
    exit 1
  }
"$work/obj/VRefillPair" | tee "$work/results"
grep -q '^PASS ' "$work/results"
