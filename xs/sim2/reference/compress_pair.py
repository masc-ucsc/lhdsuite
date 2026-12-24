"""Map pinned CompressUnit lanes to flat Pyrope masks."""
for i in range(8):
    print(f"""
    .io_in_{i}_valid(valid[{i}]), .io_actualValid_{i}(actual[{i}]),
    .io_in_{i}_bits_simple(simple[{i}]),
    .io_in_{i}_bits_debugSerial(solo[{i}] && !fault),
    .io_in_{i}_bits_exceptionVec_2(solo[{i}] && fault),
    .io_in_{i}_bits_firstUop(1'b1), .io_in_{i}_bits_lastUop(1'b1),
    .io_out_isEntryHeadLane_{i}(refHeads[{i}]),
    .io_out_isEntryTailLane_{i}(refTails[{i}]),
    .io_out_formerSlotMask_{i}(refFormer[{8*i}+:8]),
    .io_out_latterSlotMask_{i}(refLatter[{8*i}+:8]),
    .io_out_entryPairType_{i}(refKinds[{2*i}+:2]),""")
