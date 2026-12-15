"""独立人工像素和结构输入，不用旧图、答案或模型。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from witness_grid.run import step
from witness_grid.glyphs import enclosed
from witness_grid.lines import agrees, early, witness
from band_grid.tests import digits
from periodic_grid.tests import board
from geometry import Unknown


def screening(rows, profiles=8, levels=4):
    symbol = dict(accepted=False, evidence=dict(
        rect=[0, 0, len(rows[0]), len(rows)], pairs=[[[18, 20+i*40], [33, 20+i*40]] for i in range(8)],
        pairedProfiles=profiles))
    return witness(rows, symbol, dict(accepted=False, levels=list(range(levels))))


def letter(fault=''):
    rows = [bytearray([255])*65 for _ in range(54)]
    for line in rows[11:37]:
        line[20:23] = bytes(3)
    for line in rows[14:16]:
        line[20:44] = bytes(24)
    # 竖向投影无分叉，横向截面有夹白。
    for line in rows[17:22]:
        line[16:18] = bytes(2)
    rows[16][17:20] = bytes(3)
    if fault == '无分支':
        for line in rows[17:22]:
            line[18:20] = bytes(2)
    if fault == '外连':
        for line in rows[:14]:
            line[20:23] = bytes(3)
    for line in rows[21:27]:
        line[27:41] = bytes(14)
    if fault != '完整横条':
        rows[23][34] = 255
    if fault != '缺邻笔':
        rows[30][27:41] = bytes(14)
    mark = dict(hits=[21, 30], wide=fault == '跨边',
                parts=[dict(box=[16, 11, 43, 36], forks=0),
                       dict(box=[27, 21, 40, 26], forks=0 if fault == '完整横条' else 1)])
    return list(map(bytes, rows)), (0, 24), mark


class Witness(unittest.TestCase):
    def test_agreement(self):
        check = screening(board(False))
        self.assertTrue(check['accepted'])
        grid = check['grid']
        result = dict(refined=dict(adopted=True, cells=list(reversed(grid['cells']))),
                      evidence=dict(refined=deepcopy(grid)))
        self.assertTrue(agrees(check, result))
        for key in ('vertical', 'horizontal'):
            other = deepcopy(result)
            other['evidence']['refined'][key][0] = (0, 39)
            self.assertFalse(agrees(check, other))
        result['refined']['cells'].pop()
        self.assertFalse(agrees(check, result))
        self.assertFalse(agrees(dict(accepted=False), result))

    def test_rejection(self):
        for fault in ('独有缺口', '端点', '外框', '另一实轴', '孤立线'):
            self.assertFalse(screening(board(False, fault))['accepted'])
        self.assertFalse(screening(board(True))['accepted'])
        self.assertFalse(screening(board(False), profiles=7)['accepted'])
        self.assertFalse(screening(board(False), levels=3)['accepted'])
        self.assertFalse(witness([], dict(accepted=True, evidence={}), {})['attempted'])

    def test_pane(self):
        rows = [bytearray([180])*450 for _ in range(380)]
        for i in (40, 140, 240, 340):
            for row in rows:
                row[i-5:i+4] = bytes([37])*9
                row[i+5:i+7] = bytes([235])*2
            for row in rows[i-5:i+4]:
                row[:] = bytes([37])*450
            for row in rows[i+5:i+7]:
                row[:] = bytes([235])*450
        check = screening(rows)
        self.assertFalse(check['pane']['accepted'])
        self.assertNotIn('grid', check)

    def test_orthogonal(self):
        rows, axis, mark = letter()
        clean = enclosed(rows, axis, mark)
        self.assertGreaterEqual(mark['across'], 3)
        self.assertEqual(clean[24][21], 255)
        self.assertEqual(clean[30][30], 0)
        self.assertEqual(rows[24][21], 0)
        for fault in ('外连', '完整横条', '跨边', '缺邻笔', '无分支'):
            with self.subTest(fault=fault):
                self.assertRaises(Unknown, enclosed, *letter(fault))

    def test_early(self):
        trial = dict(vertical=[(0, x) for x in (36, 112, 143.5, 192, 280, 376)],
                     horizontal=[(0, y) for y in (28, 88, 154, 212, 278, 342)],
                     v=dict(glyphs=[dict(initial=dict(axis=2))]), h=dict(glyphs=[]), x=192,
                     tracks=[dict(x=192)], segments=[dict(row=1, joints=[True, True])])
        result = dict(refined=dict(valid=True, adopted=False), hPixel=dict(reason='端点相连或墨迹范围过大'),
                      evidence=dict(H=dict(review=trial)))
        log = {}
        early(digits(), None, result, log)
        self.assertEqual(log['excluded'], [143.5])
        self.assertEqual(log['targets'], [1])
        for case in ('残线', '触边', '独有缺口', '另一实轴'):
            self.assertRaises(Unknown, early, digits(case), None, result, {})
        trial['segments'][0]['row'] = 3
        self.assertRaises(Unknown, early, digits(), None, result, {})
        trial['segments'][0]['row'] = 1
        result['refined']['adopted'] = True
        self.assertRaises(Unknown, early, digits(), None, result, {})

    def test_without_crop(self):
        x = dict(refined=dict(valid=False), evidence=dict(refined=dict(adopted=False)))
        before = 'refined'
        for name in ('nested', 'early', 'focused'):
            step([], None, x, before, name)
            self.assertIs(x[name], x['refined'])
            self.assertFalse(x[name+'Pixel']['attempted'])
            before = name


if __name__ == '__main__':
    unittest.main()
