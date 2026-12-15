"""人工数值控制。仅在内存中构造图样，不读取模型或样本。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from discrimination.run import screen, compare
from recovery.tests import sample, recovered, short_gap
from bands import transpose
from gridcheck import crossing, rebuild, outside, Unknown


def graphics(varied, bars, thickness=2):
    # 尺寸相近、墨迹分散。区分实心柱图与多层笔画，不尝试认字。
    data = list(map(bytearray, sample(180, ink=False)[0]))
    for r in range(3):
        for c in range(3):
            x, y = 60+100*c, 62+80*r
            n = 3+(c if varied else 0)
            for i in range(12 if bars else 16):
                for k in range(n):
                    a = x+k*6
                    data[y+i][a:a+thickness] = bytes(thickness)
                if not bars and i in (2, 3, 11, 12):
                    data[y+i][x:x+n*6] = bytes(n*6)
    return list(map(bytes, data))


def filters():
    image = dict(type=7, rawLabel='image', bounds=dict(minX=0, minY=0, maxX=360, maxY=300))
    auto = dict(status='no-table', layout=dict(regions=[image]))
    pix = graphics(True, False)
    result = screen(pix, auto)
    assert result['gate']['accepted'] and result['filter']['accepted']
    assert result['stressFilter'] == result['filter']
    missing = compare(pix, auto, None)
    assert missing['gate'] == result['gate']
    assert not missing['K']['valid'] and not missing['K']['boxes']
    for regions in ([], [image, image], [image, dict(type=5)]):
        other = screen(pix, dict(auto, layout=dict(regions=regions)))
        assert not other['gate']['accepted'] and not other['filter']['accepted']
        assert other['stressFilter']['accepted']
    for other in (sample(180)[0], graphics(False, False), graphics(True, True), graphics(True, True, 3)):
        result = screen(other, auto)
        assert result['gate']['accepted'] and not result['filter']['accepted']


def strokes():
    # 跨交点的实心十字、连续真线或触边部件不能当成孤立字形。
    for level in (0, 184):
        rows = [bytearray([255]*80) for _ in range(80)]
        for y in range(29, 51):
            rows[y][39:41] = bytes([level]*2)
        for y in (33, 34, 43, 44):
            rows[y][30:50] = bytes([level]*20)
        assert not crossing(rows, 40, 40, 24)
        for y in range(33, 45):
            for x in (30, 48):
                rows[y][x:x+2] = bytes([level]*2)
        assert crossing(rows, 40, 40, 24)
        for y in range(8, 30):
            rows[y][39:41] = bytes([level]*2)
        assert not crossing(rows, 40, 40, 24)
        assert not crossing(transpose(rows), 40, 40, 24)


def endpoint():
    # 左上 2×2 合并。小字形同时穿过横纵两条虚拟轴。
    for level in (0, 184):
        pix, rect, boxes = sample(level)
        rows = list(map(bytearray, pix))
        for y in range(32, 188):
            rows[y][128:132] = b'\xff'*4
        for y in range(108, 112):
            rows[y][32:228] = b'\xff'*196
        for y in range(98, 122):
            rows[y][129:131] = bytes(2)
        for y in (102, 103, 114, 115):
            rows[y][120:140] = bytes(20)
        for y in range(102, 116):
            for x in (120, 138):
                rows[y][x:x+2] = bytes(2)
        # 短笔画已由旧链正确采纳，不算重审收益。加长到端点连续命中后再测 K。
        original, intact = recovered(rows, rect, boxes)
        if level == 0:
            assert intact['adopted'] and original['cells'][0] == [0, 0, 2, 2]
        else:
            # 弱横轴未投出，不能把未知当成成功。
            assert not intact['adopted'] and len(intact['horizontal']) == 3
        for y in range(94, 126):
            rows[y][129:131] = bytes(2)
        _, prior = recovered(rows, rect, boxes)
        assert not prior['adopted']
        record = {}
        if level:
            try:
                rebuild(rows, dict(rect=rect, boxes=boxes), prior, False, record)
            except Unknown as exc:
                assert '孤立笔画' in str(exc)
                continue
            raise AssertionError('缺轴不能猜合并格')
        grid = rebuild(rows, dict(rect=rect, boxes=boxes), prior, False, record)
        assert grid['cells'][0] == [0, 0, 2, 2] and len(grid['cells']) == 6
        assert len(record['strokes']) == 1


def columns():
    before = [[0, 0, 1, 1], [0, 1, 1, 1], [0, 2, 1, 2]]
    after = [[0, c, 1, 1] for c in range(3)]+[[0, 3, 1, 2]]
    assert outside(before, 2, 0) == outside(after, 2, 1)
    after[-1:] = [[0, 3, 1, 1], [0, 4, 1, 1]]
    assert outside(before, 2, 0) != outside(after, 2, 1)


def fragments():
    short_gap()
    for level in (0, 184):
        pix, rect, boxes = sample(level)
        for broken in (False, True):
            data = list(map(bytearray, pix))
            for row in data[30:270]:
                row[128:132] = b'\xff'*4
            for row in data[110:190]:
                row[128:132] = bytes([level]*4)
            if broken:
                for row in data[130:170]:
                    row[128:132] = b'\xff'*4
            for rows, window, local in [(data, rect, boxes),
                                        (transpose(data), [10, 10, 280, 340],
                                         [[b, a, d, c] for a, b, c, d in boxes])]:
                _, prior = recovered(rows, window, local)
                if broken:
                    assert 'broken' in prior
                try:
                    rebuild(rows, dict(rect=window, boxes=local), prior, prior['adopted'], {})
                except Unknown:
                    continue
                raise AssertionError('短分隔或相向断片不应被改写')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('须启用断言')
    columns()
    strokes()
    fragments()
    filters()
    endpoint()
    print('自动路径、空输入、门控子集、假网格和柱图、缺结构、跨点笔画、横纵真短线与弱断片均通过')
