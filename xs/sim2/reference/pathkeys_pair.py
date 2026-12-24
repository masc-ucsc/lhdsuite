"""Connect only PHR folds used by the pinned DefaultConfig TAGE."""
histories = [0, 7, 13, 16, 21, 24, 27, 30]
for i, h in enumerate(histories):
    if i == 0:
        print("wire [3:0] fold0;")
    elif i == 1:
        print("wire [8:0] fold7;")
    else:
        for j in range(3):
            print(f"wire [{10+j}:0] fold{h+j};")
    print(f"assign refIndex[{i}] = {{tage.tables_{i}.io_readReq_0_bits_setIdx, tage.s0_bankIdx_{i}}};")
    print(f"assign refTag[{i}] = tage.s1_tags_0_{i};")
print("PyPathKeys port(.clock, .reset, .pc, .position, .target, .taken")
for i in range(8):
    print(f"  , .\\keys.{i}.index (idx[{i}]), .\\keys.{i}.tag (tag[{i}])")
print(");")
folds = [0, 7] + [h + j for h in histories[2:] for j in range(3)]
print("""Phr path(.clock, .reset,
  .io_train_stageCtrl_s0_fire(!reset), .io_train_stageCtrl_s1_fire(!reset),
  .io_train_stageCtrl_s2_fire(!reset), .io_train_stageCtrl_s3_fire(!reset),
  .io_s1Train_valid(!reset), .io_s1Train_startPc_addr(pc[49:1]),
  .io_s1Train_blocks_0_bits_cfiPosition(position),
  .io_s1Train_blocks_0_bits_target_addr(target[50:1]),
  .io_s1Train_blocks_0_bits_taken(taken)""")
for h in folds:
    print(f"  , .io_s0_foldedPhr_hist_{h}_foldedHist(fold{h})")
print(""");
Tage tage(.clock, .reset, .io_enable(1'b1), .io_startPc_addr(pc[50:1]),
  .io_stageCtrl_s0_fire(!reset), .io_stageCtrl_s1_fire(!reset)""")
for h in folds:
    print(f"  , .io_fromPhr_foldedPathHist_hist_{h}_foldedHist(fold{h})")
print(");")
