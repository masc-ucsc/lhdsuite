import unittest

from architectural import check, check_images, groups


def image(tick, size, overrides):
    return str(tick) + ' ' + ' '.join(str(overrides.get(i, 0)) for i in range(size))


class ArchitecturalTest(unittest.TestCase):
    def test_fused_writes(self):
        trace = ('WRITE 1 0\nPC 1 268435456 19 0 0 0\nGPR ' + image(1, 32, {3: 7})
                 + '\nWRITE 2 5\nPC 2 2147483648 19 1 0 0\nGPR ' + image(2, 32, {3: 7, 5: 1, 6: 2})
                 + '\nWRITE 3 0\nPC 3 2147483656 19 0 0 0\nGPR ' + image(3, 32, {3: 7, 5: 1, 6: 2}))
        # Pyrope has a different retirement grouping.
        lanes = [(10, 0x80000000, 5, 1), (11, 0x80000004, 6, 2), (11, 0x80000008, 0, 9)]
        self.assertEqual(check(groups(trace), lanes), 4)
        for bad in [(6, 3), (0, 0), (7, 2)]:
            with self.assertRaises(ValueError):
                check(groups(trace), [lanes[0], (11, 0x80000004, *bad), lanes[2]])
        with self.assertRaises(ValueError):
            check(groups(trace), lanes[:-1])
        with self.assertRaises(ValueError):
            groups(trace.rsplit('GPR', 1)[0])

    def test_physical_registers(self):
        trace = ('STATE ' + image(1, 96, {1: 77}) + '\nPC 2 2147483648 19 0 0 0\nSTATE '
                 + image(2, 96, {0: 9, 1: 77, 37: 1}) + '\nSTATE '
                 + image(3, 96, {1: 77, 37: 1}) + '\nTRAP 3 2147483652 3 0')
        log = '\n'.join(f'puts:STATE toy {i} 0 {int(i == 2) << 64}' for i in range(32))
        self.assertEqual(check_images(trace, log, 'toy'), (1, 1))
        for bad in [log.replace('toy 0 0', 'toy 0 9'), log.replace(str(1 << 64), '1'), '']:
            with self.assertRaises(ValueError):
                check_images(trace, bad, 'toy')


if __name__ == '__main__':
    unittest.main()
