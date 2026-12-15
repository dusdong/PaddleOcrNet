"""人工像素正反例，独立于历史页、模型和标注。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from band_grid.run import step
from band_grid.bands_check import recenter, separate
from band_grid.overlap import pair
from geometry import Unknown
from periodic_grid.tests import board
from periodic_grid.strips import restore


def digits(case=''):
    rows = list(map(bytearray, board(False, case)))
    for y in (45, 105, 170, 229, 295):
        for row in rows[y:y+24]:
            row[142:145] = bytes(3)
        if case != '残线':
            rows[y][139:145] = bytes(6)
    if case == '触边':
        for row in rows[28:45]:
            row[142:145] = bytes(3)
    return list(map(bytes, rows))


def overlap(fault='', reverse=False):
    rows = [bytearray([255])*64 for _ in range(48)]
    bottom = 31 if fault == '交叠不足' else 33
    for row in rows[10:bottom+1]:
        row[20:23] = bytes(3)
    for row in rows[10:13]:
        row[20:43] = bytes(23)
    rows[bottom-1][23] = 0
    top = 27 if fault == '交叠不足' else 17
    x = 29 if fault == '过远' else 26
    end = 33 if fault == '交叠不足' else 34
    for row in rows[top:end+1]:
        row[x:x+3] = bytes(3)
    if fault != '无分支':
        for i in (top, 33):
            rows[i][x:40] = bytes(40-x)
    if fault == '触边':
        for row in rows[:10]:
            row[20:23] = bytes(3)
    boxes = [[20, 10, 42, bottom], [x, top, x+2 if fault == '无分支' else 39, end]]
    if reverse:
        boxes = [[a, 47-d, c, 47-b] for a, b, c, d in boxes]
        rows.reverse()
    return list(map(bytes, rows)), (0, 48-30 if reverse else 30), dict(
        hits=[21, x], parts=[dict(box=b) for b in boxes], wide=fault == '跨边')


class Band(unittest.TestCase):
    def test_strokes(self):
        trial = dict(vertical=[(0, x) for x in (36, 112, 143.5, 192, 280, 376)],
                     horizontal=[(0, y) for y in (28, 88, 154, 212, 278, 342)],
                     v=dict(glyphs=[dict(initial=dict(axis=2))]), h=dict(glyphs=[]))
        review = dict(trial=trial, ink=[], survivor=192, targets=[1])
        result = dict(lPixel=dict(reason='无横迹待复核'), bundle=dict(valid=False),
                      evidence=dict(L=dict(review=review), bundle=dict(adopted=False)))
        log = {}
        separate(digits(), None, result, log)
        self.assertEqual(log['excluded'], [143.5])
        self.assertEqual(len(log['cells']), 16)
        self.assertEqual(len(log['contacts']), 2)
        for case in ('残线', '触边', '独有缺口', '另一实轴'):
            with self.subTest(case=case):
                self.assertRaises(Unknown, separate, digits(case), None, result, {})
        review['targets'] = [2]
        self.assertRaises(Unknown, separate, digits(), None, result, {})

    def test_projection(self):
        for reverse in (False, True):
            rows, axis, mark = overlap(reverse=reverse)
            points = pair(rows, axis, mark)
            self.assertEqual(len(points), sum(r.count(0) for r in rows))
            self.assertEqual(mark['overlap'], [1, 11])
        for case in ('交叠不足', '过远', '无分支', '触边', '跨边'):
            with self.subTest(case=case):
                self.assertRaises(Unknown, pair, *overlap(case))

    def test_center(self):
        base = dict(adopted=True)
        restore(board(True), None, dict(adopted=False), True, base)
        self.assertRaises(Unknown, recenter, board(True), None, base, {})
        shifted = deepcopy(base)
        shifted['vertical'][0] = (0, 36.5)
        log = {}
        recenter(board(True), None, shifted, log)
        for key in ('vertical', 'horizontal', 'cells'):
            self.assertEqual(log[key], base[key])
        self.assertEqual(log['before']-log['after'], .5)
        for case in ('移相', '端点', '外框', '独有缺口'):
            self.assertRaises(Unknown, recenter, board(True, case), None, shifted, {})
        self.assertRaises(Unknown, recenter, board(False), None, shifted, {})
        for offset in (.5, 1):
            tmp = deepcopy(shifted)
            tmp['vertical'][1] = (0, 112+offset)
            self.assertRaises(Unknown, recenter, board(True), None, tmp, {})
        shifted['cells'].pop()
        self.assertRaises(Unknown, recenter, board(True), None, shifted, {})

    def test_no_region(self):
        x = dict(bundle=dict(valid=False), evidence=dict(bundle=dict(adopted=False)))
        source = 'bundle'
        for name in ('ruled', 'overlap', 'centered', 'refined'):
            step([], None, x, source, name)
            self.assertIs(x[name], x['bundle'])
            self.assertFalse(x[name+'Pixel']['attempted'])
            source = name


if __name__ == '__main__':
    unittest.main()
