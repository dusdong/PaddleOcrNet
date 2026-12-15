"""在原短轴的两侧复核相继出现的字迹及接近内端的墨块。"""
from math import ceil, floor

from audit_grid import contacts, inspect
from geometry import Unknown, cross, evaluate
from ink import erase, horizontal, island
from ink_grid.run import inside
from merged_grid.ownership import joined, same_axes
from outline import verify
from periodic_grid.letters import parts, trace


def companion(mark, areas, axis):
    """独立侧笔须跨横轴，向上、下两端伸出，轮廓与同高的主笔部分交错。"""
    blocks = mark['parts']
    anchors = [p['box'] for p in blocks if p['main']]
    loose = [(p, a) for p, a in zip(blocks, areas) if not p['main'] and not p.get('neighbors')]
    if len(loose) != 1 or len(anchors) < 2 or not any(p.get('neighbors') for p in blocks):
        raise Unknown('缺少主笔、内笔或唯一侧笔')
    p, area = loose[0]
    l, t, r, b = p['box']
    shifts = [v+.5-evaluate(axis, u+.5) for u, v in area]
    if (p['forks'] < 1 or r-l < 4 or b-t < 8 or min(-min(shifts), max(shifts)) < 2
            or not any(y < t and b < v and (l < x <= r-3 < r < u or x < l < l+3 <= u < r)
                       for x, y, u, v in anchors)):
        raise Unknown('短笔无法与相邻主笔配对')
    mark['side'] = p['box']


def near(rows, original, mark):
    """只扩展接近拟插轴的一端，外侧端点和两个原窗口之外的墨迹不动。"""
    j, k, i = mark['axis'], mark['interval'], mark['index']
    vs, axis = original['vertical'], original['horizontal'][j]
    lo = ceil(cross(axis, vs[k])[1]+4)
    hi = floor(cross(axis, vs[k+1])[1]-4)
    hits = mark['hits']
    if (not hits or len(hits) > .35*(hi-lo) or
            not (k == i-1 and hits[0] >= lo+4 and hits[-1] >= hi-4 or
                 k == i and hits[0] < lo+4 and hits[-1] < hi-4)):
        raise Unknown('不是拟插轴一侧的近端横迹')
    mark.update(near=hits, wide=True)
    try:
        area = horizontal(rows, axis, vs[i-1], vs[i+1], mark)
    except Unknown as exc:
        if str(exc) != '短横不在跨轴字形内':
            raise
        blocks, area = parts(rows, axis, mark)
        companion(mark, blocks, axis)
    if hits != [x for x in mark['hits'] if lo <= x < hi]:
        raise Unknown('扩窗前后原位置不一致')
    seeds = {(x, y) for x, y in area if abs(x+.5-evaluate(vs[i], y+.5)) <= 1}
    if not seeds:
        raise Unknown('没有跨短轴的独立字迹')
    ink = island(rows, min(seeds), (0, 0, len(rows[0]), len(rows)))
    if not seeds <= ink <= area:
        raise Unknown('跨轴分量不唯一')
    for line, points in ((axis, ink), (vs[i], [(y, x) for x, y in ink])):
        offsets = [y+.5-evaluate(line, x+.5) for x, y in points]
        if min(-min(offsets), max(offsets)) < 3:
            raise Unknown('墨迹未横跨内部两轴')
    mark.update(crossing=len(ink), removed=len(area))
    return erase(rows, area)


def recover(rows, bounds, result, log):
    reason = result['projectedPixel']['reason']
    if reason not in ('不是单分支恢复', '横迹过长或靠近端点'):
        raise Unknown('无连续或近端投影墨迹')
    ev = result['evidence']
    original = ev['V']['review']
    rejected = ev['projected']['review']
    if reason == '不是单分支恢复':
        marks = rejected['ink']
        if not ({bool(m.get('wide')) for m in marks} == {True, False}
                and len({m['axis'] for m in marks}) == len(marks)):
            raise Unknown('没有独立的单列和双列连续字迹')
        # 同次旧步骤已完成原图采样、清理和试算，继续之前未执行的归属和原图检查。
        trial = dict(rejected['trial'])
    else:
        trial, clean, marks = original, rows, []
        index = rejected['ink'][0]['index']
        while True:
            if len(marks) >= 4:
                raise Unknown('横迹超过复核上限')
            try:
                clean = trace(clean, trial, index, marks)
            except Unknown as exc:
                if str(exc) != '横迹过长或靠近端点':
                    raise
                clean = near(clean, trial, marks[-1])
            trial = log['trial'] = {}
            try:
                inspect(clean, bounds, 'V', result['T'], ev['T'], trial)
            except Unknown as exc:
                if str(exc) != '无法排除真实短线' or not trial.get('h', {}).get('glyphs'):
                    raise
            else:
                break
        log.pop('trial')
    log['ink'] = marks
    same_axes(original, trial, ('vertical', 'horizontal'))
    inside(marks, trial['cells'])
    for mark in marks:
        joined(mark, trial['cells'])
    contacts(rows, trial, marks[0]['index'], trial['targets'])
    verify(rows, trial, bounds, trial)
    log.update(trial)
