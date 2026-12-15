"""独立人工边界与退回测试。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from margin_grid.run import step
from geometry import Unknown, evaluate
from margin_grid.edges import distributed, margin
from margin_grid.marks import companion, near
from margin_grid.axes import bundle, estimate, refine
from periodic_grid.tests import board, letter


class Margins(unittest.TestCase):
    def test_screen(self):
        image = [bytes([255])*120 for _ in range(120)]
        pairs = [[[x, y], [x+11, y]] for x in (5, 41, 90) for y in (4, 32, 63, 94)]
        ev = dict(rect=[0, 0, 120, 120], pairs=pairs, pairedProfiles=12, pairedInk=220, ink=1200)
        def check(**fields):
            return distributed(image, dict(accepted=False, evidence=dict(ev, **fields)))
        self.assertTrue(check()['accepted'])
        for change in (dict(pairs=pairs[:7]), dict(pairedProfiles=8), dict(ink=1321),
                       dict(pairs=pairs[:4]*3), dict(pairs=pairs[::4]*4)):
            self.assertFalse(check(**change)['accepted'])
        self.assertFalse(distributed(image, dict(accepted=True, evidence=ev))['attempted'])
        self.assertFalse(distributed(image, dict(accepted=False, evidence={}))['attempted'])

    def test_pane(self):
        image = [bytearray([155])*120 for _ in range(120)]
        for i in (12, 44, 76, 104):
            for row in image:
                row[i-7:i-5] = bytes(2)
                row[i:i+2] = bytes([248])*2
            for y in (i-7, i-6, i, i+1):
                image[y][:] = bytes([0 if y < i else 248])*120
        pairs = [[[x, y], [x+10, y]] for x in (3, 43, 90) for y in (1, 32, 62, 94)]
        ev = dict(rect=[0, 0, 120, 120], pairs=pairs, pairedProfiles=12, pairedInk=200, ink=1120)
        result = distributed(image, dict(accepted=False, evidence=ev))
        self.assertTrue(result['pane']['attempted'])
        self.assertFalse(result['accepted'])

    def test_crop(self):
        base = dict(adopted=False)
        rect = [30, 22, 360, 316]
        log = {}
        margin(board(True), rect, base, log)
        self.assertEqual(log['gaps'], [-6, -6, -14, 4])
        self.assertEqual(log['originalCrop'], rect)
        self.assertEqual(len(log['cells']), 16)
        for invalid in ([30, 22, 360, 315], [37, 22, 350, 316], [30, 22, 360, 325]):
            self.assertRaises(Unknown, margin, board(True), invalid, base, {})
        for bad in ('端点', '外框', '独有缺口', '移相', '另一实轴'):
            self.assertRaises(Unknown, margin, board(True, bad), rect, base, {})
        self.assertRaises(Unknown, margin, board(False), rect, base, {})
        self.assertRaises(Unknown, margin, board(True), rect, dict(adopted=True), {})

    def test_false_stroke(self):
        original = dict(vertical=[[0, 2], [0, 46], [0, 105]], horizontal=[[0, 2], [0, 25]])
        for case in ('跨边', '触边', '直线', '无内笔', '无邻笔'):
            mark = dict(index=1, interval=0, axis=1, hits=[37, 38, 39])
            self.assertRaises(Unknown, near, letter(case), original, mark)
        mark = dict(index=1, interval=0, axis=1, hits=list(range(10, 42)))
        self.assertRaises(Unknown, near, letter('字迹'), original, mark)

    def test_side(self):
        part = dict(main=False, box=[30, 14, 38, 27], forks=1)
        mark = dict(parts=[dict(main=True, box=[5, 10, 20, 29]),
                           dict(main=False, neighbors=[12, 25]),
                           dict(main=True, box=[34, 10, 55, 29]), part])
        area = [(31, y) for y in range(14, 28)]
        companion(mark, [[], [], [], area], (0, 20))
        self.assertEqual(mark['side'], part['box'])
        for key, value in [('forks', 0), ('box', [20, 14, 29, 27]), ('box', [30, 5, 38, 27])]:
            mark['parts'][-1] = dict(part, **{key: value})
            self.assertRaises(Unknown, companion, mark, [[], [], [], area], (0, 20))

    def test_common_point(self):
        lines = [(.02+.0001*b, b) for b in (10, 60, 120, 185)]
        samples = [[(x, evaluate(line, x)) for x in range(60 if i == 1 else 240)]
                   for i, line in enumerate(lines)]
        for a, b in zip(lines, bundle(samples)):
            for x in (0, 240):
                self.assertAlmostEqual(evaluate(a, x), evaluate(b, x), places=8)
        self.assertRaises(Unknown, bundle, [samples[0]]*4)
        self.assertRaises(Unknown, refine, board(False),
                          dict(adopted=True, vertical=[(0, i) for i in range(5)], horizontal=[]), {})

    def test_holdout(self):
        data = [[(x, b-2, b+2, .5, .5, b) for x in range(50)] for b in (10, 40, 70, 100)]
        log = dict(radius=2)
        self.assertEqual(estimate(data, [(0, i+.2) for i in (10, 40, 70, 100)], 0, 0, log),
                         [(0, i) for i in (10, 40, 70, 100)])
        self.assertEqual(log['after'], 0)
        self.assertGreater(log['before'], 0)
        self.assertRaises(Unknown, estimate, data, [(0, i) for i in (10, 40, 70, 100)], 0, 0, log)

    def test_inherit(self):
        x = dict(fitted=dict(cells=[], adopted=False, valid=False, boxes=[]),
                 evidence=dict(fitted=dict(adopted=False)), dashedPixel=dict(reason='外框越出本次表区'))
        step(board(True), [30, 22, 360, 309], x, 'fitted', 'margin')
        self.assertFalse(x['marginPixel']['accepted'])
        self.assertIn('线宽', x['marginPixel']['reason'])
        self.assertEqual(x['margin'], x['fitted'])
        self.assertIsNone(x['marginPixel']['rect'])


if __name__ == '__main__':
    unittest.main()
