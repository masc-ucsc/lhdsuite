"""Wire the flattened ports of DefaultConfig IBuffer."""
for i in range(36):
    print(f"""
    .io_in_bits_pc_{i}_addr((49'(serial) + {i}) << 1),
    .io_in_bits_instrs_{i}(((serial + {i}) << 12) | 32'h13),
    .io_in_bits_ftqPtr_{i}_flag(tag[6]),
    .io_in_bits_ftqPtr_{i}_value(tag[5:0]),""")
for i in range(8):
    print(f"""
    .io_out_{i}_valid(refValid[{i}]),
    .io_out_{i}_bits_instr(refOps[{32*i}+:32]),
    .io_out_{i}_bits_pc(refPCs[{50*i}+:50]),
    .io_out_{i}_bits_ftqPtr_flag(refTags[{7*i+6}]),
    .io_out_{i}_bits_ftqPtr_value(refTags[{7*i}+:6]),""")
