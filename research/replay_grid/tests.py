"""只使用人工字迹、线条和前序观察，不读取原件或答案。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pair_grid.tests import fixture
from replay_grid.run import step, side_mark, check_cell, outline, digits
from geometry import Unknown


def flat(pair, fault='', offset=0):
    image, raw = fixture(.5, fault)
    rows = list(map(bytearray, image))
    review = raw['evidence']['H']['review']
    winner, rival = review['tracks']
    if not pair:
        for line in rows[214:276]:
            line[190:194] = bytes([255])*4
        winner['bands'].pop()
        review['sparse'] = []
        del review['baseVertical'][2]
    if fault == '异行':
        rival['bands'][0]['row'] = 2
    if fault == '错序':
        review['sparse'][0]['index'] += 1
    if offset:
        for key in ('baseVertical', 'baseHorizontal'):
            for line in review[key]:
                line[1] += offset
        for track in review['tracks']:
            track['x'] += offset
        rows = [bytearray([255])*(420+offset) for _ in range(offset)] + [
            bytearray([255])*offset+row for row in rows]
    raw.update(adjusted=dict(valid=not pair, adopted=False, cells=[], boxes=[]),
               zPixel=dict(reason='没有局部多迹竞争'))
    raw['evidence']['Z'] = dict(review=dict(trial=dict(tracks=[winner])))
    return list(map(bytes, rows)), raw


def side(fault=''):
    # 两个分离的主笔，内笔与一个开口向上的侧笔。
    blocks = [dict(main=True, box=[3, 5, 18, 28], forks=4),
              dict(main=False, box=[6, 14, 15, 16], forks=1, neighbors=[11, 21]),
              dict(main=True, box=[21, 4, 38, 28], forks=7)]
    area = {(x, y) for x in range(42, 54) for y in range(9, 28)
            if (x < 45 or x > 50 or y >= 25)}
    if fault == '短横':
        area = {(x, y) for x in range(42, 54) for y in range(14, 17)}
    if fault == '残线':
        area = {(x, y) for x in range(42, 45) for y in range(9, 28)}
    if fault == '异格':
        area = {(x+35, y) for x, y in area}
    xs, ys = zip(*area)
    blocks.append(dict(main=False, box=[min(xs), min(ys), max(xs), max(ys)], forks=0))
    return dict(parts=blocks, axis=1, index=1), [set(), set(), set(), area]


class Replay(unittest.TestCase):
    def test_parallel(self):
        for pair, name in [(True, 'double'), (False, 'single')]:
            for shift in (0, 7):
                rows, v = flat(pair, offset=shift)
                delivered, trace = step(rows, [0, 0, 420+shift, 630+shift], v, v['adjusted'], name)
                self.assertTrue(trace['accepted'], trace)
                self.assertEqual(len(trace['trial']['contacts']), 4 if pair else 2)
                self.assertEqual(len(delivered['cells']), 17 if pair else 16)
                self.assertEqual(len(delivered['cells']), len(delivered['boxes']))

    def test_rejection(self):
        for name in ('double', 'single'):
            for fault in ['端点', '异行', '独有缺口', '另一实轴', '残迹', '触边', '外框'] + (
                    ['错序'] if name == 'double' else []):
                with self.subTest(name=name, fault=fault):
                    rows, v = flat(name == 'double', fault)
                    old = v['adjusted']
                    delivered, trace = step(rows, [0, 0, 420, 630], v, old, name)
                    self.assertIs(delivered, old)
                    self.assertFalse(trace['accepted'])
                    self.assertTrue(trace['reason'])

    def test_recheck_digit(self):
        for fault in ('', '触线', '孤立', '无邻字'):
            rows = [bytearray([255])*100 for _ in range(64)]
            for y in range(17, 39):
                rows[y][62:65] = bytes(3)
                if fault != '无邻字':
                    rows[y][36:39] = rows[y][48:51] = bytes(3)
            for y in (17, 18, 37, 38):
                if fault != '无邻字':
                    rows[y][36:51] = bytes(15)
            if fault != '孤立':
                rows[18][58:65] = bytes(7)
            if fault == '触线':
                for row in rows[3:18]:
                    row[62:65] = bytes(3)
            trial = dict(vertical=[(0, 5), (0, 92)], horizontal=[(0, 3), (0, 57)],
                         radius=2, excluded=[63.5])
            if fault:
                self.assertRaises(Unknown, digits, rows, trial)
            else:
                digits(rows, trial)
                self.assertEqual(trial['digits'][0]['marks'][0]['neighbor'], [36, 17, 50, 38])

    def test_near_real_axis(self):
        rows, v = flat(True)
        damaged = list(map(bytearray, rows))
        for row in damaged[88:155]:
            row[121:125] = bytes(4)
        old = v['adjusted']
        outcome, log = step(list(map(bytes, damaged)), [0, 0, 420, 630], v, old, 'double')
        self.assertFalse(log['accepted'])
        self.assertIs(outcome, old)

    def test_strokes(self):
        mark, parts = side()
        side_mark(mark, parts, (0, 16))
        self.assertEqual(mark['rowForks'], 16)
        for fault in ('短横', '残线', '异格'):
            self.assertRaises(Unknown, side_mark, *side(fault), (0, 16))

    def test_cell(self):
        trial = dict(vertical=[[0, 1], [0, 30], [0, 75]],
                     horizontal=[[0, 1], [0, 16], [0, 39]], cells=[[0, 0, 2, 2]])
        mark, parts = side()
        check_cell(mark, parts[-1], trial)
        self.assertRaises(Unknown, check_cell, mark, side('异格')[1][-1], trial)
        trial['cells'] = [[0, 0, 2, 1], [0, 1, 2, 1]]
        self.assertRaises(Unknown, check_cell, mark, parts[-1], trial)

    def test_corner(self):
        rows, raw = flat(False)
        trial = dict(vertical=raw['evidence']['H']['review']['baseVertical'],
                     horizontal=raw['evidence']['H']['review']['baseHorizontal'],
                     contacts=[], cells=[], projection=None, maxError=None)
        outline(rows, [0, 0, 420, 630], trial)
        broken = list(map(bytearray, rows))
        for line in broken[26:31]:
            line[34:39] = bytes([255])*5
        self.assertRaises(Unknown, outline, broken, [0, 0, 420, 630], trial)


if __name__ == '__main__':
    unittest.main()
