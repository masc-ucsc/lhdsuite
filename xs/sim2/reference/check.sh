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
# Place only the temporary test wrappers in the upstream test sources. Mill
# resolves Core, utility, Rocket, etc. from that checkout's native build.
(
  cd "$NOOP_HOME"
  wrapper=$(mktemp --suffix=.scala src/test/scala/CompareXXXXXX)
  bank_wrapper=$(mktemp --suffix=.scala src/test/scala/CompareBanksXXXXXX)
  trap 'unlink "$wrapper"; unlink "$bank_wrapper"' EXIT
  cat "$root/sim2/reference/"{IndexReference,CompareReference,ComponentReference}.scala >"$wrapper"
  cp "$root/sim2/reference/BankReference.scala" "$bank_wrapper"
  mill -i -j "${JOBS:-6}" 'xiangshan[].test.runMain' EmitComponents "$work/Reference.sv"
  mill -i -j "${JOBS:-6}" 'xiangshan[].test.runMain' EmitBanks "$work/Banks.sv"
)
# CIRCT appends separate verification-layer files using split markers.
# Icarus cannot bind those modules. Keep the design and all its submodules.
sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Reference.sv" >"$work/design.sv"
for src in backend/pyrope2/AgeDetector.prp backend/pyrope2/SRT16.prp frontend/pyrope2/MicroBtb.prp cache/pyrope2/DataStorage.prp sim2/reference/Policy.prp sim2/reference/IndexUnit.prp backend/pyrope2/VectorCompare.prp; do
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

# The bank test also needs the clock gate model before the verification files.
sed -e '/^\/\/ ----- 8< ----- FILE "verification\//,$d' \
    -e 's/\bDataStorage\b/ReferenceStorage/g' "$work/Banks.sv" >"$work/ref.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s BankPair -o "$work/banks" \
  "$work/ref.sv" "$work/DataStorage.v" sim2/reference/BankPair.sv 2>"$work/banks.log" || {
  tail -40 "$work/banks.log" >&2
  exit 1
}
vvp "$work/banks" | tee "$work/bank-comparison.log"
grep -q '^PASS ' "$work/bank-comparison.log"
if grep -Eq '^(FATAL|ERROR):' "$work/bank-comparison.log"; then exit 1; fi

sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Banks.sv.policy" >"$work/policy.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s PolicyPair -o "$work/policy" \
  "$work/policy.sv" "$work/Policy.v" sim2/reference/PolicyPair.sv 2>"$work/policy.log" || {
  tail -40 "$work/policy.log" >&2
  exit 1
}
vvp "$work/policy" | tee "$work/policy-comparison.log"
grep -q '^PASS ' "$work/policy-comparison.log"

sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Reference.sv.divider" >"$work/divider.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s DividerPair -o "$work/divider" \
  "$work/divider.sv" "$work/SRT16.v" sim2/reference/DividerPair.sv 2>"$work/divider.log" || {
  tail -40 "$work/divider.log" >&2
  exit 1
}
vvp "$work/divider" | tee "$work/divider-comparison.log"
grep -q '^PASS ' "$work/divider-comparison.log"

sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Reference.sv.index" >"$work/index.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s IndexPair -o "$work/index" \
  "$work/index.sv" "$work/IndexUnit.v" sim2/reference/IndexPair.sv 2>"$work/index.log" || {
  tail -40 "$work/index.log" >&2
  exit 1
}
vvp "$work/index" | tee "$work/index-comparison.log"
grep -q '^PASS ' "$work/index-comparison.log"
sed '/^\/\/ ----- 8< ----- FILE /,$d' "$work/Reference.sv.compare" >"$work/compare.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s ComparePair -o "$work/compare" \
  "$work/compare.sv" "$work/VectorCompare.v" sim2/reference/ComparePair.sv 2>"$work/compare.log" || {
  tail -40 "$work/compare.log" >&2
  exit 1
}
vvp "$work/compare" | tee "$work/compare-comparison.log"
grep -q '^PASS ' "$work/compare-comparison.log"
