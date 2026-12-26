"""Map BPU return paths using complete stock pins, including pointer flags."""

import hierarchy_lec as hier
import lec_blocks


def micro():
    pins = {
        "clock": "clock",
        "reset": "reset",
        "redirect": "io_hasRedirect",
        "top": "io_fullRetAddr_addr",
        "target": "io_specOut_retTarget_addr",
        "usable": "io_specOut_isCanUse",
    }
    for i, key in enumerate(("first", "second", "third"), 1):
        pins[f"fire{i}"] = f"io_stageCtrl_s{i}_fire"
        prefix = "io_specIn" if i == 1 else f"io_s{i}OverrideData_bits"
        if i != 1:
            pins[f"override{i}"] = f"io_s{i}OverrideData_valid"
        for field, suffix in (
            ("start", "startPc_addr"),
            ("position", "cfiPosition"),
            ("action", "attribute_rasAction"),
        ):
            pins[f"{key}.{field}"] = f"{prefix}_{suffix}"
    return pins


def stack():
    pins = {
        "clock": "clock",
        "reset": "reset",
        "fire": "io_spec_fire",
        "commit": "io_commit_valid",
        "commitSp": "io_commit_metaSsp",
        "commitPtr": ["io_commit_metaTosw_value", "io_commit_metaTosw_flag"],
        "redirect": "io_redirect_valid",
        "repair.addr": "io_redirect_callAddr_addr",
        "spec.addr": "io_spec_pushAddr_addr",
        "top": "io_spec_popAddr_addr",
        "nearFull": "io_specNearOverflow",
        "action": ["io_commit_popValid", "io_commit_pushValid"],
        "spec.action": ["io_spec_popValid", "io_spec_pushValid"],
        "repair.action": ["io_redirect_isRet", "io_redirect_isCall"],
    }
    for part, prefix in (("restore", "io_redirect_meta_"), ("meta", "io_meta_")):
        for field in ("ssp", "sctr", "tosr", "tosw", "nos"):
            name = prefix + field
            pins[f"{part}.{field}"] = name if field in ("ssp", "sctr") else [name + "_value", name + "_flag"]
    return pins


def emit(args, work, block):
    if block == "Ras":
        return hier.compiled_adapter(
            work,
            block,
            args.lhd,
            (args.rtl / "Ras.sv").read_text(),
            lec_blocks.XS / "frontend/pyrope2/RasControl.prp",
            control(),
        )
    return hier.compiled_adapter(
        work,
        block,
        args.lhd,
        (args.rtl / f"{block}.sv").read_text(),
        lec_blocks.XS / f"frontend/pyrope2/{block}.prp",
        micro() if block == "MicroRas" else stack(),
    )


def control():
    pins = {
        "clock": "clock",
        "reset": "reset",
        "enable": "io_enable",
        "fire": "io_specIn_valid",
        "start": "io_specIn_bits_startPc",
        "position": "io_specIn_bits_cfiPosition",
        "specAction": "io_specIn_bits_attribute_rasAction",
        "commit": "io_commit_valid",
        "action": "io_commit_bits_meta_attribute_rasAction",
        "commitSp": "io_commit_bits_meta_ras_ssp",
        "redirect": "io_redirect_valid",
        "redirectPc": "io_redirect_bits_cfiPc_addr",
        "redirectAction": "io_redirect_bits_attribute_rasAction",
        "top": "io_topRetAddr_addr",
        "savedTop": "io_redirectMeta_topRetAddr_addr",
        "savedSp": "io_commitMeta_ssp",
    }
    for key, prefix in (("commitPtr", "io_commit_bits_meta_ras_"), ("savedPtr", "io_commitMeta_")):
        pins[key] = [prefix + "tosw_value", prefix + "tosw_flag"]
    for key, prefix in (("meta", "io_redirectMeta_"), ("restore", "io_redirect_bits_meta_ras_")):
        for field in ("ssp", "sctr", "tosw", "tosr", "nos"):
            name = prefix + field
            pins[f"{key}.{field}"] = name if field in ("ssp", "sctr") else [name + "_value", name + "_flag"]
    return pins
