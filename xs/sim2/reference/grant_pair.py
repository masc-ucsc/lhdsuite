"""Feed two-beat GrantData tasks to the pinned L2 grant buffer."""
from pathlib import Path
import re
import sys

signals = {
    "clock": "clock",
    "reset": "reset",
    "io_d_task_valid": "valid5",
    "io_d_task_bits_task_channel": "3'd1",
    "io_d_task_bits_task_opcode": "4'd5",
    "io_d_task_bits_task_size": "3'd6",
    "io_d_task_bits_task_sourceId": "s5[9:2]",
    "io_d_task_bits_task_tag": "s5[41:12]",
    "io_d_task_bits_task_set": "s5[11:2]",
    "io_d_task_bits_data_data": "payload(s5)",
    "io_d_ready": "1'b1",
    "io_e_valid": "acknowledge",
    "io_e_bits_sink": "ackSink",
}
src = Path(sys.argv[1]).read_text()
pins = re.findall(r"^  input\s+(?:\[[0-9:]+\]\s+)?(\w+)", src, re.M)
assert signals.keys() <= set(pins)
print("GrantBuffer grants_upstream(")
for pin in pins:
    signal = signals.get(pin, "'0")
    print(f"  .{pin}({signal}),")
print("""
  .io_d_valid(beatValid), .io_d_bits_data(beatData),
  .io_d_bits_sink(sink), .io_d_bits_source(sourceId),
  .io_d_bits_denied(denied), .io_d_bits_corrupt(bad)
);""")
