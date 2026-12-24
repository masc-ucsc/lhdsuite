"""Expose the three DefaultConfig load-order query ports in lane order."""
xs = [".clock", ".reset", ".io_redirect_valid(1'b0)",
      ".io_release_valid(drop)", ".io_release_bits_paddr(dropped)",
      ".io_lqFull(upFull)", ".io_ldWbPtr_flag(1'b0)", ".io_ldWbPtr_value(oldest[6:0])"]
port = [".clock", ".reset", ".flush(1'b0)", ".head", ".oldest", ".query",
        ".space", ".nuke", ".full", r".\release.0.valid (drop)",
        r".\release.0.key ({16'b0,dropped[47:6]})", r".\release.1.valid (1'b0)",
        r".\release.1.key (58'b0)"]
for i in range(3):
    q = f"io_query_{i}"
    req = q + "_req_bits"
    xs.extend([f".{q}_req_valid(query[{i}])", f".{q}_req_ready(ready[{i}])",
               f".{req}_robIdx_flag(lap[{i}])", f".{req}_robIdx_value(slot[{i}])",
               f".{req}_robIdx_isFormer(1'b1)", f".{req}_paddr(addr[{i}])",
               f".{req}_lqIdx_flag(1'b0)", f".{req}_lqIdx_value(age[{i}])",
               f".{req}_dataValid(1'b1)", f".{req}_nc(1'b0)",
               f".{q}_revokeLastCycle(1'b0)", f".{q}_revokeLastLastCycle(1'b0)",
               f".{q}_resp_valid(valid[{i}])", f".{q}_resp_bits_nuke(replay[{i}])"])
    port.extend([fr".\loads.{i}.slot (11'(head) + age[{i}])",
                 fr".\loads.{i}.word ({{16'b0,addr[{i}][47:3]}})",
                 fr".\loads.{i}.mask (8'b1<<addr[{i}][2:0])"])
print("LoadQueueRAR upstream(\n  " + ",\n  ".join(xs) + "\n);")
print("PyLoadQueueRAR port(\n  " + ",\n  ".join(port) + "\n);")

