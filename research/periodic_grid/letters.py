"""只在投影合并格内重新核实有内笔的单分支墨块。"""
from math import floor

from audit_grid import contacts, inspect
from bands import transpose
from geometry import Unknown, evaluate
from ink import box, erase, horizontal, island
from ink_grid.run import inside
from merged_grid.ownership import joined, same_axes
from outline import verify
from periodic_grid.strips import surrounded


def contains(parent, child):
    x, y, u, v = parent
    a, b, c, d = child
    return x < a and y < b and c < u and d < v


def parts(rows, axis, mark):
    """从原图重取八连通分量。仅在旧横迹入口完成提取后调用。"""
    found, seen = [], set()
    for x in mark['hits']:
        y = floor(evaluate(axis, x+.5))
        for j in range(y-2, y+2):
            if (x, j) in seen or rows[j][x] > 231:
                continue
            area = island(rows, (x, j), (0, 0, len(rows[0]), len(rows)))
            found.append(area)
            seen.update(area)
    if [box(a) for a in found] != [p['box'] for p in mark['parts']]:
        raise Unknown('复取墨块与原图不一致')
    return found, seen


def nested(rows, axis, mark):
    areas, seen = parts(rows, axis, mark)
    columns = transpose(rows)
    weak, anchors, inner = [], [], []
    for area, item in zip(areas, mark['parts']):
        bounds = item['box']
        if item['main']:
            anchors.append(bounds)
            continue
        shifts = [y+.5-evaluate(axis, x+.5) for x, y in area]
        if item['forks'] == 1 and min(shifts) <= -2 and max(shifts) >= 2:
            weak.append(bounds)
            continue
        a, b, c, d = bounds
        if not surrounded(columns, a, c, b, d):
            raise Unknown('内笔缺少双侧邻笔')
        inner.append(bounds)
    if len(weak) != 1 or not any(contains(weak[0], b) for b in inner):
        raise Unknown('未见唯一带内笔的单分支')
    if any(not any(contains(a, b) for a in anchors+weak) for b in inner):
        raise Unknown('局部短横不在字形内')
    mark.update(single=weak[0], inner=inner)
    return seen


def trace(rows, geometry, index, log):
    last = geometry['h']['glyphs'][-1]['initial']
    j, k = last['axis'], last['interval']
    vs, axis = geometry['vertical'], geometry['horizontal'][j]
    if k not in (index-1, index):
        raise Unknown('横迹与原短界不相邻')
    mark = dict(axis=j, interval=k, index=index)
    log.append(mark)
    try:
        try:
            area = horizontal(rows, axis, vs[k], vs[k+1], mark)
        except Unknown as exc:
            if str(exc) != '墨迹接触窗口边缘':
                raise
            mark['wide'] = True
            area = horizontal(rows, axis, vs[index-1], vs[index+1], mark)
    except Unknown as exc:
        if str(exc) not in ('缺少跨轴主笔或独立内笔', '短横不在跨轴字形内'):
            raise
        area = nested(rows, axis, mark)
    if mark.get('wide'):
        center = vs[index]
        seeds = {(u, v) for u, v in area if abs(u+.5-evaluate(center, v+.5)) <= 1}
        if not seeds:
            raise Unknown('缺少跨列字迹')
        crossing = island(rows, min(seeds), (0, 0, len(rows[0]), len(rows)))
        dx = [u+.5-evaluate(center, v+.5) for u, v in crossing]
        dy = [v+.5-evaluate(axis, u+.5) for u, v in crossing]
        if not seeds <= crossing <= area or min(-min(dx), max(dx), -min(dy), max(dy)) < 3:
            raise Unknown('跨列墨迹不能独立复核')
        mark['crossing'] = len(crossing)
    mark['removed'] = len(area)
    return erase(rows, area)


def project(rows, bounds, result, log):
    if result['vPixel']['reason'] != '无法排除真实短线' or result['I'] != result['Q']:
        raise Unknown('没有未决投影横迹')
    original = result['evidence']['V']['review']
    if not original.get('h', {}).get('glyphs'):
        raise Unknown('未决处不是横迹')
    if original.get('sparse'):
        index = original['sparse'][0]['index']
    else:
        old = set(map(tuple, original['baseVertical']))
        added = [i for i, v in enumerate(original['vertical']) if tuple(v) not in old]
        if len(added) != 1:
            raise Unknown('投影短界不唯一')
        index, = added
    detail, clean = original, rows
    marks = log['ink'] = []
    while True:
        if len(marks) >= 4:
            raise Unknown('横迹超过复核上限')
        clean = trace(clean, detail, index, marks)
        detail = log['trial'] = {}
        try:
            inspect(clean, bounds, 'V', result['T'], result['evidence']['T'], detail)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线' or not detail.get('h', {}).get('glyphs'):
                raise
        else:
            break
    if not any(m.get('single') for m in marks):
        raise Unknown('不是单分支恢复')
    same_axes(original, detail, ('vertical', 'horizontal'))
    inside(marks, detail['cells'])
    for mark in marks:
        joined(mark, detail['cells'])
    contacts(rows, detail, index, detail['targets'])
    verify(rows, detail, bounds, detail)
    log.update(log.pop('trial'))
