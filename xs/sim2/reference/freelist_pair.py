"""Map the eight flattened allocation, walk and release channels."""
import snapshot_pins

ref = [".clock", ".reset", ".io_redirect(redirect)", ".io_walk(walk)",
       ".io_doAllocate(allocate)", ".io_canAllocate(expectReady)",
       ".io_commit_doCommit(commit)"]
port = [".clock", ".reset", ".redirect", ".allocate", ".canAllocate",
        ".walk", ".walkReq", ".request", ".commit", ".archAlloc",
        ".\\release (returned)", ".tags", ".candidate", ".available"]
snapshot_pins.connect(ref, port)
for i in range(8):
    for name, bus in (("allocateReq", "request"), ("walkReq", "walkReq"),
                      ("commit_archAlloc", "archAlloc"), ("freeReq", "returned")):
        ref.append(f".io_{name}_{i}({bus}[{i}])")
    ref.extend([f".io_allocatePhyReg_{i}(expectTags[{i}*8+:8])",
                f".io_freePhyReg_{i}(tags[{i}*8+:8])"])
for module, pins in (("StdFreeList upstream", ref), ("PyFreeList translated", port)):
    print(module + "(\n  " + ",\n  ".join(pins) + "\n);")
