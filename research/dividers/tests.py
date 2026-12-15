"""人工灰度图与独立预期，不运行模型。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dividers.run import filter_image, organized, verify, Unknown
from trust.tests import grid, view, symbols, sample
from geometry import cross, evaluate


def expect_unknown(*args):
    try:
        verify(*args, {})
    except Unknown:
        return
    raise AssertionError('缺证不得插列')


def local():
    before = dict(grid(3), adopted=True)
    before['cells'][0][2] = 2
    before['cells'].pop(3)
    geo = dict(vertical=[(0., x) for x in (25, 225, 325, 425)],
               horizontal=[(0., y) for y in (30, 110, 190, 270, 350)])
    raw = dict(status='ok', rect=[0, 0, 450, 380], boxes=[[40, 40, 80, 70]])
    for level in (0, 185):
        rows = sample(level)
        for y in range(30, 350):
            rows[y][123:127] = b'\xff'*4
        for y in range(108, 112):
            rows[y][27:223] = b'\xff'*196
        # 交点上孤立、有分支的字形，不能当作与短线相连。
        for y in range(98, 122):
            rows[y][124:126] = bytes(2)
        for y in (103, 104, 115, 116):
            rows[y][115:135] = bytes(20)
        for y in range(103, 117):
            for x in (115, 133):
                rows[y][x:x+2] = bytes(2)
        args = raw, before, geo, False
        expect_unknown(list(map(bytes, rows)), *args)
        for y in range(190, 270):
            rows[y][123:127] = bytes([level]*4)
        log = {}
        pixels = list(map(bytes, rows))
        result = verify(pixels, *args, log)
        assert result['cells'][0] == [0, 0, 2, 2] and len(result['cells']) == 12
        assert log['strokes'] and log['contradiction'][0]['row'] == 2
        expect_unknown(pixels, raw, grid(3), geo, False)
        expect_unknown(pixels, raw, before, geo, True)
        expect_unknown(pixels, dict(raw, status='no-table'), before, geo, False)
        for y in range(270, 350):
            rows[y][123:127] = bytes([level]*4)
        expect_unknown(list(map(bytes, rows)), *args)
        for y in range(270, 350):
            rows[y][123:127] = b'\xff'*4
        for y in range(217, 241):
            rows[y][123:127] = b'\xff'*4
        expect_unknown(list(map(bytes, rows)), *args)
        for y in range(217, 241):
            for x in (25, 225, 325, 425):
                rows[y][x-2:x+2] = b'\xff'*4
        assert verify(list(map(bytes, rows)), *args, {}) == result


def projection():
    # 人工汇聚的两组轴，各画四像素宽。隐藏中间的一段。
    vs = [(.04-.00018*b, b) for b in (25, 125, 225, 325, 425)]
    hs = [(-.02+.00015*b, b) for b in (30, 110, 190, 270, 350)]
    rows = [bytearray([255]*450) for _ in range(380)]
    for i, v in enumerate(vs):
        low, high = (1, 2) if i == 1 else (0, 4)
        for y in range(round(cross(v, hs[low])[1]), round(cross(v, hs[high])[1])):
            x = round(evaluate(v, y+.5))
            rows[y][x-2:x+2] = bytes(4)
    for h in hs:
        for x in range(round(cross(vs[0], h)[0]), round(cross(vs[-1], h)[0])):
            y = round(evaluate(h, x+.5))
            for j in range(y-2, y+2):
                rows[j][x] = 0
    pixels = list(map(bytes, rows))
    geo = dict(vertical=vs[:1]+vs[2:], horizontal=hs)
    raw = dict(status='ok', rect=[0, 0, 450, 380], boxes=[[40, 40, 80, 70]])
    before = dict(grid(3), adopted=True)
    expect_unknown(pixels, raw, before, geo, False)
    log = {}
    result = verify(pixels, raw, before, geo, True, log)
    assert result['cells'][0] == [0, 0, 1, 2] and len(result['cells']) == 13
    assert log['maxError'] < 1 and log['contradiction'][0]['row'] == 1
    expect_unknown(pixels, raw, before, dict(geo, horizontal=hs[::-1]), True)
    expect_unknown(pixels, raw, before, dict(vertical=vs, horizontal=hs), True)


def content():
    for count in (4, 16):
        proof = organized(symbols(count), view())
        assert proof['accepted'] and proof['evidence']['rect'] == [0, 0, 450, 380]
        assert proof['evidence']['joined'] == 0
    assert not organized(symbols(4), dict(view(), status='no-table'))['accepted']
    invalid = [dict(arm='A'), dict(tokens=[]), dict(gate=True)]
    for extra in invalid:
        try:
            filter_image(symbols(4), dict(view(), **extra))
        except ValueError:
            continue
        raise AssertionError('不得读取其他决定或结构')
    nested = list(map(bytearray, symbols(16)))
    for y in range(65, 70):
        nested[y][74:77] = bytes(3)
    proof = organized(list(map(bytes, nested)), view())
    assert proof['accepted'] and proof['evidence']['joined'] == 0
    # 孤立标注集中一行，缺少跨行对应。
    rows = sample()
    for i in range(12):
        x = 45+i*30
        for y in range(50, 66):
            rows[y][x:x+6] = bytes(6)
    assert not organized(list(map(bytes, rows)), view())['accepted']


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('须启用断言')
    local()
    projection()
    content()
    print('短线、弱线、共同缺口、断片、跨点笔画、双段、透视与筛查控制通过')
