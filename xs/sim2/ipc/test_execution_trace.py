"""The execution monitor must never turn an ambiguous transfer into a timing sample."""

import unittest

import execution_trace as trace


class TestExecution(unittest.TestCase):
    def test_move_and_alias(self):
        log = """PIPE 3 E 0 80000000 6 0
PIPE 3 E 1 80000004 6 0
EXEC 3 E 0 6 0 0 8 5 1
EXEC 3 E 1 6 0 0 8 5 3
EXEC 6 ALU 4 6 0 0 8 0 0
"""
        image = bytes(8)
        row = {"xs_dispatch_tick": "2"}
        ambiguous = trace.rtl_events(log, image)
        self.assertEqual(trace.unique(ambiguous, row, trace.pipe.BASE, "xs", 9), (None, ""))
        moved = trace.rtl_events(log + "MOVE 3 1\n", image)
        self.assertEqual(trace.unique(moved, row, trace.pipe.BASE, "xs", 9), (6, "ALU4"))
        self.assertEqual(trace.unique(moved, row, trace.pipe.BASE + 4, "xs", 9), (None, "MOVE"))

    def test_divider_and_retry(self):
        row = {"port_dispatch_tick": "1"}
        events = ({(1, 42): [(4,)]}, {4: [(5, "ALU1"), (6, "ALU1"), (7, "ALU1"), (9, "ALU1")]})
        self.assertEqual(trace.unique(events, row, 42, "port", 8), (5, "ALU1"))
        self.assertEqual(trace.unique(events, row, 42, "port", 9), (None, ""))

    def test_native_wrap_and_delay(self):
        log = "PIPE 12 C 0 80000000 0 0\n"
        with self.assertRaises(ValueError):
            trace.rtl_events(log, bytes(4))
        trace.rtl_events(log + "RETIRE 8 159 2\n", bytes(4))


if __name__ == "__main__":
    unittest.main()
