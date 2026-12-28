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

    def test_same_pc_across_rob_wrap(self):
        log = """puts:LANE loop 2 16 42 1279
puts:LANE loop 2 17 42 0
puts:EXEC loop 5 1 1279
puts:EXEC loop 6 2 0
puts:HEAD loop 9 1279
"""
        rows = [dict(port_commit_tick="9", port_dispatch_tick="2", pc="0x2a") for _ in range(2)]
        events = trace.port_events(log, "loop")
        self.assertEqual(trace.unique(events, rows[0], 42, "port", 9), (None, ""))
        trace.tag_retirements(log, "loop", rows)
        self.assertEqual(trace.unique(events, rows[0], 42, "port", 9), (5, "ALU1"))
        self.assertEqual(trace.unique(events, rows[1], 42, "port", 9), (6, "ALU2"))
        rows[1]["port_tag"] = 1
        self.assertEqual(trace.unique(events, rows[1], 42, "port", 9), (None, ""))

    def test_grouped_vector(self):
        log = """PIPE 3 E 0 80000000 6 0
EXEC 3 E 0 6 0 0 47 5 1
EXEC 6 VFEX 0 6 0 0 47 0 0
EXEC 7 VFEX 0 6 0 0 48 0 0
"""
        image = bytes.fromhex("57000000")
        events = trace.rtl_events(log, image)
        row = {"xs_dispatch_tick": "2"}
        self.assertEqual(trace.unique(events, row, trace.pipe.BASE, "xs", 6), (6, "VFEX0"))
        self.assertEqual(trace.unique(events, row, trace.pipe.BASE, "xs", 7), (None, ""))

    def test_multiple_enqueues(self):
        shared = ((6, "0", "1"), "vector")
        first = ((6, "47"), shared)
        second = ((6, "48"), shared)
        self.assertEqual(trace.vector_keys([first, second]), (shared,))
        self.assertFalse(trace.vector_keys([first, ((6, "48"),)]))
        self.assertFalse(trace.vector_keys([first, None]))
        self.assertFalse(trace.vector_keys([(1,), (2,)]))

    def test_native_wrap_and_delay(self):
        log = "PIPE 12 C 0 80000000 0 0\n"
        with self.assertRaises(ValueError):
            trace.rtl_events(log, bytes(4))
        trace.rtl_events(log + "RETIRE 8 159 2\n", bytes(4))


if __name__ == "__main__":
    unittest.main()
