#!/usr/bin/env bash
# Diagnostic only. Compare each guest up to its first breakpoint.
set -euo pipefail
cd "$(dirname "$0")"
export NOOP_HOME=$(realpath "${NOOP_HOME:?Set NOOP_HOME to the XiangShan checkout with build/emu}")
revision=d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2
cache=823359466494eb56dce7d8ce1496d9f58c0c1da3
[[ $(git -C "$NOOP_HOME" rev-parse HEAD) == "$revision" ]] || { echo "Expected $revision" >&2; exit 1; }
if [[ -e $NOOP_HOME/XSCache/.git ]]; then
  [[ $(git -C "$NOOP_HOME/XSCache" rev-parse HEAD) == "$cache" ]] || { echo "Expected XSCache $cache" >&2; exit 1; }
else
  # Also accept unpacked sources from the exact pinned submodule.
  (cd "$NOOP_HOME/XSCache" && find src/main/scala -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) | grep -q '^31f74d6511065e83e3efbee592af08b5197428b4f27a3bd58d01a07630d2c39b ' ||
    { echo "XSCache sources differ from $cache" >&2; exit 1; }
fi
case "${VECTOR_PATCH:-0}" in
  0)
    git -C "$NOOP_HOME" diff --quiet HEAD -- src/main/scala || {
      echo "Stock comparison requires unmodified XiangShan Scala sources" >&2
      exit 1
    }
    profile=stock ;;
  1)
    git -C "$NOOP_HOME" apply --check --reverse "$PWD/vector.patch" || {
      echo "Expected the experimental vector changes in a separate build" >&2
      exit 1
    }
    profile=experimental-vector ;;
  *) echo "Set VECTOR_PATCH to 0 or 1" >&2; exit 1 ;;
esac
emu=$(realpath "${EMU:-$NOOP_HOME/build/emu}")
ref="$NOOP_HOME/ready-to-run/riscv64-nemu-interpreter-so"
work=$(mktemp -d "${TMPDIR:-/tmp}/xs-ipc.XXXXXXXX")
echo "$profile logs and traces in $work" >&2
{
  echo "$profile $revision"
  sha256sum "$emu" "$ref"
  if [[ $profile == experimental-vector ]]; then sha256sum vector.patch; fi
} >"$work/reference.txt"
suite=DEFAULT
if [[ ${PREDICTOR:-0} == 1 || ${CHECK_TIMING:-0} == 1 ]]; then
  PIPELINE=1
  suite=TIMING
