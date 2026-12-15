"""用人工线层和字形检验采纳与拒改，不访问样本和模型。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pair_grid.run import step
from pair_grid.proof import parallel_pair, single_mark
from contact_grid.contacts import turn
from geometry import Unknown
from periodic_grid.tests import board
from periodic_grid.letters import trace


def fixture(offset=None, fault=''):
    rows = list(map(bytearray, board(False, fault)))
    rows += [bytearray([255])*420 for _ in range(230)]
    for line in rows[210:280]:
        line[190:194] = bytes(4)
    for line in rows[102:123]:
        line[142:145] = bytes(3)
    if fault != '残迹':
        rows[102][139:145] = bytes(6)
    if fault == '触边':
        for line in rows[88:103]:
            line[142:145] = bytes(3)
    vs = [[0, i] for i in (36, 112, 280, 376)]
    hs = [[0, i] for i in (28, 88, 154, 212, 278, 342)]
    base = dict(adopted=offset is None, vertical=vs, horizontal=hs,
                cells=[[r, c, 1, 1] for r in range(5) for c in range(3)])
    review = dict(baseVertical=vs, baseHorizontal=hs, tracks=[
        dict(x=192, bands=[dict(row=1), dict(row=3)]),
        dict(x=143.5, bands=[dict(row=1)])])
    if offset is not None:
        line = [0, 192+offset]
        review['sparse'] = [dict(index=2, line=line, rows=[1, 3])]
        review['baseVertical'] = vs[:2]+[line]+vs[2:]
    return list(map(bytes, rows)), dict(focused=dict(base, valid=True),
        evidence=dict(focused=base, H=dict(review=review)), hPixel=dict(reason='没有唯一短轴候选'))


def glyph():
    rows = [bytearray([255])*110 for _ in range(54)]
    for line in rows[12:38]:
        line[35:38] = line[56:59] = bytes(3)
    for y in (12, 19, 31, 37):
        rows[y][35:59] = bytes(24)
    for row in rows[24:27]:
        row[31:35] = bytes(4)
        row[42:53] = bytes(11)
    detail = dict(vertical=[[0, i] for i in (3, 89, 106)],
                  horizontal=[[0, i] for i in (2, 25, 51)],
                  h=dict(glyphs=[dict(initial=dict(axis=1, interval=0))]))
    return list(map(bytes, rows)), detail


class Pair(unittest.TestCase):
    def test_two_bands(self):
        rows, x = fixture()
        log = {}
        parallel_pair(rows, None, x, False, log)
        self.assertEqual(log['targets'], [1, 3])
        self.assertEqual(len(log['contacts']), 4)
        self.assertEqual(log['competitors'], [dict(x=143.5, row=1, ink=66)])
        self.assertEqual(log['collapsed'], x['focused']['cells'])
        x['evidence']['focused']['cells'].pop()
        self.assertRaises(Unknown, parallel_pair, rows, None, x, False, {})

    def test_half_pixel(self):
        for offset in (.5, -.5):
            rows, x = fixture(offset)
            log = {}
            parallel_pair(rows, None, x, True, log)
            self.assertEqual(log['offset'], offset)
            self.assertEqual(log['vertical'][2], (0., 192.))
        for bad in (0., .25, 1.):
            rows, x = fixture(bad)
            self.assertRaises(Unknown, parallel_pair, rows, None, x, True, {})

    def test_sparse_identity(self):
        for prop, value in [('index', 1), ('rows', [0, 3]), ('line', [.02, 192.5])]:
            rows, x = fixture(.5)
            x['evidence']['H']['review']['sparse'][0][prop] = value
            self.assertRaises(Unknown, parallel_pair, rows, None, x, True, {})

    def test_reject_and_retain(self):
        for fault in ('触边', '残迹', '另一实轴', '端点', '独有缺口', '外框'):
            with self.subTest(fault=fault):
                rows, x = fixture(None, fault)
                step(rows, [0, 0, 420, 630], x, 'focused', 'paired')
                self.assertFalse(x['pairedPixel']['accepted'])
                self.assertIs(x['paired'], x['focused'])
        rows, x = fixture()
        x['evidence']['H']['review']['tracks'][1]['bands'][0]['row'] = 2
        self.assertRaises(Unknown, parallel_pair, rows, None, x, False, {})

    def test_original_ink(self):
        rows, detail = glyph()
        marks = []
        trace(rows, detail, 1, marks)
        mark, = marks
        clean = single_mark(rows, detail, mark)
        self.assertEqual((rows[25][42], clean[25][42]), (0, 255))
        for bad in (dict(wide=True), dict(single=[1]), dict(removed=0)):
            self.assertRaises(Unknown, single_mark, rows, detail, dict(mark, **bad))
        damaged = list(map(bytearray, rows))
        for line in damaged[:13]:
            line[35] = 0
        self.assertRaises(Unknown, single_mark, list(map(bytes, damaged)), detail, mark)

    def test_orthogonal_only(self):
        rows = [bytes(5)]*5
        self.assertEqual(turn(rows, {(2, 2)}, {(2, 3)})['adjacent'], [[(2, 2), (2, 3)]])
        for pt in [(3, 3), (2, 4)]:
            self.assertRaises(Unknown, turn, rows, {(2, 2)}, {pt})
        self.assertRaises(Unknown, turn, [bytes([1])*5]*5, {(2, 2)}, {(2, 3)})

    def test_no_region(self):
        x = dict(focused=dict(valid=False), evidence=dict(focused=dict(adopted=False)))
        for name in ('paired', 'aligned', 'isolated', 'adjusted'):
            step([], None, x, 'focused', name)
            self.assertIs(x[name], x['focused'])
            self.assertFalse(x[name+'Pixel']['attempted'])


if __name__ == '__main__':
    unittest.main()
