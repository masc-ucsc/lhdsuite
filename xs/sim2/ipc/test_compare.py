"""Exercise trace rejection without an emulator or compiler build."""
import unittest
from unittest.mock import patch

import miss_trace as miss
import pipeline_trace as pipeline
import return_trace as response
import trap_trace
import vector_replay as vector
import writeback_trace as wb
from compare import (
    BASE,
    SIGNALS,
    annotate,
    check_reference,
    extra_mask,
    port_events,
    reference_events,
    upstream,
)
from fetch_trace import predictions
from forward_trace import decisions
from retirement import groups
from stage_trace import FIELDS, stock, windows

# addi, compressed nop, ebreak
IMAGE = bytes.fromhex('13 05 10 00 01 00 73 00 10 00')
TRACE = f'''PC 11 {BASE} 1049875 1 0 0
STORE 12 {BASE+1024} 65280 0 2
STORE 13 {BASE+1024} 255 1 0
TRAP 14 {BASE+6} 3 0
END 15 2'''


class PipelineTests(unittest.TestCase):
    def test_recovery_window(self):
        redirect = 1 << 143
        flush = 1 << SIGNALS.index('flush')
        events = [(8, redirect), (9, redirect), (14, flush), (16, redirect), (32, flush)]
        self.assertEqual(pipeline.longest_recovery(events, 15), 6)
        self.assertEqual(pipeline.longest_recovery(events, 31), 6)
        self.assertEqual(pipeline.longest_recovery(events, 32), 16)

    def test_squash_and_reuse(self):
        events = [('D', 10, 0, BASE, 0), ('R', 11, 0, BASE, 1),
                  ('E', 12, 0, BASE, 1), ('D', 19, 0, BASE, 0),
                  ('R', 20, 0, BASE, 1), ('E', 21, 0, BASE, 1),
                  ('D', 22, 0, BASE, 0), ('R', 23, 0, BASE, 2),
                  ('E', 24, 0, BASE, 2), ('C', 25, 0, BASE, 1), ('C', 29, 0, BASE, 2)]
        self.assertEqual(pipeline.correlate(events, [(4, BASE), (8, BASE)]),
                         [[19, 20, 21, 25], [22, 23, 24, 29]])
        with self.assertRaises(ValueError):
            pipeline.correlate(events, [(4, BASE), (9, BASE)])

    def test_repeated_decode(self):
        probes = [('D', t, 0, BASE, 0) for t in (9, 11, 12, 14, 18)]
        rows = [[9, 10, 11, 13], [14, 15, 16, 19]]
        history = pipeline.decode_history(probes, [(13, BASE), (19, BASE)], rows)
        self.assertEqual(list(history), [(hex(BASE), '1 2', '0 2 3 5', '0 5')])

    def test_fused_and_missing_lane(self):
        log = ('PIPE 1 D 0 80000000 0 0\nPIPE 2 R 0 80000000 7 0\n'
               'PIPE 4 E 0 80000000 7 0\nPIPE 7 C 0 80000000 7 1\n')
        rows = pipeline.correlate(pipeline.stock(log, bytes.fromhex('010013000000')),
                                  [(20, BASE), (20, BASE + 2)])
        self.assertEqual(rows, [[1, 2, 3, 7], [None, None, None, 7]])


class PrivilegeTest(unittest.TestCase):
    def test_timing_tracks_occurrences_not_pc(self):
        # A fused pair, a trap and another iteration at the same PC.
        stock = [(100, BASE, None, 19), (100, BASE+4, None, 19),
                 (109, BASE+8, 2, None), (121, BASE, None, 19)]
        port = [(103, BASE, None), (104, BASE+4, None),
                (108, BASE+8, 2), (124, BASE, None)]
        rows = list(trap_trace.timing(stock, port, [(100, 'refill')], [(106, 'q'), (107, 'q')]))
        self.assertEqual([r[9:11] for r in rows[1:]], [[0, 0], [1, 1], [-5, -4], [4, 0]])
        self.assertEqual(rows[1][-2], 'refill')
        self.assertEqual(rows[2][-2], '')
        self.assertEqual(rows[3][-1], 'q*2')
        for bad in (port[:-1], port[:2] + [(108, BASE+8, 3)] + port[3:],
                    port[:3] + [(102, BASE, None)]):
            with self.assertRaises(ValueError):
                list(trap_trace.timing(stock, bad, [], []))

    def test_traps_and_successful_hstatus(self):
        image = bytes.fromhex(trap_trace.source('privilege').read_text())
        rows = []
        for i, (offset, _, cause) in enumerate(trap_trace.PROBES):
            pc = BASE + offset
            bits = int.from_bytes(image[offset:offset+4], 'little')
            rows.append(f'TRAP {i} {pc} {cause} 0' if cause else f'PC {i} {pc} {bits} 0 0 0')
        trace = '\n'.join(rows)
        self.assertEqual(len(trap_trace.reference(trace, image)[0]), 15)
        for bad in (trace.replace(' 21 0', ' 13 0'), trace.replace(' 23 0', ' 23 1'),
                    trace.replace(' 0 0 0', ' 0 0 1'), trace.replace(rows[5] + '\n', '')):
            with self.assertRaises(ValueError):
                trap_trace.reference(bad, image)


