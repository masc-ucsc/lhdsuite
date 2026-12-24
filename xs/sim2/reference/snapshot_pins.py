"""Shared snapshot controls for the DefaultConfig rename tests."""


def connect(ref, port):
    for name, signal in (("snptEnq", "enq"), ("snptDeq", "deq"),
                         ("useSnpt", "useSaved"), ("snptSelect", "sel")):
        ref.append(f".io_snpt_{name}({signal})")
        field = "select" if signal == "sel" else signal
        port.append(f".\\control.{field} ({signal})")
    for i in range(4):
        ref.append(f".io_snpt_flushVec_{i}(flush[{i}])")
    port.append(".\\control.flush (flush)")
