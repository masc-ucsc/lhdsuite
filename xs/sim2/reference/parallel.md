# Concurrent acquisitions, paired IFU transfers and vector load wakeup

Checkpoint 70 compares lhdsuite `be82f6fb` with stock XiangShan
`d42c05513` DefaultConfig. The main runs use LiveHD `7044d77e6`.
The 224 checks in 78 block test files also passed with `e7e000a7f`,
which defers unused-field warnings until imported values resolve.

## CHI

[ChiHome](../../cache/pyrope2/ChiHome.prp) has 16 response slots per
bank by default and four in the reduced configuration. Each bank can
admit a request, send a data beat and retire a completed slot in the
same cycle. A competing request for the same backing line waits through
CompAck. The bank and slot identify a response. Data and snoops arbitrate
separately. Each [request node](../../cache/pyrope2/ChiNode.prp)
tracks up to `l2Misses` live acquisitions. It rejects a mismatched line,
beat number, transaction ID or change of DBID within a transfer. The
load path sees the completed line with the accumulated error bit.

[Coherence tests](../coherence.prp) stall one bank, overlap acquisitions
within a bank and complete the younger transaction first. They also
exercise dirty intervention, copybacks and three competing writers. The
[two-hart test](../cluster.prp) still uses an externally delayed reader.
Backing memory and the directory cover the host image. The RN originates
demand reads and ownership upgrades. Home copybacks are whole lines.
A full routed CHI network, finite home eviction and equivalence of the
integrated coherence state machines remain open.

## Frontend

The predictor keeps a published prefix for two-block requests. The
banked I-cache reports an actual paired read separately from the
prediction. A stable S2 packet can enter the IFU with S3, including
after backpressure. The younger prediction still publishes its metadata
in order. [FTQ tests](../ftq.prp) check advancement by two, a delayed
accept, faults, target mismatch and missing grants. [SRAM tests](../bankedFetch.prp)
check the grant and bank-conflict fallback. These are directed checks.
They do not establish that all stock prediction and redirect cycles agree.

## Vector execution

A single-register unit-stride load can reserve VFEX consumers on its
last piece. The bypass includes previous beats, preserved bytes and
inactive elements. A failed speculation cancels the reservation.
[The directed pipeline](../vectorRename.prp) checks a short VL,
retry and a line crossing. [vectorSplit](../../programs/vectorSplit.S)
starts a 32-bit element two bytes before a line boundary and repeats
the load with alternate elements masked. The result matched QEMU
at VLEN 128 and 256. The boot monitor checks speculative wakeup with
the option enabled and disabled. Multi-register LMUL, indexed, strided,
segmented and fault-only-first loads remain outside this forwarding path.

## Validation

All 54 programs passed for each of ooo, oooSmall and ooo256. All five
oooNoWake checks passed. The 18 single-core timing kernels reproduced
the [previous summary](../ipc/multihart-summary.csv) and
[prefix counts](../ipc/multihart-prefix.csv) byte for byte. Stock traces
were reused after checking the program binaries. Across 1,018 positions,
364 execution and 390 retirement timestamps agreed. There were 279
unpaired executions. The port trace now uses the retiring ROB tag for
same-PC dispatches in one cycle. All 50 Python trace tests passed.

The integrated tops compile. Fourteen selected memory groups match
dimensions and lanes. The complete inventory differs, with 523 stock
and 1,575 Pyrope memory occurrences under XSTile and WideSystem.
Those totals include different storage decompositions.

LiveHD reported full proofs for home decode, response decode, capacity,
snoop conflict, dependency and five cancellation cuts. The response
selector, Tx credits, receive data and SourceB passed ten cycles.
RequestBuffer_4 passed four. Reduced WayLookup control passed Yosys
induction. No result proves whole-core equivalence.

To repeat the selector check from xs, set RTL to the generated stock
RTL directory and W to a fresh absolute work directory. The simulation
compares 65,536 cycles with stalls, simultaneous offers and resets.

```sh
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W" --case response_grant --bound 10
lhd compile sim2/reference/ChiControl.prp --top ChiControl.ResponseGrant \
  --workdir "$W/build" --emit-dir "verilog:$W/v/"
verilator --binary --timing --top-module response_grant_tb --Mdir "$W/obj" \
  -Wno-PINMISSING -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC \
  sim2/reference/response_grant_tb.sv "$W/response_grant/ref.sv" \
  "$W/v/ChiControl.ResponseGrant.v" "$W"/v/.*LlcRequestBuffer.select*.v
"$W/obj/Vresponse_grant_tb"
```
