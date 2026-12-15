"""内存合成的真短界、残线、字迹和边框对照。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from merged_grid.run import prior, old, step
from merged_grid.ownership import across, joined
from contact_grid.tests import glyph
from ink_grid.tests import strokes
from recheck.tests import replay
from geometry import Unknown


def board(case):
    rows = list(map(bytearray, glyph('内横')))
    # 右侧两列在当前行合并，十字竖笔正好压住内轴。
    for row in rows[112:188]:
        row[323:327] = bytes([255])*4
        row[265:289] = bytes([255])*24
    for row in rows[128:172]:
        row[323:327] = bytes(4)
    for row in rows[149:152]:
        row[312:338] = bytes(26)
    if case == '残线':
        rows[140][123:127] = bytes([255])*4
    if case == '单端':
        for row in rows[110:120]:
            row[122:128] = bytes([255])*6
    if case == '同证':
        for row in rows[110:190]:
            row[271:275] = bytes(4)
    if case == '断角':
        for row in rows[26:35]:
            row[21:30] = bytes([255])*9
    return list(map(bytes, rows))


def start(rows, case):
    fixed = case in ('原轴', '不可逆')
    x = replay(rows, 'J', fixed)
    ev = x['evidence']
    if case != '不可逆':
        ev['Y']['cells'] = [c for c in ev['Y']['cells'] if c[0] != 1 or c[1] == 0]+[[1, 1, 1, 2]]
    x['T'] = x['F'] = old.export(dict(valid=True, cells=ev['Y']['cells']), ev['Y'], '初始')
    ev['T'] = ev['F'] = ev['Y']
    x['ePixel'] = x['fPixel'] = dict(accepted=False, reason='无')
    bounds = [0, 0, 450, 380]
    prior.prior.step(rows, bounds, x, 'F', 'W')
    for a, b in ('WZ', 'ZN', 'NB', 'BQ'):
        prior.step(rows, bounds, x, a, b, False)
    step(rows, bounds, x, 'Q', 'L')
    return x


class Ownership(unittest.TestCase):
    def test_single(self):
        for case in ('原轴', '无轴', '残线', '单端', '同证', '断角', '不可逆'):
            with self.subTest(case=case):
                rows = board(case)
                result = start(rows, case)
                decision = result['lPixel']
                if case in ('原轴', '无轴'):
                    self.assertEqual(result['zPixel']['reason'], '没有局部多迹竞争')
                    self.assertTrue(decision['accepted'], decision)
                    self.assertEqual(len(result['L']['cells']), 12)
                    proof = result['evidence']['L']
                    self.assertEqual(len(proof['contacts']), 2)
                    self.assertIn('collapsed' if case == '原轴' else 'turns', proof)
                else:
                    self.assertFalse(decision['accepted'])
                    self.assertEqual(result['L'], result['Q'])
                self.assertEqual(rows, board(case))

    def test_crossing(self):
        vs = [(0., x) for x in (4, 40, 106)]
        hs = [(0., y) for y in (2, 30, 58)]
        for case in ('字迹', '跨边', '真实竖线', '孤横', '未跨内轴', '两块触轴'):
            rows = strokes()
            if case == '跨边':
                for row in rows[29:31]:
                    row[4:106] = bytes(102)
            if case == '真实竖线':
                for row in rows:
                    row[44:48] = bytes(4)
            if case == '孤横':
                rows = [bytearray([255])*110 for _ in rows]
                rows[30][30:60] = bytes(30)
            axes = vs if case != '未跨内轴' else [vs[0], (0., 75), vs[2]]
            if case == '两块触轴':
                axes = [vs[0], (0., 46), vs[2]]
            mark = {}
            if case == '字迹':
                clean = across(rows, axes, hs, 1, 0, 1, mark)
                self.assertEqual(clean[29][39], 255)
                self.assertEqual(rows[29][39], 0)
                joined(mark, [[0, 0, 2, 2]])
                for cells in ([[0, 0, 2, 1]], [[0, 0, 1, 2]]):
                    self.assertRaises(Unknown, joined, mark, cells)
            else:
                self.assertRaises(Unknown, across, rows, axes, hs, 1, 0, 1, mark)

    def test_absent(self):
        result = start(board('原轴'), '原轴')
        for a, b in ('QL', 'LM', 'MI'):
            step([], None, result, a, b)
            self.assertEqual(result['Q'], result[b])
            self.assertFalse(result[b.lower()+'Pixel']['attempted'])


if __name__ == '__main__':
    unittest.main()
