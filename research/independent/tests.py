"""纯数值控制，无模型、无新样本依赖。"""
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from independent.run import old, predict, stress
from recovery.tests import sample, recovered, short_gap
from closure import glyph, verify, transpose
from estimate import midpoint, perspective
from geometry import Unknown
from baseline import cross


def rejected(function, *args):
    try:
        function(*args)
    except Unknown as exc:
        return str(exc)
    raise AssertionError('应当保留原判')


def sparse():
    pixels, rect, boxes = sample(180)
    raw = dict(rect=rect, boxes=boxes[:1])
    _, prior = recovered(pixels, rect, raw['boxes'])
    trial = {}
    verify(pixels, raw, prior, False, trial)
    assert trial['adopted'] and trial['distinct'] == 1 and len(trial['cells']) == 9
    for other in ([], boxes, boxes[:1]*4, [[0, 0, 1, 1]]):
        rejected(verify, pixels, dict(raw, boxes=other), prior, False, {})
    rejected(verify, sample(180, ink=False)[0], raw, prior, False, {})
    # 连续线穿过各行列，但所有交点都留空，不能只看外推延长线。
    fake = list(map(bytearray, pixels))
    for y in (30, 110, 190, 270):
        for x in (30, 130, 230, 330):
            for row in fake[y-4:y+4]:
                row[x-4:x+4] = b'\xff'*8
    assert '交点' in rejected(verify, list(map(bytes, fake)), raw, prior, False, {})


def strokes():
    for level in (0, 184):
        rows = [bytearray([255]*80) for _ in range(100)]
        for i in range(38, 58):
            rows[i][39:42] = bytes([level]*3)
        axis = (0., 40.)
        rejected(glyph, rows, axis, 5, 95, {})
        for i in range(38, 58):
            rows[i][47:49] = bytes([level]*2)
        for i in (38, 39, 56, 57):
            rows[i][35:49] = bytes([level]*14)
        assert glyph(rows, axis, 5, 95, {})
        for i in list(range(6, 17))+list(range(84, 94)):
            rows[i][39:42] = bytes([level]*3)
        rejected(glyph, rows, axis, 5, 95, {})
    short_gap()


def opposing():
    # 实际运行恢复链。原 R 若以残迹拒绝，H、J 都不得把两侧断片视为字形。
    for level in (0, 184):
        pix, rect, boxes = sample(level)
        data = list(map(bytearray, pix))
        for row in data[30:270]:
            row[128:132] = b'\xff'*4
        for row in data[110:130]+data[170:190]:
            row[128:132] = bytes([level]*4)
        for rows, window, local in [(data, rect, boxes),
                                    (transpose(data), [10, 10, 280, 340],
                                     [[b, a, d, c] for a, b, c, d in boxes])]:
            _, prior = recovered(rows, window, local)
            assert not prior['adopted'] and 'broken' in prior
            for allow in (False, True):
                rejected(verify, rows, dict(rect=window, boxes=local), prior, allow, {})


def controls():
    pix, _, _ = sample(180)
    assert stress(pix)['accepted'] and not stress(sample(180, ink=False)[0])['accepted']
    for auto in [dict(status='no-table', layout=dict(regions=[])),
                 dict(status='no-table', layout=dict(regions=[dict(type=7, rawLabel='image',
                      bounds=dict(minX=0, minY=0, maxX=360, maxY=300))]))]:
        empty = predict(pix, auto, None)
        assert empty['gate'] == old.gate(pix, auto)
        assert empty['stress'] == stress(pix)
        for arm in 'RHJST':
            assert not any(empty[arm][k] for k in ('valid', 'cells', 'adopted', 'boxes'))
    assert midpoint(bytes([255]*8+[0]*4+[255]*8), 10) == 10
    assert midpoint(bytes([255]*20), 10) is None
    geo = dict(vertical=[(.1, 2)], horizontal=[(0., 1), (0., 5)])
    back, reason = perspective(pix, geo)
    assert '沿用 J' in reason and back['vertical'] == geo['vertical']
    x, y = map(Fraction, cross((.1, 2.), (.2, 6.)))
    assert x == Fraction(.1)*y+2 and y == Fraction(.2)*x+6


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('请启用断言')
    controls()
    strokes()
    sparse()
    opposing()
    print('缺测与全幅、精确交点、灰度回退、字形、双向短断片、稀疏与断开交点控制通过')
