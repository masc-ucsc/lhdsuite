"""Trace the stock FTQ and I-cache handshakes alongside integer execution."""

from forward_probe import main
from pipeline_probe import probe as pipeline
from stage_probe import CORE, FRONT

FIELDS = {
    "allocate": "inner_icache__DOT___missUnit_io_victim_req_valid",
    "index": "inner_icache__DOT___missUnit_io_victim_req_bits_vSetIdx",
    "start": "inner_bpu__DOT__s1_startPc_dup_0_addr",
    "issue": "inner_bpu__DOT__s1_fire",
    "push": "inner_bpu__DOT__ras__DOT____Vcellinp__RasStack__io_spec_pushValid",
    "pop": "inner_bpu__DOT__ras__DOT____Vcellinp__RasStack__io_spec_popValid",
    "ras": "inner_bpu__DOT__ras__DOT__RasStack__DOT__timingTop_retAddr_addr",
    "micro": "inner_bpu__DOT__uras__DOT__topRetAddr_addr",
    "recover": "inner_bpu__DOT__ras__DOT____Vcellinp__RasStack__io_redirect_valid",
    "predict": "_inner_bpu_io_toFtq_prediction_valid",
    "train": "_inner_ftq_io_toBpu_train_valid",
    "back": "_inner_ftq_io_toBpu_redirect_valid",
    "target": "_inner_ftq_io_toBpu_redirect_bits_target_addr",
    "repair": "_inner_ifu_io_toFtq_wbRedirect_valid",
    "pc": "_inner_ifu_io_toFtq_wbRedirect_bits_pc",
    "pf": "_inner_ftq_io_toICache_toPrefetch_valid",
    "accept": "_inner_icache_io_fromFtq_toPrefetch_ready",
    "prefetch": "_inner_ftq_io_toICache_toPrefetch_bits_req_0_startVAddr_addr",
    "fetch": "_inner_ftq_io_toICache_toMainPipe_valid",
    "ready": "_inner_icache_io_fromFtq_toMainPipe_ready",
    "demand": "_inner_ftq_io_toICache_toMainPipe_bits_req_0_vAddr_0_addr",
    "pair": "_inner_icache_io_toFtq_fromMainPipe_realTwoFetchValid",
    "miss": "inner_icache__DOT___mainPipe_io_missReq_valid",
    "fill": "inner_icache__DOT___missUnit_io_resp_valid",
    "fill_set": "inner_icache__DOT__missUnit__DOT__mshrInfo_vSetIdx",
    "response": "_inner_icache_io_toIfu_req_valid",
    "out": "_inner_ifu_io_toIBuffer_valid",
}
for prefix, unit in (("p", "prefetcher"), ("m", "mainPipe")):
    for i in range(3):
        FIELDS[f"{prefix}{i}"] = f"inner_icache__DOT__{unit}__DOT__s{i}_fire"


def probe(header):
    pins = [CORE + FRONT + signal for signal in FIELDS.values()]
    outer = "SimTop__DOT__cpu__DOT___l_memXbar_io_memNode_0_ar_"
    pins.extend([outer + "valid", outer + "bits_addr"])
    for pin in pins:
        if pin + ";" not in header:
            raise ValueError(pin)
    values = ", ".join(f"(unsigned long long)rootp->{pin}" for pin in pins)
    msg = " ".join(f"{name}=%llx" for name in (*FIELDS, "ar", "addr"))
    return pipeline(header) + f'\nif (clock) fprintf(stderr, "FRONT %u {msg}\\n", tick, {values});'


if __name__ == "__main__":
    main(probe, __doc__)
