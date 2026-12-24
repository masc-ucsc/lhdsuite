"""Connect both eight-wide integer rename tables to the same stimulus."""
ref = [".clock", ".reset", ".io_redirect(redirect)"]
port = [".clock", ".reset", ".redirect", ".old", ".free", ".result"]
for name, signal in (("snptEnq", "enq"), ("snptDeq", "deq"),
                     ("useSnpt", "useSaved"), ("snptSelect", "sel")):
    ref.append(f".io_snpt_{name}({signal})")
    field = "select" if signal == "sel" else signal
    port.append(f".\\control.{field} ({signal})")
for i in range(4):
    ref.append(f".io_snpt_flushVec_{i}(flush[{i}])")
port.append(".\\control.flush (flush)")
for i in range(16):
    for name in ("addr", "hold"):
        ref.append(f".io_readPorts_{i}_{name}({name}[{i}])")
        port.append(f".\\reads.{i}.{name} ({name}[{i}])")
    ref.append(f".io_readPorts_{i}_data(expectRead[{i}*8+:8])")
for i in range(8):
    for bus in ("arch", "spec"):
        for field in ("addr", "data", "enable"):
            name = "wen" if field == "enable" else field
            signal = f"{bus}_{field}[{i}]"
            ref.append(f".io_{bus}WritePorts_{i}_{name}({signal})")
            port.append(f".\\{bus}.{i}.{field} ({signal})")
    ref.extend([f".io_old_pdest_{i}(expectOld[{i}*8+:8])",
                f".io_need_free_{i}(expectFree[{i}])"])
for module, pins in (("RenameTable upstream", ref), ("PyRename translated", port)):
    print(module + "(\n  " + ",\n  ".join(pins) + "\n);")
