"""人工图只控制可见像素，复用上轮真实闭合方法，不调用模型。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from borders.run import chart, filter_image, step
from geometry import cross, evaluate
from grid_evidence.tests import divider
from recheck.tests import replay
from trust.tests import sample, view, grid


def projected(conflict=False):
    vs = [(.04-.00018*b, b) for b in (25, 125, 225, 325, 425)]
    hs = [(-.02+.00015*b, b) for b in (30, 110, 190, 270, 350)]
    rows = [bytearray([255]*450) for _ in range(380)]
    for i, v in enumerate(vs):
        low, high = (1, 2) if i == 1 or conflict and i == 3 else (0, 4)
        for y in range(round(cross(v, hs[low])[1]), round(cross(v, hs[high])[1])):
            x = round(evaluate(v, y+.5))
            rows[y][x-2:x+2] = bytes(4)
    for h in hs:
        for x in range(round(cross(vs[0], h)[0]), round(cross(vs[-1], h)[0])):
            y = round(evaluate(h, x+.5))
            for j in range(y-2, y+2):
                rows[j][x] = 0
    return rows


def borders():
    crop = [34, 36, 384, 306]
    inside = [r[34:418] for r in projected()[36:342]]
    for case in ('完整', '真截断', '缺角', '孤线', '竞争闭合'):
        rows = projected(case == '竞争闭合')
        if case == '真截断':
            for row in rows:
                row[:34] = bytes([255])*34
        if case == '缺角':
            for row in rows[:36]:
                row[:34] = bytes([255])*34
        if case == '孤线':
            for row in rows[80:83]:
                row[:34] = bytes([255])*34
        if case != '竞争闭合':
            assert [r[34:418] for r in rows[36:342]] == inside
        result = replay(rows, 'V', False, crop)
        assert not result['V']['adopted']
        step(list(map(bytes, rows)), crop, result, 'region', 'V', 'E')
        print(case, result['vPixel']['reason'], result['ePixel'])
        assert result['ePixel']['accepted'] == (case == '完整')
        if case == '完整':
            assert len(result['E']['cells']) == 13
            assert len(result['evidence']['E']['turns']) == 4
        else:
            assert result['V'] == result['E']


def tracks():
    for level in (0, 179):
        for case in ('孤立十', '双段', '同证', '触字', '不可逆', '孤竖', '断端'):
            rows = divider(level, range(128, 172))
            if case != '孤竖':
                for row in rows[149:152]:
                    row[162:182] = bytes(20)
            if case == '同证':
                for row in rows[110:190]:
                    row[170:174] = bytes(4)
            if case == '触字':
                for row in rows[110:128]:
                    row[170:174] = bytes(4)
            if case == '双段':
                for row in rows[270:350]:
                    row[123:127] = bytes([level])*4
            if case == '断端':
                for row in rows[112:114]:
                    row[123:127] = bytes([255])*4
            result = replay(rows, 'J')
            assert not result['jPixel']['accepted']
            if case == '不可逆':
                result['evidence']['Y']['cells'] = grid(4)['cells']
            step(list(map(bytes, rows)), None, result, 'absent', 'Y', 'T')
            print(case, level, result['tPixel'])
            assert result['tPixel']['accepted'] == (case in ('孤立十', '双段'))
            if result['tPixel']['accepted']:
                assert result['evidence']['T']['collapsed'] == grid(3)['cells']
                assert len(result['T']['cells']) == (14 if case == '双段' else 13)
            else:
                assert result['T'] == result['Y']


def controls():
    for plot in (False, True):
        rows = sample()
        for y in range(45, 335):
            if plot:
                x = (y-45)//4+40
                rows[y][x:x+4] = bytes(4)
            elif y % 80 in range(60, 76):
                rows[y][75:78] = bytes(3)
        rows = list(map(bytes, rows))
        region = dict(rect=[15, 15, 425, 350])
        decision = chart(rows, region, dict(accepted=True))
        print('给定区域', '折线' if plot else '重复竖字', decision)
        assert decision['accepted'] != plot
        assert not chart(rows, region, dict(accepted=False))['accepted']
        assert not filter_image(rows, view())['chart']['accepted']
    # 柱图没有斜迹，记录方法盲区，不能按全幅模拟推算实际误报。
    bars = sample()
    for i in range(4):
        for row in bars[70+50*i:350]:
            row[56+100*i:80+100*i] = bytes(24)
    bar_result = chart(list(map(bytes, bars)), region, dict(accepted=True))
    print('给定区域柱图漏筛', bar_result)
    assert bar_result['accepted']
    try:
        filter_image(rows, dict(view(), tokens=[]))
    except ValueError:
        return
    raise AssertionError('筛查读取结构')


if __name__ == '__main__':
    borders()
    tracks()
    controls()
