"""Connect the pinned DefaultConfig Directory pins to the refill test."""
from pathlib import Path
import re
import sys


def stimulus(pin):
    field = re.fullmatch(r"io_msInfo_(\d+)_(?:bits_)?(valid|set|way|blockRefill|dirHit)", pin)
    if field:
        slot, name = field.groups()
        return {
            "valid": f"valid[{slot}]",
            "set": f"rows[{slot}*10+:10]",
            "way": f"ways[{slot}*3+:3]",
            "dirHit": f"dirHit[{slot}]",
            "blockRefill": f"blockRefill[{slot}]",
        }[name]
    return {
        "clock": "clock",
        "reset": "reset",
        "io_read_valid": "request",
        "io_read_bits_set": "row",
        "io_read_bits_wayMask": "'1",
        "io_read_bits_refill": "1'b1",
    }.get(pin, "'0")


src = Path(sys.argv[1]).read_text()
pins = re.findall(r"^  input\s+(?:\[[0-9:]+\]\s+)?(\w+)", src, re.M)
assert "io_msInfo_15_bits_dirHit" in pins and "io_msInfo_16_valid" not in pins
print("Directory upstream(")
for pin in pins:
    print(f"  .{pin}({stimulus(pin)}),")
print("""
  .io_read_ready(ready), .io_retryFastFwd(early),
  .io_replResp_valid(done), .io_replResp_bits_retry(replay),
  .io_wayOH(chosen)
);""")
