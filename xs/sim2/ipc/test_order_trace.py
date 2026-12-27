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

    def test_scalar_owner_is_unique_in_latest_row(self):
        log = """PIPE 10 D 0 80000000 0 0
PIPE 12 E 0 80000000 7 0
PIPE 12 E 1 80000004 7 0
STA 13 1 7 2 800005c8 ff00
RAW 14 0 7
PIPE 15 E 0 80000004 7 0
PIPE 15 E 1 80000008 7 0
RAW 16 0 7
PIPE 17 E 0 80000008 7 0
RAW 18 0 7"""
        image = bytes.fromhex("23000000 03000000 03000000")
        rows = list(order_trace.stock(log, image))
        self.assertEqual([r[3] for r in rows], ["0x80000000", "0x80000004", "", "0x80000008"])

    def test_rollback_retains_old_owner_until_dispatch(self):
        log = """puts:LANE mix 10 0 2147483648 0
puts:LANE mix 11 16 2147483652 7
puts:RAW mix 12 7 6
puts:LANE mix 13 8 2147483660 7
puts:TRIM other 13 2
puts:TRIM mix 14 7
puts:LANE mix 15 16 2147483660 7
puts:OG mix 16 7 0"""
        rows = list(order_trace.port(log, "mix"))
        self.assertEqual([r[:4] for r in rows], [
            (2, "RAW", 7, "0x80000004"),
            (4, "TRIM", 7, "0x80000004"),
            (6, "OG", 7, "0x8000000c"),
        ])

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
