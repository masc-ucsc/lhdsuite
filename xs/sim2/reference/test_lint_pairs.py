"""Check normalized port matching independently of the simulation drivers."""

import tempfile
import unittest
from pathlib import Path

from lint_pairs import ports


class InterfaceTest(unittest.TestCase):
    def parse(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "design.v"
            path.write_text(f"module Inner(\n input x\n);\nendmodule\nmodule Top(\n{body}\n);\nendmodule\n")
            return ports(path, "Top")

    def test_tuple_and_register(self):
        result = self.parse(" input clock\n ,output reg signed [7:0] \\entry.0.value ")
        self.assertEqual(result, {"clock": ("input", 1), "entry.0.value": ("output", 8)})
        self.assertNotEqual(self.parse(" input [1:0] i"), self.parse(" input i"))
        self.assertNotEqual(self.parse(" input i"), self.parse(" output i"))

    def test_invalid(self):
        for body in (" input i\n ,output i", " input [-1:0] i", " input [7:1] i"):
            with self.assertRaises(ValueError):
                self.parse(body)


if __name__ == "__main__":
    unittest.main()
