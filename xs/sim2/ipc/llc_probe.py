"""Trace OpenLLC request arbitration, directory dispatch and I-cache fills."""

from forward_probe import main
from frontend_probe import probe as frontend

ROOT = "SimTop__DOT__cpu__DOT__l_soc__DOT__chi_openllc_opt__DOT__"


L2 = "SimTop__DOT__cpu__DOT__l_soc__DOT__core_with_l2__DOT__l2top__DOT__inner_l2cache__DOT__"


def probe(header):
    lines = [frontend(header)]
    for bank in range(4):
        path = f"slices_{bank}__DOT__"
        arb = path + "reqBuf__DOT__issueArb__DOT__"
        pins = {
            "rx": f"_rnXbar_io_out_{bank}_tx_req_valid",
            "accept": f"_slices_{bank}_io_in_tx_req_ready",
            "ready": path + "directory__DOT__selfDir__DOT__resetFinish",
            "pending": arb + "valids",
            "grant": arb + "chosenOH",
            "mask": arb + "pendingMask",
            "lookup": path + "_reqArb_io_dirRead_s1_valid",
            "row": path + "_reqArb_io_dirRead_s1_bits_self_set",
            "mem": path + "_mainPipe_io_toMemUnit_alloc_s4_valid",
            "mset": path + "_mainPipe_io_toMemUnit_alloc_s4_bits_task_set",
            "eligible": path + "memUnit__DOT__txreqArb__DOT__valids",
            "choice": path + "memUnit__DOT__txreqArb__DOT__chosenOH",
            "selected": path + "memUnit__DOT___txreqArb_io_out_bits_set",
            "tx": f"_slices_{bank}_io_out_tx_req_valid",
            "sent": f"_snXbar_io_in_{bank}_tx_req_ready",
            "sn": "snXbar__DOT__txreqArb__DOT__chosenOH",
        }
        for i in range(3):
            pins[f"slot{i}"] = path + f"reqBuf__DOT__buffer_{i}_bits_set"
        dispatch = "txreq_arb__DOT__"
        inner = {
            "rx": path + "_sinkA_io_task_valid",
            "buffered": path + "_reqBuf_io_out_valid",
            "enq": path + "reqBuf__DOT___chosenQ_io_enq_ready",
            "prefer": path + "reqBuf__DOT__issueArb__DOT__selLow",
            "left": path + "reqBuf__DOT__issueArb__DOT__lowArb__DOT__valids",
            "right": path + "reqBuf__DOT__issueArb__DOT__highArb__DOT__valids",
            "chosen": path + "reqBuf__DOT__chosenQ_io_deq_ready",
            "ready": path + "reqArb__DOT__resetFinish",
            "row": path + "_reqArb_io_dirRead_s1_bits_set",
            "alloc": path + "_mainPipe_io_toMSHRCtl_mshr_alloc_s3_valid",
            "tx": path + "_mshrCtl_io_toTXREQ_valid",
            "valid": "_txreq_arb_io_out_valid",
            "low": dispatch + "lowArb__DOT__valids",
            "high": dispatch + "highArb__DOT__valids",
            "first": dispatch + "_lowArb_io_chosenOH",
            "second": dispatch + "_highArb_io_chosenOH",
            "choose": dispatch + "finalSelLow",
        }
        for i in range(3):
            inner[f"slot{i}"] = path + f"reqBuf__DOT__buffer_{i}_task_set"
        for tag, root, signals in (("LLC", ROOT, pins), ("L2", L2, inner)):
            lines.append(record(header, tag, root, signals, bank))
    return "\n".join(lines)


def record(header, tag, root, pins, bank):
    for suffix in pins.values():
        if root + suffix + ";" not in header:
            raise ValueError(suffix)
    values = ", ".join(f"(unsigned long long)rootp->{root}{p}" for p in pins.values())
    msg = " ".join(f"{key}=%llx" for key in pins)
    return f'if (clock) fprintf(stderr, "{tag} %u {bank} {msg}\\n", tick, {values});'


if __name__ == "__main__":
    main(probe, __doc__)
