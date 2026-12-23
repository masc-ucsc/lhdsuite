"""Exercise trace rejection without an emulator or compiler build."""
import unittest

from compare import BASE, upstream

# addi, compressed nop, ebreak
IMAGE = bytes.fromhex('13 05 10 00 01 00 73 00 10 00')
TRACE = f'''PC 11 {BASE} 1049875 1 0 0
STORE 12 {BASE+1024} 65280 0 2
STORE 13 {BASE+1024} 255 1 0
TRAP 14 {BASE+6} 3 0
END 15 2'''


class TraceTest(unittest.TestCase):
    def test_fused(self):
        self.assertEqual(upstream(TRACE, IMAGE, ['1', '2'], BASE+6), [(11, BASE), (11, BASE+4)])

    def test_reject_breakpoint(self):
        with self.assertRaisesRegex(ValueError, 'breakpoint PC differs'):
            upstream(TRACE, IMAGE, ['1', '2'], BASE+8)

    def test_reject_partial(self):
        for broken in (TRACE.split('TRAP')[0], TRACE.replace('3 0\nEND', '2 0\nEND'),
                       TRACE.replace('255 1', '254 1'), TRACE.replace('15 2', '15 1'),
                       TRACE.replace('1049875', '1'), TRACE.replace('1 0 0', '1 0 1')):
            with self.subTest(trace=broken), self.assertRaises(ValueError):
                upstream(broken, IMAGE, ['1', '2'], BASE+6)


if __name__ == '__main__':
    unittest.main()
