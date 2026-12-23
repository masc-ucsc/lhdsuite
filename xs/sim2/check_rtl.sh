#!/usr/bin/env bash
# Compile both systems and compare architectural events before reporting IPC.
set -euo pipefail
cd "$(dirname "$0")/.."
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
echo "RTL traces in $work" >&2
run_system() {
  local top=$1
  shift
  "${LHD:-lhd}" compile "core/pyrope2/$top.prp" --workdir "$work/build_$top" \
    --emit "$work/$top.v" >&2
  python3 sim2/rtl.py --trace "$@" >"$work/$top.sv"
  iverilog -g2012 -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" \
    -s Bench -o "$work/$top.bin" "$work/$top.v" "$work/$top.sv" 2>"$work/$top.log" || {
    tail -40 "$work/$top.log" >&2
    exit 1
  }
  vvp "$work/$top.bin" >"$work/$top.trace" 2>&1 || {
    tail -20 "$work/$top.trace" >&2
    exit 1
  }
}
run_system XSSystem
run_system WideSystem --wide
python3 sim2/compare_trace.py "$work/XSSystem.trace" "$work/WideSystem.trace" | tee "$work/cycles.csv"
