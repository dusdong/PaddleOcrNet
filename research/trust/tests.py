"""内存图案与人工网格。没有模型或外部输入。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trust.run import filter_image
from bands import transpose
from segments import abstain, recover, Unknown
from discrimination.tests import fragments, endpoint, strokes


def sample(level=0):
    rows = [bytearray([255]*450) for _ in range(380)]
    for i in range(5):
        for y in range(30, 350):
            rows[y][23+i*100:27+i*100] = bytes([level]*4)
        for y in range(28+i*80, 32+i*80):
            rows[y][23:427] = bytes([level]*404)
    return rows


def view():
    bounds = dict(minX=0, minY=0, maxX=450, maxY=380)
    return dict(width=450, height=380, status='ok',
                layout=dict(regions=[dict(type=5, rawLabel='table', bounds=bounds)]))


def symbols(count, varied=False):
    rows = sample()
    for i in range(count):
        r, c = divmod(i, 4)
        x, y = 70+c*100, 60+r*80
        w = 11 if not varied or i%2 else 17
        for j in range(17):
            rows[y+j][x:x+w] = bytes(w)
            if 1 < j < 15:
                rows[y+j][x+2:x+w-2] = b'\xff'*(w-4)
    return list(map(bytes, rows))


def screening():
    for extra in [dict(page='p'), dict(tokens=[]), dict(boxes=[])]:
        try:
            filter_image(symbols(4), dict(view(), **extra))
        except ValueError:
            continue
        raise AssertionError('不应允许身份或结构字段')
    assert not filter_image(symbols(4), dict(view(), status='no-table'))['auto']['accepted']
    for count in (4, 16):
        decision = filter_image(symbols(count), view())
        assert decision['auto']['accepted'], decision['auto']
        assert not decision['gate']['eligible']
    assert not filter_image(symbols(16, True), view())['auto']['accepted']


def grid(n):
    return dict(valid=True, adopted=False, boxes=[],
                cells=[[i, j, 1, 1] for i in range(4) for j in range(n)])


def refusal():
    pixels = list(map(bytes, sample()))
    assert not abstain(pixels, dict(valid=False))['reject']
    assert not abstain(pixels, grid(4))['reject']
    assert abstain(pixels, grid(3))['reject']
    # 旧投影可能漏轴。宁可放过这种多报一列的错表，也不以缺证拒答。
    assert not abstain(pixels, grid(5))['reject']
    for level in (0, 184):
        rows = sample(level)
        for row in rows[30:270]:
            row[123:127] = b'\xff'*4
        one = dict(grid(4), cells=[[i, j, 1, 2 if j == 0 and i != 3 else 1]
                                  for i in range(4) for j in range(4) if i == 3 or j != 1])
        assert not abstain(list(map(bytes, rows)), one)['reject']
    wrong = grid(4)
    wrong['cells'][:2] = [[0, 0, 1, 2]]
    assert abstain(pixels, wrong)['reject']
    blank = [bytes([255]*450)]*380
    assert not abstain(blank, grid(3))['reject']


def reject_fragments():
    # 原图缺轴，两端残片相向。无论哪个方向都没有独立闭合依据。
    for level in (0, 184):
        rows = sample(level)
        for row in rows[30:350]:
            row[123:127] = b'\xff'*4
        for row in rows[110:136]+rows[165:190]:
            row[123:127] = bytes([level]*4)
        for pix in (list(map(bytes, rows)), transpose(rows)):
            raw = dict(rect=[0, 0, len(pix[0]), len(pix)], boxes=[[40, 40, 70, 70]])
            try:
                recover(pix, raw, grid(3), {}, {})
            except Unknown:
                continue
            raise AssertionError('相向短断片不足以改判')


def short():
    # 原网格在第 1 列内部缺轴。仅部分行有分隔，另两行在交点放孤立笔画。
    for level in (0, 184):
        rows = sample(level)
        for y in range(30, 350):
            rows[y][123:127] = b'\xff'*4
        for y in range(108, 112):
            rows[y][27:223] = b'\xff'*196
        for y in range(190, 350):
            rows[y][123:127] = bytes([level]*4)
        for y in range(98, 122):
            rows[y][124:126] = bytes(2)
        for y in (103, 104, 115, 116):
            rows[y][115:135] = bytes(20)
        for y in range(103, 117):
            for x in (115, 133):
                rows[y][x:x+2] = bytes(2)
        axes = dict(vertical=[(0., x) for x in (25, 225, 325, 425)],
                    horizontal=[(0., y) for y in (30, 110, 190, 270, 350)])
        old = dict(grid(3), adopted=True)
        old['cells'][0][2] = 2
        old['cells'].pop(3)
        raw = dict(rect=[0, 0, 450, 380], boxes=[[40, 40, 80, 70]])
        record = {}
        result = recover(list(map(bytes, rows)), raw, old, axes, record)
        assert result['cells'][0] == [0, 0, 2, 2] and len(result['cells']) == 13
        assert record['verifiedRuns'] == [2, 3] and record['outsideUnchanged']
        assert len(record['contradiction']) == 2 and len(record['strokes']) == 1
        # 共同断口覆盖。所有原竖线同时断开，但段落和两侧交点仍在。
        dashed = list(map(bytearray, rows))
        for y in (215, 295):
            for line in dashed[y:y+14]:
                for x in (25, 125, 225, 325, 425):
                    line[x-2:x+2] = b'\xff'*4
        supported = recover(list(map(bytes, dashed)), raw, old, axes, {})
        assert supported == result
        for row in rows[210:253]:
            row[123:127] = b'\xff'*4
        try:
            recover(list(map(bytes, rows)), raw, old, axes, {})
        except Unknown:
            continue
        raise AssertionError('不得将相向断片按完整界线采纳')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('须启用断言')
    endpoint()
    strokes()
    fragments()
    refusal()
    reject_fragments()
    short()
    screening()
    print('字段隔离、重复与稀疏、跨点笔画、插列、横纵弱断片、正确与冲突网格通过')
