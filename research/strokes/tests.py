"""手工灰度控制，不读模型、页面或设计答案。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from strokes.run import Unknown, refine, restore
from grid_evidence.tests import divider, refuses, synchronization
from mesh import parallel


def sample(level=0, ink='fork', gap='none', dual=False):
    data = divider(level, [])
    dark, white = bytes([level])*4, b'\xff'*4
    for row in data[110:190]:
        row[323:327] = white
    if dual:
        for row in data[270:350]:
            row[123:127] = dark
    if ink in ('fork', 'touch', 'single'):
        for row in data[130:170]:
            row[323:327] = bytes(4)
        if ink != 'single':
            for row in data[136:164]:
                row[313:316] = row[334:337] = bytes(3)
            for row in data[136:139]+data[161:164]:
                row[313:337] = bytes(24)
        if ink == 'touch':
            for row in data[110:130]:
                row[323:327] = dark
    elif ink == 'true':
        for row in data[110:190]:
            row[323:327] = dark
    if gap != 'none':
        for i, row in enumerate(data[142:158]):
            points = [25, 125, 225]
            if gap == 'alone':
                points = [125]
            if gap == 'alternate':
                points.remove(25 if i < 8 else 225)
            if gap == 'all':
                points += [325, 425]
            for x in points:
                row[x-2:x+2] = white
    return list(map(bytes, data))


def control():
    pixels = sample(ink='true', gap='near')
    refuses(restore, pixels, {}, None, False)
    proof = {}
    assert restore(pixels, proof, None, True) == [25, 30, 400, 320]
    assert proof['gaps'][0]['axes'] == [25, 125, 225]
    assert proof['gaps'][0]['interval'] == [142, 158]
    assert proof['gaps'][0]['far'] == [325, 425]
    for gap in ('alone', 'alternate', 'all'):
        refuses(restore, sample(ink='true', gap=gap), {}, None, True)
    for level in (0, 179):
        pixels = sample(level)
        snap = list(pixels)
        log = {}
        restore(pixels, log, None, False)
        assert pixels == snap and log['branches'][0]['x'] == 325
        assert [1, 2, 1, 2] in log['cells'] and [1, 0, 1, 1] in log['cells']
        assert len(log['cells']) == 12
        for ink in ('true', 'touch', 'single'):
            refuses(restore, sample(level, ink), {}, None, False)
        refuses(restore, pixels, {}, [100, 30, 350, 320], False)
        # 两条贯通线同证，拒绝单选。
        tied = list(map(bytearray, pixels))
        for row in tied[110:190]:
            row[170:174] = bytes(4)
        tied = list(map(bytes, tied))
        refuses(refine, tied, *parallel(tied), {}, False)
        double = sample(level, dual=True)
        proven = {}
        restore(double, proven, None, False)
        assert len(proven['cells']) == 13 and [3, 0, 1, 1] in proven['cells']
    # 最右新增一列，确保分支占用一条远轴后仍有两条远轴贯通。
    for level in (0, 179):
        joined = []
        for y, row in enumerate(sample(level, gap='near')):
            if any(p-2 <= y < p+2 for p in (30, 110, 190, 270, 350)):
                tail = bytes([level])*100
            else:
                tail = b'\xff'*96 + bytes([level if 30 <= y < 350 else 255])*4
            joined.append(row[:427]+tail+b'\xff'*23)
        refuses(restore, joined, {}, None, False)
        proof = {}
        restore(joined, proof, None, True)
        assert proof['gaps'][0]['far'] == [425, 525] and proof['branches']
        assert [1, 2, 1, 2] in proof['cells'] and len(proof['cells']) == 16
    synchronization()


def contact():
    unexpected = []
    for level in (0, 179):
        for repair in (False, True):
            pixels = sample(level, 'true', 'near') if repair else sample(level)
            restore(pixels, {}, None, repair)
            for ends in ((110,), (190,), (110, 190)):
                for mode in ('vertical', 'horizontal', 'left', 'right'):
                    rows = list(map(bytearray, pixels))
                    for y in ends:
                        if mode == 'vertical':
                            start = y+2 if y == 110 else y-4
                            for row in rows[start:start+2]:
                                row[123:127] = bytes([255])*4
                        else:
                            for row in rows[y-2:y+2]:
                                if mode != 'right':
                                    row[121:123] = bytes([255])*2
                                if mode != 'left':
                                    row[127:129] = bytes([255])*2
                    assert all(len(row) == len(pixels[0]) for row in rows)
                    try:
                        restore(list(map(bytes, rows)), {}, None, repair)
                    except Unknown:
                        accepted = False
                    else:
                        accepted = True
                    if accepted != (mode in ('left', 'right')):
                        unexpected.append((level, repair, ends, mode, accepted))
    assert not unexpected, unexpected


if __name__ == '__main__':
    contact()
    control()
    print('跨轴分支、真实边、双段、端点、孤线、表区、同证和共同断口控制通过')
