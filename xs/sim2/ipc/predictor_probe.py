"""Observe the pinned BPU's accepted predictions and the main BTB training port."""

from forward_probe import main
from pipeline_probe import probe as pipeline
from stage_probe import CORE, FRONT


def probe(header):
    lines = [pipeline(header), "if (clock) {"]
    prefix = "inner_bpu__DOT__"

    def read(suffix, base=prefix):
        name = CORE + FRONT + base + suffix
        if name + ";" not in header:
            raise ValueError(f"Missing predictor signal {name}")
        return f"uint64_t(rootp->{name})"

    def mask(pattern, count):
        return "(" + " | ".join(f"({read(pattern.format(i))} << {i})" for i in range(count)) + ")"

    def emit(when, stage, **fields):
        fmt = " ".join(f"{name}=%llx" for name in fields)
        args = ", ".join(f"(unsigned long long)({pin})" for pin in fields.values())
        lines.append(f'if ({when}) fprintf(stderr, "BPU %u {stage} {fmt}\\n",tick,{args});')

    back = read("_inner_ftq_io_toBpu_redirect_valid", "")
    emit(back, "redirect", target=read("_inner_ftq_io_toBpu_redirect_bits_target_addr", ""))
    # Bpu.scala s3_fire = s3_valid, hence s3_ready is always true.
    # An older flush cancels the younger stage even when both fire.
    emit(
        read("s1_fire"),
        "s1",
        pc=read("s1_startPc_dup_0_addr"),
        taken=read("s1_firstBlock_taken"),
        pos=read("s1_firstBlock_cfiPosition"),
        target=read("s1_firstBlock_target_addr"),
        ahead=read("s1_abtbValid"),
        aheadMask=mask("s1_abtbTakenMask_{}", 4),
        micro=read("_ubtb_io_prediction_bits_taken"),
        kill=read("s1_flush"),
    )
    emit(
        read("s2_valid"),
        "s2",
        pc=read("s2_startPc_dup_0_addr"),
        taken=read("s2_taken"),
        pos=read("s2_firstBlock_cfiPosition"),
        target=read("s2_firstBlock_target_addr"),
        takenMask=mask("s2_takenMask_{}", 10),
        fast=mask("_tage_io_prediction_fastTakenVec_{}_bits", 10),
        kill=read("s2_flush"),
        override=f"{read('s1_flush')} && !{read('s2_flush')}",
    )
    emit(
        read("s3_valid"),
        "s3",
        pc=read("s3_startPc_dup_0_addr"),
        taken=read("s3_taken"),
        pos=read("_inner_bpu_io_toFtq_perfMeta_s3Prediction_cfiPosition", ""),
        target=read("s3_firstBlock_target_addr"),
        takenMask=mask("s3_takenMask_{}", 10),
        tage=mask("s3_tagePrediction_takenVec_{}_bits", 10),
        sc=mask("s3_scUsed_{}", 10),
        source=read("_inner_bpu_io_toFtq_perfMeta_bpSource_s3Source", ""),
        kill=back,
        override=f"{read('s2_flush')} && !{back}",
    )
    mb = "mbtb__DOT__t1_"
    for i in range(8):
        start = mb + f"train_branches_{i}_"
        emit(
            f"{read(mb + 'fire')} && {read(start + 'valid')}",
            "train",
            bank0=read(mb + "startPcVec_0_addr"),
            bank1=read(mb + "startPcVec_1_addr"),
            lane=str(i),
            pos=read(start + "bits_cfiPosition"),
            taken=read(start + "bits_taken"),
            target=read(start + "bits_target_addr"),
            wrong=read(start + "bits_mispredict"),
        )
    return "\n".join(lines + ["}"])


if __name__ == "__main__":
    main(probe, __doc__)