class RetirementTest(unittest.TestCase):
    def test_extra_mask(self):
        self.assertEqual(extra_mask(TRACE, 1), 0xff00)
        self.assertEqual(extra_mask(TRACE, 2), 0)
        self.assertEqual(extra_mask(TRACE, 3), 0)
        self.assertEqual(extra_mask(TRACE.replace('65280', '255'), 1), 0)

    def test_expanded_slots_and_relative_cycles(self):
        trace = ['PC 1 268435456 0 0 0 0', f'PC 20 {BASE} 0 1 0 0',
                 f'PC 20 {BASE+8} 0 0 0 0', f'PC 25 {BASE+12} 0 0 0 0']
        rows = [dict(xs_cycle=x, port_cycle=y)
                for x, y in [(20, 50), (20, 50), (20, 51), (25, 52)]]
        self.assertEqual(groups(rows, trace), [2, 3, 2, 1, 3, 2, 4, -3])
        with self.assertRaises(ValueError):
            groups(rows, trace[:-1])


class StageTest(unittest.TestCase):
    def test_recovery_boundaries(self):
        def sample(cycle, **signals):
            values = ' '.join(f'{signals.get(field, 0):x}' for field in FIELDS)
            return f'STAGE {cycle} {values}'

        target = (BASE + 4) // 2
        lines = [sample(1, redirect=1, target=BASE // 2),
                 sample(5, redirect=1, target=target, s1=1),
                 sample(6, s1=1), sample(7, s1=1),
                 sample(9, lanes=2), sample(10, redirect=1, target=target, rob=1),
                 sample(12, rob=1)]
        self.assertEqual(windows(stock(lines, BASE + 8)),
                         [{'predict': 1, 'decode': 4}, {'dispatch': 2}])


class FetchTest(unittest.TestCase):
    def test_predictions(self):
        # A stalled transfer can still carry a redirect. The first CFI
        # crosses a half-block boundary. The last is outside the image.
        log = """FETCH 100 0 40000000 0 0 0 0 0 0 0 0 1 40000000
FETCH 101 1 40000000 10 1 3 1 40000008 1 40000008 1 0 0
FETCH 102 1 4000000f 1e 1 3 1 40000003 1 40000004 0 0 0"""
        self.assertEqual(list(predictions(log, 40)), ['redirect', 'taken', 'return', 'micro', 'ahead'])
        for bad in ('', log + '\n' + log, log.replace('1 40000008 1 0', '1 40000006 1 0')):
            with self.assertRaises(ValueError):
                list(predictions(bad, 40))

    def test_fetch_events(self):
        self.assertEqual(list(port_events([(5, 511 << 15)])),
                         [(5, 'btbHit'), (5, 'microRas'), (5, 'fetchRedirect'), (5, 'rasReturn'),
                          (5, 'aheadTaken'), (5, 'mainHit'), (5, 'tageHit'), (5, 's2Override'), (5, 'trainConflict')])


class ReturnTest(unittest.TestCase):
    def test_release_after_last_retirement(self):
        events = [(1 << 128) | (336 << 132), 0, 1 << 129, 1 << 130, 1 << 128]
        rows = [dict(cycle=t, design='port', event=event, next_retirement='1' if t < 3 else '')
                for t, event in port_events(enumerate(events))]
        self.assertEqual(list(wb.port(rows)), [('0x80005400', 1, 2, 3)])
        with self.assertRaises(ValueError):
            list(wb.port(rows[:3]))

    def test_release_channel(self):
        text = 'WBQ 10 0 1 80000040\nWBQ 12 0 2 80000040\nGRANT 1 17 11 6'
        self.assertEqual(list(wb.stock(text)), [('0x80000040', 10, 11, 17)])
        with self.assertRaises(ValueError):
            list(wb.stock(text.replace('GRANT 1', 'GRANT 0')))

    @patch.object(response, 'stock', return_value=('0x80000440', 0, 0, 1, 1, 5, []))
    @patch.object(response, 'decisions', return_value=[(100,)])
    def test_fifo_beats(self, *_):
        text = 'DFIFO 1 101 0 0 1\nDFIFO 1 102 0 1 1\nDFIFO 1 104 0 1 5\nDFIFO 1 105 0 1 5'
        self.assertEqual(response.backpressure(text), [1, 1, 1, 1, 5])
        with self.assertRaises(ValueError):
            response.backpressure(text.replace('104', '103'))


class MissTest(unittest.TestCase):
    def test_independent_banks(self):
        flags = (1 << 4) | (1 << 5) | (14 << 58) | (17 << 69)
        flags |= (35 << 92) | (29 << 104)
        events = list(port_events([(7, flags)]))
        self.assertEqual(events[-4:], [(7, 'iRefill@0x80000380'), (7, 'dRefill@0x80000440'),
                                       (7, 'l2Hint@0x80000440'), (7, 'l2Hint@0x80000380')])
        rows = [dict(design='port', event=e, cycle=t) for t, e in [(1, 'dMiss'), *events]]
        self.assertEqual(miss.port(rows, '0x80000440'), ['', 6, 6])
        with self.assertRaises(ValueError):
            miss.port(rows[:-2], '0x80000440')

    def test_matching_slot(self):
        trace = """L2S3 1 5 2000 4 1 4 97 0 1 0 1 0
FORWARD2 10 0 80000440 ffff 0 0 0 0 0 1 0 0 0
FORWARD3 11 0 80000440 ffff 1 1 1
DMISS 1 12 80000440 1 0 0 0
L2S3 1 14 2000 4 1 6 1 0 2 1 0 1
HINT 0 15 1 0
HINT 1 15 0 0
HINT 1 16 1 0
GRANT 1 18 1 5
GRANT 1 19 1 5
DMISS 1 19 80000440 1 1 1 0
DMISS 1 20 80000440 1 1 1 1
FORWARD2 20 0 80000440 1 0 ffff 0 0 1 0 0 0 0
FORWARD3 21 0 80000440 1 0 0 0"""
        self.assertEqual(miss.stock(trace), ['0x80000440', -5, 4, 1, 6, 9, '0|10'])
        with self.assertRaises(ValueError):
            miss.stock(trace.replace('1 1 1 1\nFORWARD2', '1 1 1 0\nFORWARD2'))
        with self.assertRaises(ValueError):
            miss.stock(trace.replace('GRANT 1 19 1 5', 'GRANT 1 19 0 5'))


class VectorReplayTest(unittest.TestCase):
    def test_registered_masks(self):
        flags = (1 << 41) | (0xa55a << 42)
        self.assertEqual(list(port_events([(10, flags)])), [(10, 'vectorMask@0xa55a')])
        self.assertEqual(list(port_events([(10, flags & ~(1 << 41))])), [])
        events = ['vectorIssue', 'storeAccepted', 'vectorMask@0x0000', 'vectorRetry',
                  'vectorMask@0xa55a', 'vectorRead', 'storeAccepted']
        rows = [dict(cycle=i, event=event, design='port') for i, event in enumerate(events)]
        attempts, first, last, read = vector.port(rows, 'mixed')
        self.assertEqual((first, last, read), (0, 1, 5))
        self.assertEqual(vector.offsets(attempts), '0|2')
        self.assertEqual(vector.masks(attempts), '0000|a55a')
        for incomplete in (rows[1:], rows[:5], rows[:1] + rows[2:]):
            with self.assertRaises(ValueError):
                vector.port(incomplete, 'mixed')

    def test_skip_scalar_keep_residual(self):
        rows = [dict(program='warm', pipe='0', s2_edge=i, request=request,
                     sq='0001', buffer='0002', replay=str(int(i == 1)))
                for i, request in enumerate(['00ff', 'ffff', '0001'])]
        self.assertEqual(vector.upstream(rows, 'warm'), [(1, 3), (2, 3)])
        with self.assertRaises(ValueError):
            vector.upstream(rows[:2], 'warm')


class ForwardTest(unittest.TestCase):
    def test_two_pipes(self):
        records = """FORWARD2 120 0 80000400 ffff 0 ffff 0 0 1 0 0 0 0
FORWARD2 120 1 80000410 00ff 0 0030 0 0 0 1 0 0 0
FORWARD3 121 1 80000410 00ff 1 0 1
FORWARD3 121 0 80000400 ffff 0 0 0"""
        miss, hit = decisions(records)
        self.assertEqual(miss[:6], [120, 1, '0x80000410', '00ff', '0000', '0030'])
        self.assertEqual(miss[-3:], [1, 0, 1])
        self.assertEqual(hit[8:10], [1, 0])
        for invalid in ('', records.splitlines()[0], records.replace('121 0', '122 0'),
                        records.replace('121 1 80000410', '121 1 80000400')):
            with self.assertRaises(ValueError):
                list(decisions(invalid))

    def test_vector_events(self):
        self.assertEqual(list(port_events([(4, 4096), (5, 8192), (6, 16384)])),
                         [(4, 'vectorFull'), (5, 'vectorPartial'), (6, 'vectorRead')])


class TraceTest(unittest.TestCase):
    def test_fused(self):
        self.assertEqual(upstream(TRACE, IMAGE, ['1', '2'], BASE+6), [(11, BASE), (11, BASE+4)])

    def test_reject_breakpoint(self):
        with self.assertRaisesRegex(ValueError, 'breakpoint PC differs'):
            upstream(TRACE, IMAGE, ['1', '2'], BASE+8)

    def test_reference_status(self):
        status = 'Difftest enabled'
        check_reference(status, TRACE)
        for bad in ('', status+' ABORT', status+' CRITICAL ERROR', status+' BAD TRAP'):
            with self.subTest(status=bad), self.assertRaises(ValueError):
                check_reference(bad, TRACE)

    def test_mismatch_uses_trace_group(self):
        bad = 'Difftest enabled\nv4_low different at pc = 0xdead, right = 0xff, wrong = 0x00'
        with self.assertRaisesRegex(ValueError, 'v4_low mismatch at cycle 11, last commit group 0x80000000'):
            check_reference(bad, TRACE)

    def test_unexpected_store(self):
        status = ('Difftest enabled\nMismatch for store commits\n'
                  'DUT commits addr 0x408, data 0xcf, mask 0x01, pc 0x28\n'
                  'DUT origin: addr 0x400, high:0 low 0 mask:0xffff')
        with self.assertRaisesRegex(ValueError, 'at 0x408 from PC 0x28, DUT base 0x400 mask 0xffff'):
            check_reference(status, TRACE)

    def test_events(self):
        self.assertEqual(list(reference_events(TRACE)), [
            (12, 'STORE@0x80000400/0xff00'), (13, 'STORE@0x80000400/0xff')])
        rows = []

        class Timeline:
            writerow = rows.append

        stream = [(11, BASE), (11, BASE+4), (14, BASE+6)]
        notes = annotate(stream, port_events([(5, 1), (11, 6), (13, 32), (15, 256)]),
                         Timeline(), 'port')
        self.assertEqual(notes, ['11:dMiss|11:l2Miss', '', '13:dFill|13:dRefill@0x80000000'])
        self.assertEqual([r[3] for r in rows], ['', 1, 1, 3, 3, ''])
        self.assertEqual(rows[-1], ['port', 15, 4, '', 'flush'])

    def test_reject_partial(self):
        for broken in (TRACE.split('TRAP')[0], TRACE.replace('3 0\nEND', '2 0\nEND'),
                       TRACE.replace('255 1', '254 1'), TRACE.replace('15 2', '15 1'),
                       TRACE.replace('1049875', '1'), TRACE.replace('1 0 0', '1 0 1')):
            with self.subTest(trace=broken), self.assertRaises(ValueError):
                upstream(broken, IMAGE, ['1', '2'], BASE+6)


if __name__ == '__main__':
    unittest.main()
