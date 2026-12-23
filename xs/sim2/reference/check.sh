#!/usr/bin/env bash
# Generate the pinned upstream RTL and run a simultaneous stimulus comparison.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export NOOP_HOME=$(realpath "${NOOP_HOME:?Set NOOP_HOME to a populated XiangShan checkout}")
revision=d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2
if [[ $(git -C "$NOOP_HOME" rev-parse HEAD) != "$revision" ]]; then
  echo "Expected XiangShan $revision" >&2
  exit 1
fi
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
work=$(realpath "$work")
echo "Component comparison in $work"
# Place only the temporary test wrapper in the upstream test sources. Mill
# resolves Core, utility, Rocket, etc. from that checkout's native build.
(
  cd "$NOOP_HOME"
  wrapper=$(mktemp --suffix=.scala src/test/scala/CompareXXXXXX)
  trap 'unlink "$wrapper"' EXIT
  cp "$root/sim2/reference/ComponentReference.scala" "$wrapper"
  mill -i -j "${JOBS:-6}" 'xiangshan[].test.runMain' EmitComponents "$work/Reference.sv"
)
# CIRCT appends separate verification-layer files using split markers.
# Icarus cannot bind those modules. Keep the design and all its submodules.
sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Reference.sv" >"$work/design.sv"
for src in backend/pyrope2/AgeDetector.prp frontend/pyrope2/MicroBtb.prp; do
  top=$(basename "$src" .prp)
  "${LHD:-lhd}" compile "$src" --workdir "$work/build_$top" --emit "$work/$top.v" --diag-fmt pretty
done
iverilog -g2012 -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" \
  -s Pair -o "$work/pair" "$work/design.sv" sim2/reference/Pair.sv \
  "$work/AgeDetector.v" "$work/MicroBtb.v" 2>"$work/iverilog.log" || {
  tail -40 "$work/iverilog.log" >&2
  exit 1
}
vvp "$work/pair" | tee "$work/comparison.log"
grep -q '^PASS ' "$work/comparison.log"
if grep -Eq '^(FATAL|ERROR):' "$work/comparison.log"; then exit 1; fi
