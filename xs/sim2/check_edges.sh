#!/usr/bin/env bash
# Compare the same Pyrope design on the native simulator and emitted RTL.
set -euo pipefail
cd "$(dirname "$0")/.."
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
work=$(cd "$work" && pwd)
echo "Edge traces in $work" >&2
tool=${LHD:-lhd}
bench="$work/xs/sim2/Edge.prp"
python3 -B sim2/ipc/prepare.py "$work" counter
python3 -B sim2/rtl.py --wide --wide-top "$@" >"$work/xs/core/pyrope2/WideSystem.prp"
python3 -B sim2/rtl.py --wide --trace --pyrope "$@" >"$bench"
python3 -B sim2/rtl.py --wide --trace "$@" >"$work/Bench.sv"
"$tool" sim "$bench" --workdir "$work/native" --set sim.vcd=false \
  --set sim.init_zero=true --set compile.unknown_zero=true --diag-fmt pretty >"$work/native.log" 2>&1 || {
  tail -20 "$work/native.log" >&2
  exit 1
}
"$tool" compile "$work/xs/core/pyrope2/WideSystem.prp" --workdir "$work/design" --emit "$work/WideSystem.v"
verilator --binary --max-num-width 262144 --timing -j "${JOBS:-12}" -Wno-fatal -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" \
  --top-module Bench --Mdir "$work/obj" "$work/WideSystem.v" "$work/Bench.sv" >"$work/build.log" 2>&1 || {
  tail -20 "$work/build.log" >&2
  exit 1
}
"$work/obj/VBench" >"$work/verilator.log" 2>&1 || {
  tail -20 "$work/verilator.log" >&2
  exit 1
}
python3 -B sim2/edge_trace.py "$work/native.log" "$work/verilator.log"
