"""Drive the cacheable S1 to S3 path of XiangShan's LoadUnitDataPath."""


def instance():
    pins = [".clock", ".reset", ".io_s1Meta_valid(meta)",
            ".io_s1Meta_bits_bankOffset(offset)", ".io_s1Meta_bits_fuOpType(12'b0)",
            ".io_s1Meta_bits_fpWen(1'b0)", ".io_s1Meta_bits_isNCReplay(1'b0)",
            ".io_s1Meta_bits_isMMIOReplay(1'b0)", ".io_s1Meta_bits_isUnalignHead(1'b0)",
            ".io_s2TLDForwardResp_valid(1'b0)", ".io_s2UncacheBypassResp_bits_data(128'b0)",
            ".io_s2DCacheResp_bits_data(cache)", ".io_s3ShiftData(expected)"]
    for i in range(16):
        for unit, enable, data in (("Sq", f"newest[{i}]", f"sq[{8*i}+:8]"),
                                   ("Sbuffer", f"effective[{i}]", f"buffered[{8*i}+:8]"),
                                   ("MSHR", "1'b0", "8'b0"), ("Uncache", "1'b0", "8'b0"),
                                   ("TLD", None, "8'b0")):
            field = f"io_s2{unit}ForwardResp_bits_forward"
            if enable:
                pins.append(f".{field}Mask_{i}({enable})")
            pins.append(f".{field}Data_{i}({data})")
    return ("LoadUnitDataPath upstream(\n  " + ",\n  ".join(pins) + "\n);")


if __name__ == "__main__":
    print(instance())
