"""Keep reflected clock connections observable at interconnect boundaries."""

import re

from hierarchy_lec import boundary


def interconnect(rtl, name):
    text, pins = boundary(rtl, name, {})
    if not re.search(r"\bposedge\s+clock\b", text):
        return text, pins
    # A cut adds data outputs for child clock pins. Separate these copies from
    # the parent's edge input on both sides. Equivalence for independent
    # values includes the original wiring where the two inputs agree.
    if "forwarded_clock" in text:
        raise ValueError("Reserved wiring test input already present")
    text, count = re.subn(r"^(  assign hport_\d+ = )clock;", r"\1forwarded_clock;", text, flags=re.MULTILINE)
    if count:
        header = f"module {name}(\n"
        if text.count(header) != 1:
            raise ValueError(f"Unexpected module header for {name}")
        text = text.replace(header, header + "  input forwarded_clock,\n")
    return text, pins
