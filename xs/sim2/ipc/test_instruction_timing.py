"""Regression checks for dynamic timing comparisons and firmware alignment."""

import unittest

from boot_rom import PCS, WORDS, check_image, check_retirement
from branch_timing import following
from instruction_timing import changes
from pipeline_monitor import boot_slot


def row(number, shifts):
    result = {"instruction": str(number), "pc": "0x80000018"}
    for stage, shift in zip(("decode", "rename", "dispatch", "execute", "retire"), shifts, strict=True):
        result["xs_" + stage] = "100"
        result["port_" + stage] = str(100 + shift) if shift is not None else ""
    return result


class Timing(unittest.TestCase):
    def test_boot_word_and_order(self):
        records = [f"PC {i} {pc} {word} 0 0 0" for i, (pc, word) in enumerate(zip(PCS, WORDS, strict=True))]
        trace = "\n".join([*records, "PC 20 2147483648 19 0 0 0"])
        check_image(trace)
        with self.assertRaises(ValueError):
            check_image(trace.replace(str(WORDS[0]), "19"))
        boot = [f"puts:BOOT chaos {i} {pc}" for i, pc in enumerate(PCS)]
        first = "puts:PC chaos 10 2147483648"
        check_retirement("\n".join([*boot, first]), "chaos")
        for bad in (boot[1:], [*boot, boot[-1]], list(reversed(boot))):
            with self.assertRaises(ValueError):
                check_retirement("\n".join([*bad, first]), "chaos")
        with self.assertRaises(ValueError):
            check_retirement("\n".join([*boot, first.replace("10 ", "5 ")]), "chaos")

    def test_inherited_delay_and_missing_execution(self):
        a, b, c = changes([row(1, [0] * 5), row(2, [2] * 5), row(3, [2, 2, 2, None, 1])])
        self.assertIsNone(a["retire_gap"])
        self.assertEqual(b["decode_gap"], 2)
        self.assertEqual(b["dispatch_to_execute"], 0)
        self.assertEqual(b["execute_to_retire"], 0)
        self.assertIsNone(c["dispatch_to_execute"])
        self.assertIsNone(c["execute_to_retire"])
        self.assertEqual(c["retire_gap"], -1)

    def test_new_delay_canceled_by_commit(self):
        (r,) = changes([row(1, [0, 0, 0, -1, 0])])
        self.assertEqual(r["dispatch_to_execute"], -1)
        self.assertEqual(r["execute_to_retire"], 1)

    def test_boot_only(self):
        log = "RETIRE 4 0 3\nRETIRE 5 2 1\nPIPE 10 E 0 80000000 3 0\nRETIRE 20 3 7\n"
        self.assertEqual(boot_slot(log), 3)
        with self.assertRaises(ValueError):
            boot_slot(log.replace("5 2 1", "5 3 1"))
        with self.assertRaises(ValueError):
            boot_slot(log.replace("80000000 3", "80000000 4"))
        with self.assertRaises(ValueError):
            boot_slot(log.replace("4 0 3", "4 0 5"))

    def test_decode_order_and_aliases(self):
        events = [
            ("D", 5, 0, 12, 0),
            ("D", 5, 1, 16, 0),
            ("E", 6, 0, 20, 0),
            ("D", 7, 0, 24, 0),
            ("D", 7, 1, 24, 0),
            ("D", 8, 0, 28, 0),
        ]
        paths = following(events)
        self.assertEqual(paths[5, 12], (5, 16))
        self.assertEqual(paths[5, 16], (7, 24))
        self.assertIsNone(paths[7, 24])
        self.assertIsNone(paths[8, 28])
