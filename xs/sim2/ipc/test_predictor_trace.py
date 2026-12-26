"""Regression tests for the two clocks, speculative paths and timing coverage."""

import unittest

import execution_trace
import predictor_trace
import prefix_timing


class TestPredictorTrace(unittest.TestCase):
    def test_accepted_and_squashed(self):
        log = """BPU 1 s1 pc=8000000 target=8000020
BPU 7 s1 pc=40000000 taken=1 target=40000024 kill=1
BPU 8 s3 pc=40000000 taken=1 target=4000000c source=3 override=1
BPU 9 train bank0=40000000 bank1=40000010 lane=0
BPU 10 s1 pc=4000000c
"""
        first, correction, train = predictor_trace.records(log, None, 8, 1)
        self.assertEqual((first["cycle"], first["target"], first["kill"]), (-1, "0x80000048", 1))
        self.assertEqual((correction["source"], correction["target"]), ("tage", "0x80000018"))
        self.assertEqual(train["bank1"], "0x80000020")

    def test_lookup_is_not_demand(self):
        log = """puts:BPU chaos 6 lookup pc=2147483648 taken=0 pos=0 target=17
puts:BPU chaos 8 s1 pc=2147483648 taken=0 target=2147483712
puts:BPU chaos2 9 s1 pc=0 taken=1 target=200
"""
        lookup, demand = predictor_trace.records(log, "chaos", 10, 0)
        self.assertNotIn("target", lookup)
        self.assertEqual((demand["cycle"], demand["target"]), (-2, "0x80000040"))
        with self.assertRaises(ValueError):
            list(predictor_trace.records("", "chaos", 10, 0))

    def test_elimination_is_a_dispatch_lane_property(self):
        log = """puts:LANE chaos 7 19 16 2
puts:LANE chaos 7 20 20 3
puts:MOVE chaos 7 19
puts:EXEC chaos 11 3 3
"""
        events = execution_trace.port_events(log, "chaos")
        row = {"port_dispatch_tick": "7"}
        self.assertEqual(execution_trace.unique(events, row, 16, "port", 12), (None, "MOVE"))
        self.assertEqual(execution_trace.unique(events, row, 20, "port", 12), (11, "ALU3"))

    def test_window(self):
        row = {
            "instruction": "1",
            "pc": "0x0",
            "xs_unit": "MOVE",
            "port_unit": "MOVE",
            "xs_execute": "",
            "port_execute": "",
            "xs_retire": "9",
            "port_retire": "9",
        }
        rows = [row, dict(row, instruction="2", port_unit=""), dict(row, instruction="3", port_retire="10")]
        short = prefix_timing.summarize("loop", rows, 128)
        self.assertEqual(
            (short["checked"], short["execute_unpaired"], short["first_retire"]), (3, 1, "3@0x0(9/10)")
        )
        prefix = prefix_timing.summarize("loop", rows, 2)
        self.assertEqual((prefix["both_eliminated"], prefix["retire_equal"], prefix["first_retire"]), (1, 2, "-"))
        with self.assertRaises(ValueError):
            prefix_timing.summarize("loop", rows[1:], 2)


if __name__ == "__main__":
    unittest.main()
