"""Connect the split SQ pointer flags in DefaultConfig to packed pointers."""
pins = [".clock", ".reset", ".io_sqRedirectPtr_valid(redirect)",
        ".io_csrCtrl_lvpredDisable(disabled)", ".io_csrCtrl_noSpecLoad(noSpec)",
        ".io_csrCtrl_storesetWaitStore(waitStore)"]


def pointer(port, bus, i=0):
    for name, loc in (("first_flag", "7"), ("second_flag", "6"), ("value", "0+:6")):
        pins.append(f".{port}_{name}({bus}[{8*i}+{loc}])")


pointer("io_sqRedirectPtr_bits", "recover")
for i in range(8):
    req = f"io_dispatch_req_{i}"
    resp = f"io_dispatch_resp_{i}_bits"
    pins.extend([f".{req}_valid(valid[{i}])", f".{req}_bits_isstore(store[{i}])",
                 f".{req}_bits_ssid(ids[{6*i}+:6])",
                 f".{resp}_shouldWait(refWait[{i}])",
                 f".{resp}_strictShouldWait(refStrict[{i}])"])
    pointer(req+"_bits_sqIdx", "sq", i)
    pointer(resp+"_sqIdx", "refTarget", i)
for i in range(2):
    req = f"io_storeIssue_{i}"
    pins.extend([f".{req}_valid(issue[{i}])", f".{req}_bits_storeSetHit(hit[{i}])",
                 f".{req}_bits_ssid(labels[{6*i}+:6])"])
    pointer(req+"_bits_sqIdx", "issued", i)
print("LFST upstream(\n  " + ",\n  ".join(pins) + "\n);")
