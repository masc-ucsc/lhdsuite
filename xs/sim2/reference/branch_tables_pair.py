"""Loop back the pinned main BTB and TAGE metadata at the S2 boundary."""
import re
import sys
from pathlib import Path

rtl = Path(sys.argv[1])
for module, inst in [('MainBtb', 'btb'), ('Tage', 'tage')]:
    src = (rtl / f'{module}.sv').read_text()
    ports = dict(clock='clock', reset='reset', io_enable="1'b1",
                 io_startPc_addr='pc[50:1]', io_stageCtrl_s0_fire='read0',
                 io_stageCtrl_s1_fire='read1', io_stageCtrl_t0_fire='update',
                 io_train_startPcVec_dup_0_0_addr='pc[49:1]',
                 io_train_branches_0_valid='update', io_train_branches_0_bits_taken='taken',
                 io_train_branches_0_bits_cfiPosition='position',
                 io_train_branches_0_bits_attribute_branchType="2'd1",
                 io_train_branches_0_bits_mispredict='miss')
    if module == 'MainBtb':
        ports.update(io_stageCtrl_s2_fire='update', io_stageCtrl_s3_fire='retire',
                     io_train_startPcVec_dup_0_1_addr='second',
                     io_train_branches_0_bits_target_addr='target[49:1]')
    for kind, suffix in re.findall(r'input\s+(?:\[\d+:0\]\s+)?io_train_meta_(mbtb|tage)_(entries_\w+)', src):
        ref = 'btb' if kind == 'mbtb' else 'tage'
        ports[f'io_train_meta_{kind}_{suffix}'] = f'{ref}.io_meta_{suffix}'
    if module == 'Tage':
        for i in range(10):
            ports[f'io_fromMainBtb_result_{i}_valid'] = f'btb.io_result_{i}_valid'
            ports[f'io_fromMainBtb_s1_positions_{i}'] = f'btb.io_s1_positions_{i}'
            cnt = f'btb.io_meta_entries_{i//5}_{i%5}_counter_value'
            ports[f'io_fromMainBtb_baseConf_{i}'] = f'!^{cnt}'
    print(f'{module} {inst}(' + ',\n'.join(f'.{pin}({v})' for pin, v in ports.items()) + ');')
for i in range(10):
    print(f'''assign found[{i}] = btb.io_result_{i}_valid && btb.io_result_{i}_bits_cfiPosition == position;
assign count[{i}] = btb.io_result_{i}_bits_taken;
assign address[{i}] = btb.io_result_{i}_bits_target_addr;
assign provided[{i}] = tage.io_prediction_fastTakenVec_{i}_valid;
assign idx[{i}] = tage.io_meta_entries_{i}_providerTableIdx;
assign useProvider[{i}] = tage.io_meta_entries_{i}_useProvider;
assign early[{i}] = provided[{i}] ? tage.io_prediction_fastTakenVec_{i}_bits : count[{i}];
assign finalDir[{i}] = tage.io_prediction_takenVec_{i}_valid ? tage.io_prediction_takenVec_{i}_bits : count[{i}];''')
