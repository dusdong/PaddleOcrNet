"""人工截面、断线和内存画布，不读模型或样本。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contact_grid.run import prior, step, filter_image
from contact_grid.contacts import foot, turn, match, pattern
from contact_grid.measure import pane, refine, samples
from geometry import Unknown
from grid_evidence.tests import divider
from recheck.tests import replay
from trust.tests import view


def glyph(kind):
    rows = divider(0, range(128, 172))
    for row in rows[168:172]:
        row[152:192] = bytes(40)
    if kind == '双腿':
        for row in rows[138:170]:
            row[152:156] = row[188:192] = bytes(4)
    if kind in ('内横', '同证', '单端'):
        for row in rows[143:146]:
            row[170:190] = bytes(20)
    if kind in ('同证', '单端'):
        for row in rows[110:190 if kind == '同证' else 128]:
            row[170:174] = bytes(4)
    for row in rows[128:172]:
        row[275:279] = bytes(4)
    for row in rows[149:152]:
        row[265:289] = bytes(24)
    return list(map(bytes, rows))


class Contact(unittest.TestCase):
    def test_rivals(self):
        for kind in ('内横', '双腿', '同证', '单端', '孤笔'):
            with self.subTest(kind=kind):
                rows = glyph(kind)
                if kind in ('内横', '双腿'):
                    area, _ = foot(rows, 172, 114, 186, 25, 225)
                    self.assertIn((171, 130), area)
                else:
                    self.assertRaises(Unknown, foot, rows, 172, 114, 186, 25, 225)
                base = replay(rows, 'J')
                base['F'] = base['Y']
                base['evidence']['F'] = base['evidence']['Y']
                base['fPixel'] = dict(accepted=False)
                bounds = [0, 0, 450, 380]
                prior.step(rows, bounds, base, 'F', 'W')
                step(rows, bounds, base, 'W', 'Z', False)
                if kind in ('内横', '双腿'):
                    self.assertTrue(base['zPixel']['accepted'], (base['wPixel'], base['zPixel']))
                    self.assertEqual(base['evidence']['Z']['collapsed'], sorted(base['F']['cells']))
                    self.assertEqual(len(base['Z']['cells']), 13)
                else:
                    self.assertFalse(base['zPixel']['accepted'])
                    self.assertEqual(base['W'], base['Z'])
                self.assertEqual(rows, glyph(kind))

    def test_turn(self):
        rows = [bytes(4)]*4
        self.assertEqual(turn(rows, {(1, 1)}, {(1, 1)}), dict(shared=[(1, 1)]))
        self.assertEqual(turn(rows, {(1, 1)}, {(1, 2)})['adjacent'], [[(1, 1), (1, 2)]])
        for point in ((2, 2), (1, 3)):
            self.assertRaises(Unknown, turn, rows, {(1, 1)}, {point})
        self.assertRaises(Unknown, turn, [bytes([255])*4]*4, {(1, 1)}, {(1, 2)})

    def test_gaps(self):
        axes = [(0., i) for i in (10, 30, 50, 70)]
        other = [(0., 0), (0., 144)]
        rows = [bytearray([255])*80 for _ in range(144)]
        for y, row in enumerate(rows):
            if y % 40 not in range(15, 25):
                for _, x in axes:
                    row[x-2:x+2] = bytes(4)
        phase = pattern(rows, axes, other)
        self.assertEqual(phase['period'], 40)
        self.assertEqual(match(rows, axes, 30, range(4, 44), phase), list(range(15, 25)))
        rows[33][28:32] = bytes([255])*4
        self.assertRaises(Unknown, match, rows, axes, 30, range(4, 44), phase)
        rows[105] = bytearray([255])*80
        self.assertRaises(Unknown, pattern, rows, axes, other)

    def test_panes(self):
        for bg, count in ((185, 2), (185, 1), (255, 2)):
            rows = [bytearray([bg])*450 for _ in range(380)]
            for i in (40, 140, 240, 340):
                for row in rows:
                    row[i-5:i+4] = bytes([37])*9
                    row[i+5:i+7] = bytes([235])*2
                for row in rows[i-5:i+4]:
                    row[:] = bytes([37])*450
                if count == 2:
                    for row in rows[i+5:i+7]:
                        row[:] = bytes([235])*450
            decision = pane(rows, dict(accepted=True, evidence=dict(rect=[0, 0, 450, 380])))
            self.assertEqual(decision['accepted'], count < 2 or bg == 255)
        self.assertRaises(ValueError, filter_image, rows, dict(view(), tokens=[]))

    def test_subpixel(self):
        row = bytes([255]*8+[64, 0, 0, 0, 191]+[255]*8)
        self.assertAlmostEqual(samples([row], (0., 10))[0][1], 10+64/255)
        axes = [(0., x) for x in (5, 8, 10, 15)]
        self.assertRaises(Unknown, refine, [row]*70, axes, {})
        axes[-1] = (.01, 15)
        self.assertRaises(Unknown, refine, [bytes([255])*21]*70, axes, {})

    def test_no_region(self):
        base = replay(glyph('内横'), 'J')
        base.update(W=base['J'])
        base['evidence']['W'] = base['evidence']['J']
        for source, name in ('WZ', 'ZN', 'NB', 'BQ'):
            step([], None, base, source, name, False)
            self.assertFalse(base[name.lower()+'Pixel']['attempted'])
            self.assertEqual(base[name], base['J'])


if __name__ == '__main__':
    unittest.main()
