"""Serve the pinned SimTop reset stub through the private IPC test fixture."""

import re
from itertools import pairwise

BASE = 0x10000000
WORDS = (0x74446073, 0x0010029B, 0x02A29313, 0x30033073, 0x01F29293, 0x00028067)
PCS = [BASE + 4 * i for i in range(len(WORDS))]


def check_image(trace):
    records = re.findall(r"^PC \d+ (\d+) (\d+) ", trace, re.MULTILINE)
    expected = list(zip(PCS, WORDS, strict=True))
    prefix = [(int(pc), int(word)) for pc, word in records[: len(WORDS)]]
    if prefix != expected or len(records) <= len(WORDS) or int(records[len(WORDS)][0]) != 0x80000000:
        raise ValueError("Expected the pinned SimTop boot stub followed by guest entry")


def check_retirement(log, name):
    events = re.findall(rf"puts:(BOOT|PC) {name} (\d+) (\d+)", log)
    boot = [(int(t), int(pc)) for kind, t, pc in events if kind == "BOOT"]
    if [pc for _, pc in boot] != PCS or len(events) <= len(PCS):
        raise ValueError(f"{name} has missing or unexpected firmware retirements")
    first = events[len(PCS)]
    ticks = [t for t, _ in boot] + [int(first[1])]
    if first[0] != "PC" or int(first[2]) != 0x80000000 or any(a >= b for a, b in pairwise(ticks)):
        raise ValueError(f"{name} did not drain the ROM before guest entry")


def edit(path, changes):
    text = path.read_text()
    for old, new in changes.items():
        if text.count(old) != 1:
            raise ValueError(f"{path} expected one {old!r}")
        text = text.replace(old, new)
    path.write_text(text)


def install(root, reference, names):
    for name in names:
        check_image((reference / f"{name}.txt").read_text())
    frontend = root / "frontend/pyrope2"
    # Keep the guest RAM mapping. Only the two fetch pointers reset in ROM.
    reset = {"= C.resetVector": f"= {BASE:#x}"}
    rom = f"ip >= {BASE:#x} and ip < {BASE + 256:#x}"
    edit(
        frontend / "PredictionQueue.prp",
        {
            **reset,
            "= two.fall<C>(ip).limit": f"= if {rom} {{ (ip + 4)#[0..+64] }} else {{ two.fall<C>(ip).limit }}",
        },
    )
    code = sum(word << (32 * i) for i, word in enumerate(WORDS))
    # Model one outstanding uncached word. Stalls end on actual retirement or squash.
    response = f"""  const rom = {rom}
  reg waitRom:U1:[reset_pin=reset] = 0
  const canRead = if rom {{ waitRom ^ 1 }} else {{ fetchReady }}
  if rom and fire1 != 0 {{
    waitRom = 1
  }} elif arch[0].valid != 0 or flush != 0 {{
    waitRom = 0
  }}
  const code:U{32 * len(WORDS)} = {code:#x}
  const data = if rom {{ (code >> (ip#[2..+6]*32))#[0..+32] }} else {{ packet }}
"""
    edit(
        frontend / "FetchPipeline.prp",
        {
            **reset,
            "  const advance = flush": response + "  const advance = flush",
            "and fetchReady != 0": "and canRead != 0",
            " = packet\n": " = data\n",
            "    data=packet,": "    data=data,",
            "2*(end + 1) > available": "!rom and 2*(end + 1) > available",
        },
    )
    edit(
        root / "core/pyrope2/WideSystem.prp",
        {
            "  mut hints = cpu.hints": "  const device = cpu.fetchPC < C.resetVector\n  mut hints = cpu.hints",
            "  if bounded {": "  if bounded or device {",
            "fetchValid=cpu.fetchValid &": "fetchValid=U1(!device) & cpu.fetchValid &",
            "lookahead=1,": "lookahead=U1(!device),",
            "fetched   = take & U1(!more)": "fetched   = take & U1(!more and !device)",
        },
    )
    messages = {}
    for name in names:
        guest = f'puts("PC {name} {{clock}} {{pc}}")'
        event = guest.replace("PC ", "BOOT ")
        messages[guest] = f"if pc < 0x80000000 {{ {event} }} else {{ {guest} }}"
    edit(root / "sim2/ipc/Monitor.prp", messages)
    (root.parent / "boot-rom").write_text("SimTop\n")
