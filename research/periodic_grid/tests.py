"""人工对照不读取历史样本或模型。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from periodic_grid.run import step
from periodic_grid.strips import restore
from periodic_grid.letters import trace
from geometry import Unknown
from merged_grid.ownership import joined


def board(dashed, fault=''):
    rows = [bytearray([255])*420 for _ in range(400)]
    xs = [36, 112, 192, 280, 376]
    ys = [28, 88, 154, 212, 278, 342]
    for j, x in enumerate(xs):
        for y in range(ys[0]-2, ys[-1]+2):
            if j == 2 and not ys[1]-2 <= y < ys[2]+2:
                continue
            offset = 4 if fault == '移相' and j == 2 else 0
            if not dashed or (y+offset) % 32 < 23:
                rows[y][x-2:x+2] = bytes(4)
    for y in ys:
        for x in range(xs[0]-2, xs[-1]+2):
            if not dashed or x % 36 < 25:
                for row in rows[y-2:y+2]:
                    row[x] = 0
    if fault == '独有缺口':
        rows[106][190:194] = bytes([255])*4
    if fault == '端点':
        rows[88][190] = 255 if rows[88][190] == 0 else 0
    if fault == '外框':
        rows[102][34:38] = bytes([255])*4
    if fault == '孤立线':
        for row in rows[236:255]:
            row[190:194] = bytes(4)
    if fault == '另一实轴':
        for y in range(210, 280):
            if not dashed or y % 32 < 23:
                rows[y][318:322] = bytes(4)
    return [bytes(r) for r in rows]


def letter(case):
    rows = [bytearray([255])*110 for _ in range(54)]
    for row in rows[15:36]:
        row[37:40] = bytes(3)
    for row in rows[21:23]:
        row[37:58] = bytes(21)
    for row in rows[24:27]:
        row[33:37] = bytes(4)
    if case != '无内笔':
        for row in rows[24:27]:
            row[42:55] = bytes(13)
    if case != '无邻笔':
        for row in rows[28:30]:
            row[42:55] = bytes(13)
    if case != '直线':
        rows[18][40] = 0
    if case == '跨边':
        rows[25][5:105] = bytes(100)
    if case == '触边':
        for row in rows[:24]:
            row[37:40] = bytes(3)
    return [bytes(r) for r in rows]


class Periodic(unittest.TestCase):
    def test_recover(self):
        for dashed in (False, True):
            rows = board(dashed)
            log = {}
            restore(rows, None, dict(adopted=False), dashed, log)
            self.assertEqual(log['targets'], [1])
            self.assertEqual(log['index'], 2)
            self.assertEqual(len(log['cells']), 16)
            self.assertIn([1, 1, 1, 1], log['cells'])
            self.assertIn([2, 1, 1, 2], log['cells'])
            if dashed:
                self.assertEqual(log['vPhase']['period'], 32)
                self.assertEqual(log['hPhase']['period'], 36)
            else:
                self.assertEqual(len(log['contacts']), 2)
            self.assertEqual(rows, board(dashed))

    def test_reject(self):
        for dashed in (False, True):
            for fault in ('独有缺口', '端点', '外框', '孤立线', '另一实轴') + (('移相',) if dashed else ()):
                with self.subTest(dashed=dashed, fault=fault):
                    self.assertRaises(Unknown, restore, board(dashed, fault), None,
                                      dict(adopted=False), dashed, {})
            self.assertRaises(Unknown, restore, board(dashed), None, dict(adopted=False), not dashed, {})
            self.assertRaises(Unknown, restore, board(dashed), [80, 15, 300, 340],
                              dict(adopted=False), dashed, {})

    def test_reversible(self):
        base = dict(adopted=True, vertical=[[0, i] for i in (36, 112, 280, 376)],
                    horizontal=[[0, i] for i in (28, 88, 154, 212, 278, 342)],
                    cells=[[r, c, 1, 1] for r in range(5) for c in range(3)])
        log = {}
        restore(board(True), None, base, True, log)
        self.assertEqual(log['collapsed'], base['cells'])
        base['cells'].pop()
        self.assertRaises(Unknown, restore, board(True), None, base, True, {})

    def test_ink(self):
        detail = dict(vertical=[[0, i] for i in (3, 89, 106)],
                      horizontal=[[0, i] for i in (2, 25, 51)],
                      h=dict(glyphs=[dict(initial=dict(axis=1, interval=0))]))
        marks = []
        clean = trace(letter('字迹'), detail, 1, marks)
        self.assertEqual(clean[25][38], 255)
        self.assertTrue(marks[0]['single'] and marks[0]['inner'])
        self.assertRaises(Unknown, joined, marks[0], [[0, 0, 2, 1], [0, 1, 2, 1]])
        for case in ('无内笔', '无邻笔', '直线', '跨边', '触边'):
            with self.subTest(case=case):
                self.assertRaises(Unknown, trace, letter(case), detail, 1, [])

    def test_no_region(self):
        x = dict(I=dict(valid=False), evidence=dict(I=dict(adopted=False)))
        for a, b in [('I', 'solid'), ('solid', 'dashed'), ('dashed', 'projected'), ('projected', 'fitted')]:
            step([], None, x, a, b, 'none')
            self.assertIs(x[b], x['I'])
            self.assertFalse(x[b+'Pixel']['attempted'])


if __name__ == '__main__':
    unittest.main()
