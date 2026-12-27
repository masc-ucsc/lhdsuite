import unittest

import sq_trace


class TestStoreTrace(unittest.TestCase):
    def test_same_lane_next_cycle(self):
        text = """SQPTR 100 6 5 4
FORWARD2 100 0 80000410 f c 0 0 0 0 1 0 1 0
FORWARD2 100 1 80000420 f f 0 0 0 1 0 0 0 0
REPLAY 101 0 1 42
REPLAY 102 1 0 0
"""
        ptr, low, other = list(sq_trace.stock(text, 99))
        self.assertEqual(ptr[1:5], (1, "6", "5", "4"))
        self.assertEqual(low[9:11], ("0x2", "1"))
        self.assertEqual(other[9:11], ("", ""))
        self.assertTrue(all(len(row) == len(sq_trace.HEADER) for row in (ptr, low, other)))

    def test_reset_and_high_word(self):
        text = """puts:SQPTR mixed 4 3
puts:SQPTR mixed 5 3
puts:SQPTR mixed 7 3
puts:LSU mixed 7 2 2147484680 255 12 66 2 6 3 0 1
"""
        load, *ptrs = sq_trace.port(text, "mixed", 4)
        self.assertEqual([(r[1], r[4]) for r in ptrs], [(0, "3"), (2, 0), (3, "3")])
        self.assertEqual(load[6:10], ("0x80000408", "0xff00", "0xc00", "0x2"))
