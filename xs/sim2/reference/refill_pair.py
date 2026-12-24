"""Connect the pinned DefaultConfig Directory pins to the refill test."""
from pathlib import Path
import re
import sys


def stimulus(pin):
    if lookup:
        return {
            "clock": "clock",
            "reset": "reset",
            "io_read_valid": "request",
            "io_read_bits_tag": "tag",
            "io_read_bits_set": "row",
            "io_read_bits_wayMask": "'1",
            "io_read_bits_replacerInfo_channel": "3'd1",
            "io_read_bits_replacerInfo_opcode": "3'd6",
            "io_metaWReq_valid": "writeLine",
            "io_metaWReq_bits_set": "row",
            "io_metaWReq_bits_wayOH": "wayOH",
            "io_metaWReq_bits_wmeta_dirty": "1'b1",
            "io_metaWReq_bits_wmeta_state": "2'd2",
            "io_tagWReq_valid": "writeLine",
            "io_tagWReq_bits_set": "row",
            "io_tagWReq_bits_wayOH": "wayOH",
            "io_tagWReq_bits_wtag": "tag",
        }.get(pin, "'0")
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


lookup = sys.argv[2:] == ["lookup"]
src = Path(sys.argv[1]).read_text()
pins = re.findall(r"^  input\s+(?:\[[0-9:]+\]\s+)?(\w+)", src, re.M)
assert "io_msInfo_15_bits_dirHit" in pins and "io_msInfo_16_valid" not in pins
print("Directory upstream(")
for pin in pins:
    print(f"  .{pin}({stimulus(pin)}),")
if lookup:
    print("""
  .io_read_ready(ready), .io_resp_valid(done),
  .io_resp_bits_hit(found), .io_resp_bits_set(resultSet),
  .io_resp_bits_tag(resultTag), .io_resp_bits_way(resultWay),
  .io_resp_bits_error(error)
);""")
else:
    print("""
  .io_read_ready(ready), .io_retryFastFwd(early),
  .io_replResp_valid(done), .io_replResp_bits_retry(replay),
  .io_wayOH(chosen)
);""")
