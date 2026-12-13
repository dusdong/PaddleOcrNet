"""只用人工画布和手工预期，零模型调用。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grid_evidence.run import filter_image, inspect_region, opportunity, predict
from mesh import interrupted, select, restore, Unknown
from trust.tests import sample, symbols, view, grid


def refuses(function, *args):
    try:
        function(*args)
    except Unknown:
        return
    raise AssertionError('缺证却更改原判')


def divider(level, rival):
    rows = sample(level)
    for i in range(30, 350):
        if not 110 <= i < 190:
            rows[i][123:127] = b'\xff'*4
    for y in rival:
        rows[y][170:174] = bytes(4)
    return rows


def competition():
    vs = [(0., x) for x in (25, 225, 325, 425)]
    hs = [(0., y) for y in (30, 110, 190, 270, 350)]
    prior = grid(3)['cells']
    for level in (0, 179):
        rows = divider(level, range(128, 172))
        log = {}
        select(list(map(bytes, rows)), vs, hs, log, prior)
        assert log['trials'][log['selected']]['x'] == 125 and len(log['trials']) == 2
        assert len(log['cells']) == 13 and log['outsideUnchanged']
        assert log['contradiction'][0]['original'] == [1, 0, 1, 1]
        assert log['cells'][0] == [0, 0, 1, 2]
        # 竞争线同样贯通，不能凭顺序选。
        both = divider(level, range(110, 190))
        refuses(select, list(map(bytes, both)), vs, hs, {}, prior)
        # 两端有残片但缺口并不同步。
        for y in range(137, 163):
            rows[y][123:127] = b'\xff'*4
        refuses(select, list(map(bytes, rows)), vs, hs, {}, prior)
        # 双段保留旧分支。
        rows = divider(level, range(128, 172))
        for y in range(190, 270):
            rows[y][123:127] = bytes([level]*4)
        refuses(select, list(map(bytes, rows)), vs, hs, {}, prior)


def pixel():
    unavailable = dict(status='no-table', layout=dict(regions=[]))
    gate = dict(accepted=False)
    assert opportunity(unavailable, gate, False, False) == 'absent'
    assert opportunity(unavailable, dict(accepted=True), False, False) == 'none'
    assert opportunity(unavailable, dict(accepted=True), True, False) == 'region'
    assert opportunity(view(), gate, False, False) == 'region'
    assert opportunity(view(), gate, False, True) == 'none'
    multi = view()
    multi['layout']['regions'] *= 2
    assert opportunity(multi, gate, False, False) == 'none'
    assert not inspect_region(sample(), multi)['accepted']
    rows = divider(0, [])
    refuses(restore, list(map(bytes, rows)), {})
    for row in rows[140:157]:
        for x in (25, 125, 225, 325, 425):
            row[x-2:x+2] = b'\xff'*4
    for y in (30, 110, 190, 270, 350):
        for row in rows[y-2:y+2]:
            row[280:293] = b'\xff'*13
    result = predict(list(map(bytes, rows)), unavailable, None)
    assert not result['D']['valid'] and result['pixel']['accepted'], result['pixel']
    assert result['pixel']['rect'] == [25, 30, 400, 320]
    assert len(result['G']['cells']) == len(result['G']['boxes']) == 13
    # 同一网格若是装饰图而非真表，按相同像素也会误报。
    region = {}
    assert restore(list(map(bytes, rows)), region, [10, 10, 430, 360]) == [25, 30, 400, 320]
    refuses(restore, list(map(bytes, rows)), {}, [120, 10, 320, 360])
    # 规则断线但无短界并不足以恢复。
    for row in rows[110:190]:
        row[123:127] = b'\xff'*4
    refuses(restore, list(map(bytes, rows)), {})



def synchronization():
    # 首行合并后只有两条外轴，左轴独断，右轴一直有墨。
    rows = [bytearray([255]*450) for _ in range(380)]
    for y in (30, 110, 174, 270, 350):
        for row in rows[y-2:y+2]:
            row[23:427] = bytes(404)
            row[280:289] = bytes([255]*9)
    for y in range(30, 350):
        for x in (25, 125, 225, 325, 425):
            if ((x in (225, 325) and y < 110) or (x == 125 and not 110 <= y < 174)
                    or (x == 25 and 64 <= y < 70)):
                continue
            rows[y][x-2:x+2] = bytes(4)
    unavailable = dict(status='no-table', layout=dict(regions=[]))
    result = predict(list(map(bytes, rows)), unavailable, None)
    assert result['pixel']['attempted'] and not result['pixel']['accepted'], result['pixel']
    assert not result['evidence']['G']['verticalGaps']
    # 补成真正的同步中断，同一张画布应恢复。
    for row in rows[64:70]:
        row[423:427] = bytes([255]*4)
    result = predict(list(map(bytes, rows)), unavailable, None)
    assert result['pixel']['accepted'] and result['G']['cells'][0] == [0, 0, 1, 4]
    assert result['evidence']['G']['verticalGaps'] == [[64, 70]]

    def gaps(sequence):
        scans = [bytearray([255]*100) for _ in range(len(sequence)+8)]
        for row, visible in zip(scans[4:], sequence):
            for x in visible:
                row[x-2:x+2] = bytes(4)
        return interrupted(scans, [(0., x) for x in (20, 50, 80)],
                           [(0., 0), (0., len(scans))])

    outer = (20, 80)
    assert not gaps([outer, (20,), (20,), (80,), (80,), outer])
    assert not gaps([outer, (), (), (), (), (20, 50)])
    assert not gaps([outer, (), (), (), outer])
    assert gaps([outer, (), (), (), (), outer]) == [[5, 9]]


def classification():
    for field in ('tokens', 'gate', 'page', 'screen'):
        try:
            filter_image(symbols(4), dict(view(), **{field: []}))
        except ValueError:
            continue
        raise AssertionError('筛查接受额外字段')
    for count in (4, 16):
        # 同一幅图也可以解释成相同装饰块。无法区分时会误放。
        assert inspect_region(symbols(count), view())['accepted']
    rows = list(map(bytearray, symbols(16)))
    for y in range(5, 21):
        rows[y][205:216] = bytes(11)
    evidence = inspect_region(list(map(bytes, rows)), view())['evidence']
    assert evidence['singleWithHeading']
    # 在独立墨框内添横画构成重复的“日”，保留单字。
    glyphs = list(map(bytearray, symbols(16)))
    for y in range(68, 380, 80):
        for x in range(70, 450, 100):
            glyphs[y][x:x+11] = bytes(11)
    assert inspect_region(list(map(bytes, glyphs)), view())['accepted']
    # 两套宽度交错的规则空框。即使添加少量文字状标注也不放行。
    tiles = list(map(bytearray, symbols(16, True)))
    for y in range(5, 19):
        for x in (50, 56, 62):
            tiles[y][x:x+3] = bytes(3)
    assert not inspect_region(list(map(bytes, tiles)), view())['accepted']
    assert not inspect_region(symbols(16, True), view())['accepted']
    assert not inspect_region(symbols(16), dict(view(), status='no-table'))['accepted']


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('须启用断言')
    competition()
    pixel()
    synchronization()
    classification()
    print('单段消歧、断口、同轴同步与轮换、双段、像素恢复、过滤与多表、匿名及双向重复通过')
