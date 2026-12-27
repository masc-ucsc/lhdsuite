import unittest

import order_trace


class OrderTraceTest(unittest.TestCase):
    def test_stock_retries_keep_destination(self):
        log = """PIPE 10 D 0 80000000 0 0
PIPE 12 E 0 80000004 7 0
EXEC 12 E 0 7 0 0 3 0 0
PIPE 12 E 1 80000008 7 0
EXEC 12 E 1 7 0 1 4 0 0
EXEC 15 OG 1 7 0 1 4 0 0
EXEC 18 OG 1 7 0 1 4 0 0
EXEC 20 ALU 1 7 0 1 4 0 0
STA 28 1 8 2 800005c8 ff00
RAW 30 0 9"""
        rows = list(order_trace.stock(log))
        self.assertEqual([r[0] for r in rows], [5, 8, 10, 18, 20])
        self.assertEqual([r[3] for r in rows[:3]], ["0x80000008"] * 3)
        self.assertEqual(rows[3][4:], ("2", "0x800005c0", "0xff00"))
        self.assertEqual(rows[4][1:4], ("RAW", "9", ""))

    def test_split_and_reused_slot(self):
        log = """puts:LANE mix 8 0 2147483648 0
puts:LANE mix 10 16 2147483652 3
puts:OG mix 13 3 1
puts:STA mix 17 0 3 1 11 4080
puts:LANE mix 20 16 2147483656 3
puts:RAW mix 28 3 1
puts:RAW other 29 1 0"""
        rows = list(order_trace.port(log, "mix"))
        self.assertEqual([r[0] for r in rows], [5, 9, 9, 20])
        self.assertEqual(rows[0][3], "0x80000004")
        self.assertEqual(rows[1][5:], ("0x50", "0xf000"))
        self.assertEqual(rows[2][5:], ("0x60", "0xf"))
        self.assertEqual(rows[3][3], "0x80000008")


if __name__ == "__main__":
    unittest.main()
