"""纯数值原图正反控制，不读取样本、模型或答案。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recheck.run import coverage, step, old
from geometry import cross, evaluate, Unknown
from reversible import undo
from trust.tests import grid, view
from grid_evidence.tests import divider


def replay(pixels, name, fixed=True, bounds=None):
    geo = dict(adopted=fixed, vertical=[(0., x) for x in (25, 225, 325, 425)],
               horizontal=[(0., y) for y in (30, 110, 190, 270, 350)], cells=grid(3)['cells'])
    result = dict(Y=old.export(grid(3), geo, '初始'), evidence=dict(Y=geo))
    data = list(map(bytes, pixels))
    step(data, bounds or [0, 0, 450, 380], result, 'region', 'Y', name)
    if not result[name.lower()+'Pixel']['accepted']:
        assert result['Y'] == result[name]
        if fixed:
            assert result['evidence'][name]['vertical'] == geo['vertical']
    return result


def flat():
    for level in (0, 179):
        rows = divider(level, [])
        result = replay(rows, 'J')
        assert result['jPixel']['accepted'] and len(result['J']['cells']) == 13
        assert result['evidence']['J']['collapsed'] == grid(3)['cells']
        assert not replay(rows, 'J', False)['jPixel']['attempted']
        assert not replay(rows, 'J', bounds=[150, 20, 300, 350])['jPixel']['accepted']
        assert not replay(rows, 'V')['vPixel']['accepted']
        for row in rows[270:350]:
            row[123:127] = bytes([level])*4
        both = replay(rows, 'J')
        assert len(both['J']['cells']) == 14 and len(both['evidence']['J']['contacts']) == 4
        for y in (112, 113):
            rows[y][123:127] = bytes([255])*4
        assert not replay(rows, 'J')['jPixel']['accepted']
        assert not replay(divider(level, range(110, 190)), 'J')['jPixel']['accepted']
        try:
            undo(result['J']['cells'], 1, grid(4)['cells'], [1], {})
        except Unknown:
            pass
        else:
            raise AssertionError('不能复原的插列必须拒绝')


def arms():
    for level in (0, 179):
        rows = divider(level, [])
        for row in rows[110:190]:
            row[323:327] = bytes([255])*4
        for row in rows[130:170]:
            row[323:327] = bytes(4)
        assert not replay(rows, 'H', False)['hPixel']['accepted']
        for row in rows[149:152]:
            row[313:337] = bytes(24)
        solved = replay(rows, 'H', False)
        assert solved['hPixel']['accepted'] and [1, 2, 1, 2] in solved['H']['cells']
        assert solved['evidence']['H']['arms'][0]['runs'] == 0
        for row in rows[110:130]:
            row[323:327] = bytes(4)
        assert not replay(rows, 'H', False)['hPixel']['accepted']
        for row in rows[170:190]:
            row[323:327] = bytes(4)
        assert not replay(rows, 'H', False)['hPixel']['accepted']


def perspective():
    # 两组收敛方向不同。测试只传像素，不把生成轴传给 V。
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
    result = replay(rows, 'V', False)
    assert result['vPixel']['accepted'] and len(result['V']['cells']) == 13
    assert result['evidence']['V']['maxError'] < 1
    x, y = (round(p) for p in cross(vs[1], hs[1]))
    for row in rows[y+2:y+5]:
        row[x-3:x+3] = bytes([255])*6
    assert not replay(rows, 'V', False)['vPixel']['accepted']


if __name__ == '__main__':
    flat()
    arms()
    perspective()
    no_table = dict(status='no-table', layout=dict(regions=[]))
    decision = dict(gate=dict(accepted=False), Y=dict(adopted=False))
    assert coverage([], no_table, None, decision)[0] == 'none'
    decision['Y']['adopted'] = True
    assert coverage([], no_table, None, decision)[0] == 'absent'
    multi = view()
    multi['layout']['regions'] *= 2
    assert coverage([], multi, None, decision)[0] == 'none'
    print('资格、插列、真实接触、双段、歧义、回退、横臂和非平行回投通过')
