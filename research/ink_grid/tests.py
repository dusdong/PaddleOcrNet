"""内存画布正反对照，不调用推理或读取外部样本。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ink_grid.run import horizontal, inside, step, prior, filter_image
from geometry import Unknown
from recheck.tests import replay
from grid_evidence.tests import divider
from trust.tests import grid, view


def strokes():
    rows = [bytearray([255])*110 for _ in range(60)]
    for y in range(19, 42):
        rows[y][39:42] = bytes(3)
    for y in (19, 20, 39, 40):
        rows[y][39:63] = bytes(24)
    for y in (29, 30):
        rows[y][35:39] = bytes(4)
    for y in (26, 27, 29, 30, 33, 34):
        rows[y][46:60] = bytes(14)
    return rows


def identify(rows, mark):
    return horizontal(rows, (0., 30), (0., 4), (0., 106), mark)


class InkTests(unittest.TestCase):
    def test_inner_strokes(self):
        rows, mark = strokes(), {}
        ink = identify(rows, mark)
        self.assertEqual(len(mark['parts']), 2)
        self.assertIn((50, 30), ink)
        self.assertNotIn((50, 34), ink)
        self.assertTrue(mark['parts'][0]['main'])
        self.assertFalse(mark['parts'][1]['main'])
        marks = [dict(axis=1, interval=1)]
        inside(marks, [[0, 0, 2, 2]])
        for cell in ([0, 1, 2, 1], [0, 0, 1, 2], [1, 0, 2, 2]):
            self.assertRaises(Unknown, inside, marks, [cell])

    def test_keep_dividers(self):
        for case in ('短横', '长横', '断线', '触边', '无邻笔', '字外残线'):
            with self.subTest(case=case):
                rows = strokes()
                if case == '短横':
                    rows = [bytearray([255])*110 for _ in rows]
                    for row in rows[29:31]:
                        row[46:60] = bytes(14)
                if case in ('长横', '断线', '字外残线'):
                    for row in rows[29:31]:
                        if case == '字外残线':
                            row[70:79] = bytes(9)
                        else:
                            row[4:106] = bytes(102)
                            if case == '断线':
                                row[45:60] = bytes([255])*15
                if case == '触边':
                    rows[20][4:39] = bytes(35)
                if case == '无邻笔':
                    for row in rows[26:28]:
                        row[46:60] = bytes([255])*14
                self.assertRaises(Unknown, identify, rows, {})

    def test_horizontal_replay(self):
        rows = divider(0, range(128, 172))
        for row in rows[149:152]:
            row[162:182] = bytes(20)
        for row in rows[268:272]:
            row[27:223] = bytes([255])*196
        for y, row in enumerate(strokes()):
            rows[y+240][30:140] = row
        base = replay(rows, 'J')
        geo = base['evidence']['Y']
        geo['cells'] = [cell for cell in geo['cells'] if cell[0] < 2 or cell[1]]
        geo['cells'].append([2, 0, 2, 1])
        base['Y'] = prior.old.export(dict(valid=True, cells=geo['cells']), geo, '初始')
        data = list(map(bytes, rows))
        prior.step(data, None, base, 'region', 'Y', 'T')
        self.assertEqual(base['tPixel']['reason'], '无法排除真实短线')
        step(data, [0, 0, 450, 380], base, 'T', 'F')
        self.assertTrue(base['fPixel']['accepted'], base['fPixel'])
        self.assertIn([2, 0, 2, 2], base['F']['cells'])
        self.assertEqual(base['evidence']['F']['collapsed'], sorted(geo['cells']))
        self.assertEqual(data, list(map(bytes, rows)))

    def test_rivals(self):
        for case in ('多笔', '双段', '同证', '触边', '孤竖', '无邻字', '不可逆', '原无轴', '原图缺角'):
            with self.subTest(case=case):
                rows = divider(0, range(128, 172))
                if case != '孤竖':
                    for row in rows[128:131]:
                        row[165:174] = bytes(9)
                if case != '无邻字':
                    for i, row in enumerate(rows[128:172]):
                        start = 141+i//4
                        row[start:start+4] = bytes(4)
                    for row in rows[128:131]+rows[169:172]:
                        row[141:158] = bytes(17)
                if case == '多笔':
                    for row in rows[128:172]:
                        row[275:279] = bytes(4)
                    for row in rows[149:152]:
                        row[265:289] = bytes(24)
                if case == '双段':
                    for row in rows[270:350]:
                        row[123:127] = bytes(4)
                if case in ('同证', '触边'):
                    for row in rows[110:190 if case == '同证' else 128]:
                        row[170:174] = bytes(4)
                if case == '原图缺角':
                    for row in rows[26:35]:
                        row[21:30] = bytes([255])*9
                base = replay(rows, 'J', case not in ('原无轴', '原图缺角'))
                if case == '不可逆':
                    base['evidence']['Y']['cells'] = grid(4)['cells']
                base['fPixel'] = dict(accepted=False)
                step(list(map(bytes, rows)), [0, 0, 450, 380], base, 'Y', 'W')
                expected = case in ('多笔', '双段', '原无轴')
                self.assertEqual(base['wPixel']['accepted'], expected, base['wPixel'])
                if expected:
                    self.assertEqual(len(base['W']['cells']), 14 if case == '双段' else 13)
                    if case == '原无轴':
                        self.assertEqual(len(base['evidence']['W']['turns']), 4)
                    else:
                        self.assertEqual(base['evidence']['W']['collapsed'], grid(3)['cells'])
                else:
                    self.assertEqual(base['Y'], base['W'])

    def test_no_region(self):
        rows = list(map(bytes, divider(0, [])))
        base = replay(rows, 'J')
        step(rows, None, base, 'J', 'F')
        step(rows, None, base, 'F', 'W')
        self.assertEqual(base['J'], base['W'])
        self.assertFalse(base['wPixel']['attempted'])
        self.assertRaises(ValueError, filter_image, rows, dict(view(), tokens=[]))


if __name__ == '__main__':
    unittest.main()