fi
if (($# == 0)); then
  mapfile -t programs < <(python3 -B -c 'import sys, prepare; print(*getattr(prepare, sys.argv[1]), sep="\n")' "$suite")
  set -- "${programs[@]}"
fi
if [[ " $* " =~ " "(privilege|nestedvm|pages|softirq)" " && $# -ne 1 ]]; then
  echo "Run each privilege test separately" >&2
  exit 1
fi
options=()
read_options=()
if [[ ${ARCH:-0} == 1 ]]; then options+=(--arch); read_options+=(--arch); fi
if [[ ${LOAD_WAKE:-1} == 0 ]]; then options+=(--no-load-wake); fi
if [[ ${LOAD_TLB:-1} == 0 ]]; then options+=(--no-load-tlb); fi
if [[ ${RAS:-1} == 0 ]]; then options+=(--no-ras); fi
if [[ ${ABTB:-1} == 0 ]]; then options+=(--no-abtb); fi
if [[ ${TAGE:-1} == 0 ]]; then options+=(--no-tage); fi
python3 -B prepare.py "${options[@]}" "$work" "$@"
if [[ ${FP_TRACE:-0} == 1 ]]; then
  python3 -B fp_monitor.py "$work"
elif [[ ${PIPELINE:-0} == 1 ]]; then
  probes=()
  if [[ ${PREDICTOR:-0} == 1 ]]; then probes+=(--predictor); fi
  python3 -B pipeline_monitor.py "$work" "${probes[@]}"
fi
# A separately built emulator may have a different DiffTest record layout.
headers="$(dirname "$emu")/../generated-src"
if [[ ! -f "$headers/difftest-state.h" ]]; then headers="$NOOP_HOME/build/generated-src"; fi
"${CXX:-g++}" -std=c++17 -I"$headers" read_trace.cpp -o "$work/read"
"${LHD:-lhd}" sim "$work/xs/sim2/ipc/Monitor.prp" --set sim.vcd=false \
  --set sim.init_zero=true --set compile.unknown_zero=true --workdir "$work/build" \
  --diag-fmt pretty >"$work/run" 2>&1 || { tail -25 "$work/run" >&2; exit 1; }

# These are stop limits only, measured at the first breakpoint plus one
# cycle in the pinned emulator. A bare guest has no trap handler installed.
# No counts from this list enter the IPC calculation.
failed=0
for name in "$@"; do
  case "$name" in
    vrename) cycles=8620 ;;  # Diagnostic cutoff after the index instruction stops retiring.
    vrenameMove) cycles=8391 ;;
    vgroup) cycles=8346 ;;
    groupForward|dualGroup) cycles=8398 ;;
    spair) cycles=8318 ;;
    specChain) cycles=8351 ;;
    floating) cycles=8429 ;;
    vfloat|vfmask) cycles=9600 ;;
    vfdivide) cycles=8402 ;;
    fpissue) cycles=8573 ;;
    bits) cycles=8283 ;;
    counter) cycles=8445 ;;
    drain) cycles=8386 ;;
    widealu) cycles=9035 ;;
    chaos) cycles=12147 ;;
    poison) cycles=8761 ;;
    pages|softirq) cycles=10400 ;;
    nestedvm) cycles=9700 ;;
    privilege) cycles=10000 ;;  # Includes the M-mode trap handler and final spin.
    copy) cycles=8353 ;;
    pattern) cycles=8829 ;;
    calls) cycles=8449 ;;
    calls128) cycles=8469 ;;
    nested) cycles=8498 ;;
    recurse) cycles=8687 ;;
    dependent) cycles=8541 ;;
    throughput) cycles=8407 ;;
    hot) cycles=8565 ;;
    conflict) cycles=9284 ;;
    integer) cycles=8375 ;;
    replay) cycles=8339 ;;
    replay128) cycles=8563 ;;
    vmove) cycles=8309 ;;
    vquot) cycles=8320 ;;
    s2s) cycles=8321 ;;
    lowpart) cycles=8332 ;;
    warm) cycles=8372 ;;
    s2v|v2v) cycles=8341 ;;
    v2s) cycles=8338 ;;
    mixed) cycles=8342 ;;
    partial) cycles=8349 ;;
    *) cycles=24000 ;;
  esac
  if [[ $profile == experimental-vector ]]; then
    case "$name" in
      vindex|vscalar) cycles=8309 ;;
      vmask) cycles=8316 ;;
      vector) cycles=8351 ;;
      divide) cycles=8353 ;;
    esac
  fi
  echo "Running $name" >&2
  if ! (cd "$NOOP_HOME" && "$emu" --diff "$ref" -i "$work/$name.bin" \
        --dump-difftrace="$work/$name" -C "${CYCLES:-$cycles}" --ram-size=128MB) \
        >"$work/$name.out" 2>"$work/$name.log"; then
    grep -hE 'stuck|ABORT|CROB-STUCK|different at pc' "$work/$name".{log,out} >&2 || tail -n 8 "$work/$name".{log,out} >&2
    failed=1
  fi
  # Append stdout after capture so it cannot split a FETCH record on stderr.
  cat "$work/$name.out" >>"$work/$name.log"
  mapfile -t traces < <(find "$work/$name" -name '*.bin' | sort -V)
  "$work/read" "${read_options[@]}" "${traces[@]}" >"$work/$name.txt" || failed=1
done
if [[ $1 == privilege || $1 == nestedvm || $1 == pages || $1 == softirq ]]; then
  decoder=()
  if [[ -n ${LLVM_MC:-} ]]; then decoder=(--llvm-mc "$LLVM_MC"); fi
  python3 -B trap_trace.py "$work" "$1" --timeline "$work/$1-timing.csv" "${decoder[@]}" | tee "$work/$1.csv" || failed=1
else
  python3 -B compare.py "$work" "$@" | tee "$work/summary.csv" || failed=1
  if [[ ${ARCH:-0} == 1 ]]; then
    python3 -B architectural.py "$work" "$@" | tee "$work/architectural.csv" || failed=1
  fi
  if [[ ${PIPELINE:-0} == 1 && $failed == 0 ]]; then
    python3 -B pipeline_trace.py "$work" "$work" "$@"
    cat "$work/pipeline.csv"
    python3 -B execution_trace.py "$work" "$@"
    python3 -B sq_trace.py "$work" "$@"
    cat "$work/execute.csv"
    if [[ ${PREDICTOR:-0} == 1 ]]; then
      python3 -B predictor_trace.py "$work" "$@"
    fi
    prefix=()
    if [[ ${CHECK_TIMING:-0} == 1 ]]; then prefix+=(--check); fi
    python3 -B prefix_timing.py "$work" "${prefix[@]}" "$@" || failed=1
    cat "$work/prefix.csv"
  fi
fi
exit "$failed"
